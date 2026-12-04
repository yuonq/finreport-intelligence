"""Build `datapack_history/` (fiscal 2016-2021) for the pre-registered out-of-sample test (docs/preregistration-history.md).

Statements come from the VNDirect cache written by `tools/fetch_history.py`. Each VNDirect item code is renamed to
the line item that `tools/build_real_dataset.py` reads, and the company-year is then built by the *same*
`company_year()` function, so every mapping rule (net revenue, operating profit before interest, equity incl.
non-controlling interests, debt maturity proxy, ...) is shared with `datapack_real/`. No figure is edited.

Step 1 (`gate`): source agreement on fiscal 2022-2025, the years both sources cover. VNDirect-built company-years are
compared with `datapack_real/` on net revenue, net income, total assets and operating cash flow; the gate passes
when at least 95 % of company-years agree within 1 % on each. The dataset is written only if it passes.

Step 2 (`labels`, in tools/history_labels.py): outcome labels from exchange notices, rules frozen on 2023+ notices.

Usage: python tools/build_history_dataset.py [cache=../history_cache] [dest=datapack_history]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
import build_real_dataset as BR  # noqa: E402

YEARS = list(range(2016, 2022))
GATE_YEARS = [2022, 2023, 2024, 2025]
GATE_COLS = {"revenue_vnd_mn": "is", "net_income_vnd_mn": "is", "total_assets_vnd_mn": "bs",
             "net_cash_from_operating_activities_vnd_mn": "cf"}
GATE_SHARE, GATE_TOL = 0.95, 0.01

# VNDirect item code (TT202/2014 non-financial template) -> line item read by build_real_dataset.company_year
IS_MAP = {21000: "revenue", 21001: "revenue__2", 21090: "deduction_from_revenue", 22100: "cost_of_goods_sold",
          23100: "gross_profit", 22110: "selling_expenses", 22200: "admin_expenses",
          22510: "of_which_interest_expense", 21500: "financial_income", 23900: "other_profit",
          23800: "profit_before_tax", 23003: "net_profit"}
BS_MAP = {11000: "current_assets", 12000: "long_term_assets", 14400: "total_owners_equity_and_liabilities",
          11100: "cash_and_cash_equivalents", 11310: "short_term_trade_accounts_receivable", 11400: "inventories",
          12200: "fixed_assets", 12270: "intangible_fixed_assets", 12500: "long_term_financial_investments",
          13110: "short_term_borrowings_and_financial_leases", 13340: "long_term_borrowings_and_financial_leases",
          13343: "convertible_bonds", 13120: "short_term_trade_accounts_payable", 13100: "current_liabilities",
          13000: "total_liabilities", 14000: "owners_equity_2", 15000: "minority_interest_2",
          14110: "owners_capital", 14200: "retained_earnings"}
CF_MAP = {22230: "depreciation_of_fixed_assets_and_investment_properties", 32000: "operating_cash_flow",
          32100: "payment_for_fixed_assets_constructions_and_other_long_term_assets", 33000: "investing_cash_flow",
          34000: "financing_cash_flow", 33300: "proceeds_from_borrowings", 33400: "principal_repayments",
          33500: "repayment_of_financial_leases",
          33100: "receipts_from_equity_issue_and_owners_capital_contribution",
          33200: "cash_paid_to_repurchased_or_redeem_the_entitys_shares_and_to_owners_for_capital_withdrawal",
          33600: "dividends_paid_profits_distributed_to_owners", 35000: "net_cash_flows_during_the_period",
          36000: "cash_and_cash_equivalents_at_beginning_of_the_period",
          37000: "cash_and_cash_equivalents_at_end_of_the_period",
          36100: "exchange_difference_due_to_re_valuation_of_ending_balances",
          31130: "increase_decrease_in_receivables", 31140: "increase_decrease_in_inventories",
          31160: "increase_decrease_in_deferred_expenses",
          31150: "increase_decrease_in_payables_excluding_interest_payables_and_corporate_income_tax_payables"}
MODEL = {1: BS_MAP, 2: IS_MAP, 3: CF_MAP}


def load_vnd(path: Path) -> dict[str, pd.DataFrame]:
    """VNDirect JSON -> {"is","bs","cf"}: DataFrame indexed by line item, one column per fiscal year (VND)."""
    d = pd.DataFrame(json.loads(path.read_bytes())["data"])
    if d.empty:
        return {}
    d = d[d.reportType == "ANNUAL"].assign(year=lambda x: x.fiscalDate.str[:4].astype(int),
                                            model=lambda x: x.modelType.astype(int), item=lambda x: x.itemCode.astype(int))
    d = d.sort_values("modifiedDate").drop_duplicates(["model", "item", "year"], keep="last")   # latest restatement
    out = {}
    for key, model in (("bs", 1), ("is", 2), ("cf", 3)):
        m = d[(d.model == model) & d.item.isin(MODEL[model])]
        w = m.pivot(index="item", columns="year", values="numericValue")
        w.index = [MODEL[model][i] for i in w.index]
        out[key] = w.apply(pd.to_numeric, errors="coerce")
    return out


def build_rows(cache: Path, tickers: list[str], years: list[int]):
    rows = {"is": [], "bs": [], "cf": [], "notes": []}
    dropped = []
    for tk in tickers:
        p = cache / "vnd" / f"{tk}.json"
        st = load_vnd(p) if p.is_file() else {}
        if not st:
            dropped.append(f"{tk}: no VNDirect statements")
            continue
        for y in years:
            ok, i, b, c, n = BR.company_year(tk, y, st["is"], st["bs"], st["cf"])
            if not ok:
                dropped.append(f"{tk} {y}: revenue/total assets/CFO/net income missing")
                continue
            rows["is"].append(i)
            rows["bs"].append(b)
            rows["cf"].append(c)
            rows["notes"].append(n)
    return rows, dropped


def gate(cache: Path, tickers: list[str]) -> dict:
    rows, _ = build_rows(cache, tickers, GATE_YEARS)
    res = {}
    key = ["company_id", "fiscal_year"]
    for col, part in GATE_COLS.items():
        file = {"is": "income_statement", "bs": "balance_sheet", "cf": "cashflow"}[part]
        ref = pd.read_csv(ROOT / "datapack_real" / "data" / f"{file}.csv", encoding="utf-8-sig")[key + [col]]
        new = pd.DataFrame(rows[part])[key + [col]]
        m = ref.merge(new, on=key, suffixes=("_ref", "_vnd"))
        a, b = m[f"{col}_ref"], m[f"{col}_vnd"]
        agree = (a - b).abs() <= GATE_TOL * np.maximum(a.abs(), 1.0)
        res[col] = {"compared": int(len(m)), "agree_within_1pct": int(agree.sum()),
                    "share": round(float(agree.mean()), 4),
                    "examples_disagree": m[~agree].head(5).round(1).to_dict("records")}
    res["passed"] = all(v["share"] >= GATE_SHARE for v in res.values() if isinstance(v, dict))
    res["rule"] = f">= {GATE_SHARE:.0%} of company-years within {GATE_TOL:.0%} on each column"
    return res


def main() -> None:
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "history_cache"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "datapack_history"
    company = pd.read_csv(ROOT / "datapack_real" / "data" / "company_info.csv", encoding="utf-8-sig")
    tickers = company.company_id.tolist()
    g = gate(cache, tickers)
    print(json.dumps({k: (v if not isinstance(v, dict) else {x: v[x] for x in ("compared", "share")})
                      for k, v in g.items()}, indent=1))
    meta = dest / "metadata"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "source_agreement_gate.json").write_text(json.dumps(g, ensure_ascii=False, indent=1, default=float),
                                                     encoding="utf-8")
    if not g["passed"]:
        sys.exit("source agreement gate FAILED: dataset not written (see metadata/source_agreement_gate.json)")

    rows, dropped = build_rows(cache, tickers, YEARS)
    kept = sorted({r["company_id"] for r in rows["is"]})
    data = dest / "data"
    data.mkdir(parents=True, exist_ok=True)
    company[company.company_id.isin(kept)].to_csv(data / "company_info.csv", index=False, encoding="utf-8-sig")
    for name, file in [("is", "income_statement.csv"), ("bs", "balance_sheet.csv"), ("cf", "cashflow.csv"),
                       ("notes", "financial_notes.csv")]:
        pd.DataFrame(rows[name]).sort_values(["company_id", "fiscal_year"]).to_csv(
            data / file, index=False, encoding="utf-8-sig")
    report = {"source": "Public data: annual statements from VNDirect's public finance API (VAS line items); "
                        "exchange notices from HOSE/HNX.",
              "years": YEARS, "companies_kept": len(kept), "company_years": len(rows["is"]), "dropped": dropped,
              "by_year": pd.Series([r["fiscal_year"] for r in rows["is"]]).value_counts().sort_index().to_dict()}
    (meta / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str),
                                            encoding="utf-8")
    print(f"{len(kept)} companies, {len(rows['is'])} company-years, {len(dropped)} dropped -> {dest}")


if __name__ == "__main__":
    main()
