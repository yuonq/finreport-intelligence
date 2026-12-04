"""FinReport Intelligence - Data load, validation and metric calculation.

Conventions:
- Unit: VND million, signs kept exactly as in the dataset.
- Metrics that need a prior-year balance (growth, average-based ROA/ROE, DSO, DIO, DPO) are left empty (NaN)
  in each company's first year. Missing years are never invented.
- Every metric has a formula and its source fields (FORMULAS) for traceability.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

KEY = ["company_id", "fiscal_year"]

FILES = {
    "company": "company_info.csv",
    "is": "income_statement.csv",
    "bs": "balance_sheet.csv",
    "cf": "cashflow.csv",
    "notes": "financial_notes.csv",
}

# metric -> (formula text, list of "file:field", needs_prior_year)
FORMULAS = {
    "revenue_growth_pct": ("(Revenue_t - Revenue_t-1) / Revenue_t-1 × 100",
                           ["income_statement.csv:revenue_vnd_mn"], True),
    "gross_margin_pct": ("Gross Profit / Revenue × 100",
                         ["income_statement.csv:gross_profit_vnd_mn", "income_statement.csv:revenue_vnd_mn"], False),
    "operating_margin_pct": ("Operating Profit / Revenue × 100",
                             ["income_statement.csv:operating_profit_vnd_mn", "income_statement.csv:revenue_vnd_mn"], False),
    "net_margin_pct": ("Net Income / Revenue × 100",
                       ["income_statement.csv:net_income_vnd_mn", "income_statement.csv:revenue_vnd_mn"], False),
    "current_ratio_x": ("Total Current Assets / Total Current Liabilities",
                        ["balance_sheet.csv:total_current_assets_vnd_mn", "balance_sheet.csv:total_current_liabilities_vnd_mn"], False),
    "quick_ratio_x": ("(Cash + Accounts Receivable) / Total Current Liabilities",
                      ["balance_sheet.csv:cash_and_cash_equivalents_vnd_mn", "balance_sheet.csv:accounts_receivable_vnd_mn",
                       "balance_sheet.csv:total_current_liabilities_vnd_mn"], False),
    "total_debt_vnd_mn": ("Short-term Debt + Long-term Debt",
                          ["balance_sheet.csv:short_term_debt_vnd_mn", "balance_sheet.csv:long_term_debt_vnd_mn"], False),
    "debt_to_assets_pct": ("Total Debt / Total Assets × 100",
                           ["balance_sheet.csv:short_term_debt_vnd_mn", "balance_sheet.csv:long_term_debt_vnd_mn",
                            "balance_sheet.csv:total_assets_vnd_mn"], False),
    "debt_to_equity_x": ("Total Debt / Total Equity",
                         ["balance_sheet.csv:short_term_debt_vnd_mn", "balance_sheet.csv:long_term_debt_vnd_mn",
                          "balance_sheet.csv:total_equity_vnd_mn"], False),
    "roa_pct": ("Net Income / Average Total Assets × 100",
                ["income_statement.csv:net_income_vnd_mn", "balance_sheet.csv:total_assets_vnd_mn"], True),
    "roe_pct": ("Net Income / Average Total Equity × 100",
                ["income_statement.csv:net_income_vnd_mn", "balance_sheet.csv:total_equity_vnd_mn"], True),
    "cfo_vnd_mn": ("CFO", ["cashflow.csv:net_cash_from_operating_activities_vnd_mn"], False),
    "cfo_margin_pct": ("CFO / Revenue × 100",
                       ["cashflow.csv:net_cash_from_operating_activities_vnd_mn", "income_statement.csv:revenue_vnd_mn"], False),
    "cfo_to_net_income_x": ("CFO / Net Income",
                            ["cashflow.csv:net_cash_from_operating_activities_vnd_mn", "income_statement.csv:net_income_vnd_mn"], False),
    "free_cash_flow_vnd_mn": ("CFO + Capital Expenditure (CAPEX is stored as a negative number)",
                              ["cashflow.csv:net_cash_from_operating_activities_vnd_mn", "cashflow.csv:capital_expenditure_vnd_mn"], False),
    "dso_days": ("Average AR / Revenue × 365",
                 ["balance_sheet.csv:accounts_receivable_vnd_mn", "income_statement.csv:revenue_vnd_mn"], True),
    "inventory_days": ("Average Inventory / COGS × 365",
                       ["balance_sheet.csv:inventory_vnd_mn", "income_statement.csv:cost_of_goods_sold_vnd_mn"], True),
    "dpo_days": ("Average AP / COGS × 365",
                 ["balance_sheet.csv:accounts_payable_vnd_mn", "income_statement.csv:cost_of_goods_sold_vnd_mn"], True),
    "interest_coverage_x": ("Operating Profit / Interest Expense",
                            ["income_statement.csv:operating_profit_vnd_mn", "income_statement.csv:interest_expense_vnd_mn"], False),
    "working_capital_vnd_mn": ("Total Current Assets - Total Current Liabilities",
                               ["balance_sheet.csv:total_current_assets_vnd_mn", "balance_sheet.csv:total_current_liabilities_vnd_mn"], False),
    "accounts_receivable_growth_pct": ("(AR_t - AR_t-1) / AR_t-1 × 100", ["balance_sheet.csv:accounts_receivable_vnd_mn"], True),
    "inventory_growth_pct": ("(Inv_t - Inv_t-1) / Inv_t-1 × 100", ["balance_sheet.csv:inventory_vnd_mn"], True),
    "total_debt_growth_pct": ("(Debt_t - Debt_t-1) / Debt_t-1 × 100",
                              ["balance_sheet.csv:short_term_debt_vnd_mn", "balance_sheet.csv:long_term_debt_vnd_mn"], True),
}


# Implausible-jump check: statements that still balance but are abnormal, e.g. a unit entered ×1000 by mistake.
# On the sample dataset the largest year-on-year move in these fields is +47 %, so a ×3 threshold raises no false alarms.
SPIKE_FACTOR = 3.0
SPIKE_FIELDS = {
    "is": ["revenue_vnd_mn", "cost_of_goods_sold_vnd_mn"],
    "bs": ["total_assets_vnd_mn", "total_liabilities_vnd_mn", "accounts_receivable_vnd_mn", "inventory_vnd_mn"],
}


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def load(data_dir: str | Path) -> dict[str, pd.DataFrame]:
    d = Path(data_dir)
    return {k: _read(d / v) for k, v in FILES.items()}


OPTIONAL_NOTES = ["average_customer_credit_terms_days", "inventory_policy_days_target", "average_borrowing_rate_pct",
                  "major_customer_concentration_pct", "export_revenue_pct", "capex_intensity_pct"]


def validate(raw: dict[str, pd.DataFrame], tol: float = 1.0) -> pd.DataFrame:
    """Integrity checks. Returns one row per (check, company, year) with status."""
    rows = []

    def add(check, cid, yr, ok, detail):
        rows.append({"check": check, "company_id": cid, "fiscal_year": yr,
                     "status": "PASS" if ok else "FAIL", "detail": detail})

    # 1) keys unique & complete
    for name in ["is", "bs", "cf", "notes"]:
        df = raw[name]
        dup = df.duplicated(KEY).sum()
        add(f"{FILES[name]}:unique_key", "ALL", "ALL", dup == 0, f"duplicates={dup}")
        miss = set(raw["company"]["company_id"]) - set(df["company_id"])
        add(f"{FILES[name]}:fk_company", "ALL", "ALL", not miss, f"missing={sorted(miss)}")
        # notes a filer may not disclose (credit terms, customer concentration, ...) can be empty; they feed no alert
        nulls = int(df.drop(columns=["note_text", *OPTIONAL_NOTES], errors="ignore").isna().sum().sum())
        add(f"{FILES[name]}:nulls", "ALL", "ALL", nulls == 0, f"null_cells={nulls}")

    bs, is_, cf = raw["bs"], raw["is"], raw["cf"]
    m = bs.merge(cf, on=KEY, suffixes=("", "_cf")).merge(is_, on=KEY, suffixes=("", "_is"))
    for _, r in m.iterrows():
        cid, yr = r.company_id, int(r.fiscal_year)
        d = r.total_assets_vnd_mn - (r.total_liabilities_vnd_mn + r.total_equity_vnd_mn)
        add("BS: Assets = Liabilities + Equity", cid, yr, abs(d) <= tol, f"diff={d:.0f}")
        d = r.beginning_cash_vnd_mn + r.net_change_in_cash_vnd_mn - r.ending_cash_vnd_mn
        add("CF: Beginning + Change = Ending cash", cid, yr, abs(d) <= tol, f"diff={d:.0f}")
        d = r.ending_cash_vnd_mn - r.cash_and_cash_equivalents_vnd_mn
        add("CF↔BS: Ending cash = Cash on BS", cid, yr, abs(d) <= tol, f"diff={d:.0f}")
        d = r.revenue_vnd_mn - r.cost_of_goods_sold_vnd_mn - r.gross_profit_vnd_mn
        add("IS: Revenue - COGS = Gross Profit", cid, yr, abs(d) <= tol, f"diff={d:.0f}")
        d = r.net_income_vnd_mn - r.net_income_vnd_mn_is if "net_income_vnd_mn_is" in r else 0
        add("CF↔IS: Net income consistent", cid, yr, abs(d) <= tol, f"diff={d:.0f}")
        # optional column: effect of exchange-rate changes on cash (VAS line 61), part of the net change but of no activity
        fx = r.get("fx_effect_on_cash_vnd_mn", 0.0)
        fx = 0.0 if pd.isna(fx) else fx
        d = (r.net_cash_from_operating_activities_vnd_mn + r.net_cash_from_investing_activities_vnd_mn
             + r.net_cash_from_financing_activities_vnd_mn + fx - r.net_change_in_cash_vnd_mn)
        add("CF: CFO + CFI + CFF (+ FX effect) = Net change", cid, yr, abs(d) <= tol, f"diff={d:.0f}")
    # 2) continuity: beginning cash_t = ending cash_t-1
    cf_s = cf.sort_values(KEY)
    prev = cf_s.groupby("company_id")["ending_cash_vnd_mn"].shift(1)
    for (_, r), p in zip(cf_s.iterrows(), prev):
        if pd.notna(p):
            d = r.beginning_cash_vnd_mn - p
            add("CF continuity: Beginning_t = Ending_t-1", r.company_id, int(r.fiscal_year), abs(d) <= tol, f"diff={d:.0f}")
    # 3) implausible jumps: figures still balance but grew or shrank more than SPIKE_FACTOR times versus the prior year
    for name, fields in SPIKE_FIELDS.items():
        df = raw[name].sort_values(KEY)
        g = df.groupby("company_id")
        consecutive = g["fiscal_year"].shift(1) == df["fiscal_year"] - 1
        for field in fields:
            prev_v = g[field].shift(1).where(consecutive)
            for (_, r), p in zip(df.iterrows(), prev_v):
                if pd.isna(p) or p <= 0 or pd.isna(r[field]):
                    continue
                ratio = r[field] / p
                ok = 1 / SPIKE_FACTOR < ratio < SPIKE_FACTOR
                add(f"Outlier: {FILES[name]}:{field} vs prior year", r.company_id, int(r.fiscal_year), ok,
                    f"ratio={ratio:.2f}")
    return pd.DataFrame(rows)


def compute(raw: dict[str, pd.DataFrame]) -> pd.DataFrame:
    is_ = raw["is"]
    bs = raw["bs"]
    cf = raw["cf"].drop(columns=["net_income_vnd_mn", "depreciation_amortization_vnd_mn"])
    df = is_.merge(bs, on=KEY).merge(cf, on=KEY).merge(raw["notes"], on=KEY)
    df = df.sort_values(KEY).reset_index(drop=True)
    g = df.groupby("company_id")

    def prev(col):
        # Prior-year value; only valid when that year is really t-1 (no gap)
        p = g[col].shift(1)
        consecutive = g["fiscal_year"].shift(1) == df["fiscal_year"] - 1
        return p.where(consecutive)

    def avg(col):
        return (df[col] + prev(col)) / 2

    def growth(series_now, series_prev):
        return (series_now - series_prev) / series_prev.abs() * 100

    out = df[KEY].copy()
    rev, cogs = df.revenue_vnd_mn, df.cost_of_goods_sold_vnd_mn
    debt = df.short_term_debt_vnd_mn + df.long_term_debt_vnd_mn
    df["_debt"] = debt
    cfo = df.net_cash_from_operating_activities_vnd_mn

    out["revenue_growth_pct"] = growth(rev, prev("revenue_vnd_mn"))
    out["gross_margin_pct"] = df.gross_profit_vnd_mn / rev * 100
    out["operating_margin_pct"] = df.operating_profit_vnd_mn / rev * 100
    out["net_margin_pct"] = df.net_income_vnd_mn / rev * 100
    out["current_ratio_x"] = df.total_current_assets_vnd_mn / df.total_current_liabilities_vnd_mn
    out["quick_ratio_x"] = (df.cash_and_cash_equivalents_vnd_mn + df.accounts_receivable_vnd_mn) / df.total_current_liabilities_vnd_mn
    out["total_debt_vnd_mn"] = debt
    out["debt_to_assets_pct"] = debt / df.total_assets_vnd_mn * 100
    out["debt_to_equity_x"] = debt / df.total_equity_vnd_mn
    out["roa_pct"] = df.net_income_vnd_mn / avg("total_assets_vnd_mn") * 100
    out["roe_pct"] = df.net_income_vnd_mn / avg("total_equity_vnd_mn") * 100
    out["cfo_vnd_mn"] = cfo
    out["cfo_margin_pct"] = cfo / rev * 100
    out["cfo_to_net_income_x"] = cfo / df.net_income_vnd_mn.replace(0, np.nan)
    out["free_cash_flow_vnd_mn"] = cfo + df.capital_expenditure_vnd_mn
    out["dso_days"] = avg("accounts_receivable_vnd_mn") / rev * 365
    out["inventory_days"] = avg("inventory_vnd_mn") / cogs * 365
    out["dpo_days"] = avg("accounts_payable_vnd_mn") / cogs * 365
    out["interest_coverage_x"] = df.operating_profit_vnd_mn / df.interest_expense_vnd_mn.replace(0, np.nan)
    out["working_capital_vnd_mn"] = df.total_current_assets_vnd_mn - df.total_current_liabilities_vnd_mn
    out["accounts_receivable_growth_pct"] = growth(df.accounts_receivable_vnd_mn, prev("accounts_receivable_vnd_mn"))
    out["inventory_growth_pct"] = growth(df.inventory_vnd_mn, prev("inventory_vnd_mn"))
    out["total_debt_growth_pct"] = growth(debt, prev("_debt"))

    # Auxiliary (for signals) — kept separate from template columns
    out["net_income_vnd_mn"] = df.net_income_vnd_mn
    out["revenue_vnd_mn"] = rev
    out["dso_end_days"] = df.accounts_receivable_vnd_mn / rev * 365   # year-end based, so available in the first year too
    out["dio_end_days"] = df.inventory_vnd_mn / cogs * 365
    out["credit_terms_days"] = df.average_customer_credit_terms_days
    out["inventory_target_days"] = df.inventory_policy_days_target
    out["debt_maturing_12m_pct"] = df.debt_maturing_within_12m_pct
    out["borrowing_rate_pct"] = df.average_borrowing_rate_pct
    out["total_equity_vnd_mn"] = df.total_equity_vnd_mn          # level rules (TH_VN): negative equity
    out["retained_earnings_vnd_mn"] = df.retained_earnings_vnd_mn  # level rules (TH_VN): accumulated losses
    return out


def compare_to_sample(metrics: pd.DataFrame, sample: pd.DataFrame, rel_tol=0.005, abs_tol=None) -> pd.DataFrame:
    """Calculation Accuracy: compare every metric cell with the reference table.
    By default a cell matches if |ours - ref| <= 0.5 * 10^-decimals_of_ref (i.e. equal after rounding)."""
    abs_tol = abs_tol or {}
    rows = []
    s = sample.merge(metrics, on=KEY, suffixes=("_ref", ""))
    for col in [c for c in sample.columns if c not in KEY]:
        for _, r in s.iterrows():
            ref, ours = r[f"{col}_ref"], r[col]
            if pd.isna(ref):
                ok = pd.isna(ours)
            else:
                txt = str(ref)
                dec = len(txt.split(".")[1]) if "." in txt else 0
                tol = abs_tol.get(col, 0.5 * 10 ** (-dec) + 1e-9)
                ok = pd.notna(ours) and abs(ours - ref) <= tol
            rows.append({"company_id": r.company_id, "fiscal_year": r.fiscal_year, "metric": col,
                         "reference": ref, "computed": ours, "match": ok})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1])
    t0 = time.perf_counter()
    raw = load(root / "data")
    v = validate(raw)
    m = compute(raw)
    print(f"computed in {(time.perf_counter()-t0)*1000:.1f} ms")
    print(v.groupby(["check", "status"]).size().unstack(fill_value=0))
    cmp_ = compare_to_sample(m, _read(root / "reference/reference_metrics.csv"))
    print("Calculation accuracy:", cmp_.match.mean(), f"({cmp_.match.sum()}/{len(cmp_)})")
    print(cmp_[~cmp_.match].to_string())
