"""Build `datapack_real/` from published financial statements of Vietnamese listed companies.

Source: public data (statements as published on Vietstock / KBS, exchange notices from HOSE/HNX), already collected
and cleaned into one CSV per ticker and statement (VAS line items, VND, one column per fiscal year), plus a
company master, an accounting-quality table and 12-month risk labels built from exchange notices.

This script only *reshapes* that source into the engine's schema (same five files and column names as `datapack/`).
It never edits a figure. Every mapping choice is written below so it can be checked against the VAS line items.

Mapping notes (VAS → engine):
- Unit: VND → VND million (÷ 1e6, kept to 3 decimals so the accounting identities still tie).
- revenue = net revenue (VAS line 10). The source repeats item_id "revenue" for gross (line 01) and net (line 10)
  revenue; the second occurrence is net. If net is missing: gross − deductions.
- operating_profit = gross profit − selling − admin expenses (core operating profit, before financial income and
  interest). VAS line 30 "LN thuần từ HĐKD" is *after* interest, so it would double-count interest in the ICR.
  Depreciation is already inside COGS/SG&A in VAS, so depreciation_amortization is informational only.
- interest_expense = "of which: interest expense" (VAS line 23); a negative value (interest reversed) is set to 0,
  which makes the ICR empty rather than negative.
- short_term_debt / long_term_debt = short-/long-term borrowings and finance leases (+ convertible bonds).
- total_equity = owners' equity (section D, which includes non-controlling interests since 2015) + the pre-2015
  minority-interest section when present.
- debt_maturing_within_12m_pct is not disclosed in a machine-readable form; it is approximated by
  short-term debt / total debt × 100 (short-term borrowings include the current portion of long-term debt).
- Notes the statements do not contain (credit terms, inventory target, borrowing rate, customer concentration,
  export share, audit opinion) are left empty / "UNKNOWN". The engine does not use them for alerts.
- cashflow.csv has one extra, optional column, fx_effect_on_cash_vnd_mn (VAS line 61, effect of exchange-rate
  changes on cash), so the check CFO + CFI + CFF (+ FX) = net change ties.
- Company-years without revenue, total assets or operating cash flow are dropped (listed in the build report).

Usage: python tools/build_real_dataset.py <source DATA_VER dir> [dest=datapack_real]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
YEARS = [2022, 2023, 2024, 2025]
UNIT = 1e6
SOURCE_NOTE = "Public data: financial statements published on Vietstock/KBS; exchange notices from HOSE/HNX."


def read_statement(path: Path) -> pd.DataFrame:
    """Wide VAS statement -> DataFrame indexed by item_id (repeated ids get a __2, __3 suffix), columns = years."""
    d = pd.read_csv(path, encoding="utf-8-sig")
    n = d.groupby("item_id").cumcount()
    d["item_id"] = np.where(n == 0, d["item_id"], d["item_id"] + "__" + (n + 1).astype(str))
    d = d.set_index("item_id")[[str(y) for y in YEARS if str(y) in d.columns]]
    d.columns = [int(c) for c in d.columns]
    return d.apply(pd.to_numeric, errors="coerce")


def _g(d: pd.DataFrame, item: str, year: int) -> float:
    if item not in d.index or year not in d.columns:
        return np.nan
    v = d.at[item, year]
    return float(v) / UNIT if pd.notna(v) else np.nan


def _z(v: float) -> float:
    return 0.0 if pd.isna(v) else v


def _r(v: float) -> float:
    return v if pd.isna(v) else round(v, 3)


def company_year(tk: str, y: int, is_: pd.DataFrame, bs: pd.DataFrame, cf: pd.DataFrame):
    g = lambda d, k: _g(d, k, y)  # noqa: E731
    # ---------- income statement
    gross_rev = g(is_, "revenue")
    deduct = _z(g(is_, "deduction_from_revenue"))
    rev = g(is_, "revenue__2")
    if pd.isna(rev) and pd.notna(gross_rev):
        rev = gross_rev - deduct
    # The source leaves revenue blank when a company had no sales that year (VNDirect reports 0 for the same rows,
    # e.g. KPF 2024, VTJ 2022 and 2024). With net income present the statement exists, so blank revenue is 0, flagged.
    rev_blank = pd.isna(rev) and pd.notna(g(is_, "net_profit"))
    if rev_blank:
        rev = 0.0
    cogs = abs(_z(g(is_, "cost_of_goods_sold")))
    gp = g(is_, "gross_profit")
    if pd.isna(gp) and pd.notna(rev):
        gp = rev - cogs
    sell = abs(_z(g(is_, "selling_expenses")))
    admin = abs(_z(g(is_, "admin_expenses")))
    da = abs(_z(g(cf, "depreciation_of_fixed_assets_and_investment_properties")))
    op = gp - sell - admin if pd.notna(gp) else np.nan
    interest = max(_z(g(is_, "of_which_interest_expense")), 0.0)
    pbt = g(is_, "profit_before_tax")
    ni = g(is_, "net_profit")
    tax = pbt - ni if pd.notna(pbt) and pd.notna(ni) else np.nan
    isr = dict(revenue_vnd_mn=rev, cost_of_goods_sold_vnd_mn=rev - gp if pd.notna(rev) and pd.notna(gp) else cogs,
               gross_profit_vnd_mn=gp, selling_expense_vnd_mn=sell, administrative_expense_vnd_mn=admin,
               depreciation_amortization_vnd_mn=da, operating_profit_vnd_mn=op,
               finance_income_vnd_mn=_z(g(is_, "financial_income")), interest_expense_vnd_mn=interest,
               other_income_vnd_mn=_z(g(is_, "other_profit")), profit_before_tax_vnd_mn=pbt,
               income_tax_expense_vnd_mn=tax, net_income_vnd_mn=ni)

    # ---------- balance sheet
    ca, lta = g(bs, "current_assets"), g(bs, "long_term_assets")
    tle = g(bs, "total_owners_equity_and_liabilities")
    ta = ca + lta if pd.notna(ca) and pd.notna(lta) else tle
    cash = _z(g(bs, "cash_and_cash_equivalents"))
    ar = _z(g(bs, "short_term_trade_accounts_receivable"))
    inv = _z(g(bs, "inventories"))
    ppe = _z(g(bs, "fixed_assets")) - _z(g(bs, "intangible_fixed_assets"))
    intang = _z(g(bs, "intangible_fixed_assets"))
    lti = _z(g(bs, "long_term_financial_investments"))
    std = _z(g(bs, "short_term_borrowings_and_financial_leases"))
    ltd = _z(g(bs, "long_term_borrowings_and_financial_leases")) + _z(g(bs, "convertible_bonds"))
    ap = _z(g(bs, "short_term_trade_accounts_payable"))
    cl, tl = g(bs, "current_liabilities"), g(bs, "total_liabilities")
    eq = _z(g(bs, "owners_equity_2")) + _z(g(bs, "minority_interest_2"))
    cap = _z(g(bs, "owners_capital"))
    re_ = _z(g(bs, "retained_earnings"))
    bsr = dict(cash_and_cash_equivalents_vnd_mn=cash, accounts_receivable_vnd_mn=ar, inventory_vnd_mn=inv,
               other_current_assets_vnd_mn=_z(ca) - cash - ar - inv, total_current_assets_vnd_mn=ca,
               property_plant_equipment_net_vnd_mn=ppe, intangible_assets_vnd_mn=intang,
               long_term_investments_vnd_mn=lti,
               other_noncurrent_assets_vnd_mn=_z(lta) - ppe - intang - lti, total_assets_vnd_mn=ta,
               short_term_debt_vnd_mn=std, accounts_payable_vnd_mn=ap,
               other_current_liabilities_vnd_mn=_z(cl) - std - ap, total_current_liabilities_vnd_mn=cl,
               long_term_debt_vnd_mn=ltd, other_noncurrent_liabilities_vnd_mn=_z(tl) - _z(cl) - ltd,
               total_liabilities_vnd_mn=tl, share_capital_vnd_mn=cap, retained_earnings_vnd_mn=re_,
               other_equity_vnd_mn=eq - cap - re_, total_equity_vnd_mn=eq,
               total_liabilities_and_equity_vnd_mn=tle if pd.notna(tle) else _z(tl) + eq)

    # ---------- cash flow
    cfo = g(cf, "operating_cash_flow")
    capex = -abs(_z(g(cf, "payment_for_fixed_assets_constructions_and_other_long_term_assets")))
    cfi, cff = _z(g(cf, "investing_cash_flow")), _z(g(cf, "financing_cash_flow"))
    debt_net = (_z(g(cf, "proceeds_from_borrowings")) + _z(g(cf, "principal_repayments"))
                + _z(g(cf, "repayment_of_financial_leases")))
    eq_iss = _z(g(cf, "receipts_from_equity_issue_and_owners_capital_contribution")) + \
        _z(g(cf, "cash_paid_to_repurchased_or_redeem_the_entitys_shares_and_to_owners_for_capital_withdrawal"))
    div = -abs(_z(g(cf, "dividends_paid_profits_distributed_to_owners")))
    net = g(cf, "net_cash_flows_during_the_period")
    begin = g(cf, "cash_and_cash_equivalents_at_beginning_of_the_period")
    end = g(cf, "cash_and_cash_equivalents_at_end_of_the_period")
    fx = _z(g(cf, "exchange_difference_due_to_re_valuation_of_ending_balances"))
    cfr = dict(net_income_vnd_mn=ni, depreciation_amortization_vnd_mn=da,
               cash_effect_change_accounts_receivable_vnd_mn=_z(g(cf, "increase_decrease_in_receivables")),
               cash_effect_change_inventory_vnd_mn=_z(g(cf, "increase_decrease_in_inventories")),
               cash_effect_change_other_current_assets_vnd_mn=_z(g(cf, "increase_decrease_in_deferred_expenses")),
               cash_effect_change_accounts_payable_vnd_mn=_z(g(
                   cf, "increase_decrease_in_payables_excluding_interest_payables_and_corporate_income_tax_payables")),
               cash_effect_change_other_current_liabilities_vnd_mn=0.0,
               cash_effect_change_other_noncurrent_liabilities_vnd_mn=0.0,
               net_cash_from_operating_activities_vnd_mn=cfo, capital_expenditure_vnd_mn=capex,
               change_intangible_assets_vnd_mn=0.0, change_long_term_investments_vnd_mn=0.0,
               change_other_noncurrent_assets_vnd_mn=cfi - capex, net_cash_from_investing_activities_vnd_mn=cfi,
               net_debt_issuance_repayment_vnd_mn=debt_net, equity_issuance_vnd_mn=eq_iss, dividends_paid_vnd_mn=div,
               net_cash_from_financing_activities_vnd_mn=cff,
               fx_effect_on_cash_vnd_mn=fx,
               net_change_in_cash_vnd_mn=net + fx if pd.notna(net) else np.nan,   # FX effect folded in so begin+change=end
               beginning_cash_vnd_mn=begin, ending_cash_vnd_mn=end)

    total_debt = std + ltd
    notes = dict(average_customer_credit_terms_days=np.nan, inventory_policy_days_target=np.nan,
                 average_borrowing_rate_pct=round(interest / total_debt * 100, 2) if total_debt > 0 else np.nan,
                 debt_maturing_within_12m_pct=round(std / total_debt * 100, 1) if total_debt > 0 else 0.0,
                 major_customer_concentration_pct=np.nan, export_revenue_pct=np.nan,
                 capex_intensity_pct=round(-capex / rev * 100, 2) if pd.notna(rev) and rev > 0 else np.nan,
                 auditor_opinion_simulated="UNKNOWN",
                 note_text="debt_maturing_within_12m_pct approximated as short-term debt / total debt"
                 + ("; revenue blank in the source, recorded as 0 (no sales)" if rev_blank else ""))
    key = dict(company_id=tk, fiscal_year=y)
    ok = all(pd.notna(v) for v in (rev, ta, cfo, ni, cl, tl)) and rev >= 0
    rnd = lambda d: {**key, **{k: _r(v) if isinstance(v, float) else v for k, v in d.items()}}  # noqa: E731
    return ok, rnd(isr), rnd(bsr), rnd(cfr), {**key, **notes}


def build(src: Path, dest: Path) -> dict:
    fs_dir = src / "data" / "raw" / "financial_statements"
    cm = pd.read_csv(src / "data" / "metadata" / "company_master.csv", encoding="utf-8-sig")
    rows = {"is": [], "bs": [], "cf": [], "notes": []}
    dropped = []
    for tk in cm.ticker:
        try:
            is_, bs, cf = (read_statement(fs_dir / f"{tk}_{k}.csv") for k in ("income_statement", "balance_sheet", "cash_flow"))
        except FileNotFoundError:
            dropped.append(f"{tk}: statements missing")
            continue
        for y in YEARS:
            ok, i, b, c, n = company_year(tk, y, is_, bs, cf)
            if not ok:
                dropped.append(f"{tk} {y}: revenue/total assets/CFO/net income missing")
                continue
            rows["is"].append(i)
            rows["bs"].append(b)
            rows["cf"].append(c)
            rows["notes"].append(n)

    kept = sorted({r["company_id"] for r in rows["is"]})
    first_year = {}
    for r in rows["is"]:
        first_year[r["company_id"]] = min(first_year.get(r["company_id"], 9999), r["fiscal_year"])
    co = cm[cm.ticker.isin(kept)]
    company = pd.DataFrame({
        "company_id": co.ticker, "company_name": co.company_name, "ticker_simulated": co.ticker,
        "industry": co.industry_name_lv3, "subindustry": co.industry_name_lv4, "headquarters": "",
        "founded_year": np.nan, "listing_status_simulated": co.exchange, "fiscal_year_end": "12-31",
        "reporting_currency": "VND", "statement_unit": "VND_million", "company_size_band": "",
        "data_is_synthetic": "FALSE"})

    data = dest / "data"
    data.mkdir(parents=True, exist_ok=True)
    company.to_csv(data / "company_info.csv", index=False, encoding="utf-8-sig")
    for name, file in [("is", "income_statement.csv"), ("bs", "balance_sheet.csv"), ("cf", "cashflow.csv"),
                       ("notes", "financial_notes.csv")]:
        pd.DataFrame(rows[name]).sort_values(["company_id", "fiscal_year"]).to_csv(
            data / file, index=False, encoding="utf-8-sig")

    # ---------- reference: outcome labels, events and accounting-quality status (kept as published by the source)
    ref = dest / "reference"
    ref.mkdir(parents=True, exist_ok=True)
    lab = pd.read_csv(src / "data" / "model_inputs" / "risk_labels.csv", encoding="utf-8-sig")
    lab = lab[lab.ticker.isin(kept)].rename(columns={"ticker": "company_id", "year": "fiscal_year"})
    lab.to_csv(ref / "risk_labels.csv", index=False, encoding="utf-8-sig")
    ev = pd.read_csv(src / "data" / "processed" / "risk_event_verified.csv", encoding="utf-8-sig")
    raw_ev = pd.read_csv(src / "data" / "raw" / "risk_events" / "risk_events_raw.csv", encoding="utf-8-sig")
    ev = ev.merge(raw_ev[["event_raw_id", "title"]].rename(columns={"event_raw_id": "event_id"}), on="event_id", how="left")
    sup = pd.read_csv(src / "data" / "metadata" / "risk_event_label_supplements.csv", encoding="utf-8-sig")
    sup = sup[[c for c in [*ev.columns, "financial_basis"] if c in sup.columns]]   # manually reviewed notices
    ev = pd.concat([ev, sup[~sup.event_id.isin(ev.event_id)]], ignore_index=True)
    ev[ev.ticker.isin(kept)].rename(columns={"ticker": "company_id"}).to_csv(
        ref / "risk_events.csv", index=False, encoding="utf-8-sig")
    aq = pd.read_csv(src / "data" / "metadata" / "accounting_quality.csv", encoding="utf-8-sig")
    aq = aq[aq.ticker.isin(kept)].rename(columns={"ticker": "company_id", "year": "fiscal_year"})
    aq[["company_id", "fiscal_year", "accounting_quality_status", "quality_issue_codes"]].to_csv(
        ref / "accounting_quality.csv", index=False, encoding="utf-8-sig")

    report = {"source": SOURCE_NOTE, "companies_in_master": int(len(cm)), "companies_kept": len(kept),
              "company_years": len(rows["is"]), "years": YEARS, "dropped": dropped,
              "first_year_counts": pd.Series(first_year).value_counts().sort_index().to_dict()}
    meta = dest / "metadata"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str),
                                            encoding="utf-8")
    (dest / "README.md").write_text(README, encoding="utf-8")
    return report


README = """# datapack_real: published statements of Vietnamese listed companies

Real counterpart of `datapack/` (same five files and column names), used for the out-of-sample validation in
`tools/real_validation.py` and `docs/case-study.md`.

- **Source:** public data. Financial statements as published on Vietstock/KBS; exchange notices (warnings, control,
  restricted trading, delisting) from HOSE/HNX. Figures are not edited, only reshaped by `tools/build_real_dataset.py`,
  which documents every VAS line-item mapping.
- **Scope:** non-financial companies listed on HOSE, HNX and UPCoM; fiscal years 2022-2025; unit VND million.
- `reference/risk_labels.csv`: `risk_label_12m` = 1 if an eligible exchange notice was announced within 12 months after
  the fiscal-year statements were published (`prediction_date`). Used only to score the engine, never to tune it.
- `reference/risk_events.csv`: the notices behind the labels, with links to the exchange announcement.
- `reference/accounting_quality.csv`: completeness checks from the source (PASS / INCOMPLETE / MISMATCH).
- `financial_notes.csv` is mostly empty: those disclosures are not available in machine-readable form.
  `debt_maturing_within_12m_pct` is approximated as short-term debt / total debt.

Not investment advice. Company names and figures are as published; mistakes in the source are possible.
"""


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "datapack_real"
    rep = build(src, dest)
    print(f"{rep['companies_kept']}/{rep['companies_in_master']} companies, {rep['company_years']} company-years, "
          f"{len(rep['dropped'])} dropped -> {dest}")


if __name__ == "__main__":
    main()
