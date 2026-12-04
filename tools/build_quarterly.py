"""Quarterly statements of the 279 companies in datapack_real/, for questions about a quarter, a half year or nine
months ("doanh thu 6 tháng đầu năm 2025 của FPT").

    python tools/build_quarterly.py [cache=../history_cache] [dest=datapack_real]

Source: VNDirect's public finance API, report type QUARTER (the same feed and item codes as datapack_history/). Each
quarter is built by the same `company_year()` as the annual rows, so line items mean the same thing. VNDirect reports
each quarter on its own (not year-to-date): flows are summed over quarters, balances are taken at the period end.

Check before writing: for fiscal 2023-2025 the sum of four quarters is compared with the annual figure in
datapack_real/ (net revenue, net income, operating cash flow) and Q4 total assets with year-end total assets.
The agreement shares (within 1, 5 and 10 %) are written to metadata/quarterly_report.json. No figure is edited.
Quarterly reports are unaudited (half-year ones reviewed) and the annual report is audited, so the sums do not always
tie: on 2023-2025, revenue is within 1 % for about 95 % of company-years, net income for about 78 % (92 % within
10 %), operating cash flow for about 70 % (80 % within 10 %). No quarter was found reported year-to-date.

Writes <dest>/quarterly/quarterly.csv (outside data/, so the annual engine and the dataset checks never read it).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
import build_history_dataset as BH  # noqa: E402
import build_real_dataset as BR  # noqa: E402
import fetch_history as FH  # noqa: E402

FIRST_YEAR = 2020
CHECK_YEARS = [2023, 2024, 2025]
FLOW_CHECK = {"revenue_vnd_mn": "income_statement", "net_income_vnd_mn": "income_statement",
              "net_cash_from_operating_activities_vnd_mn": "cashflow"}


def fetch(tk: str, cache: Path) -> bytes:
    url = "https://api-finfo.vndirect.com.vn/v4/financial_statements"
    q = {"q": f"code:{tk}~reportType:QUARTER~modelType:1,2,3", "size": 20000}
    return FH._cached(cache / "vnd_q" / f"{tk}.json", lambda: FH._get(url, params=q).content)


def load_quarters(raw: bytes) -> dict[str, pd.DataFrame]:
    """VNDirect JSON -> {"is","bs","cf"}: line item x period key (year * 10 + quarter), VND."""
    d = pd.DataFrame(json.loads(raw)["data"])
    if d.empty:
        return {}
    d = d[d.reportType == "QUARTER"].assign(
        year=lambda x: x.fiscalDate.str[:4].astype(int), q=lambda x: (x.fiscalDate.str[5:7].astype(int) + 2) // 3,
        model=lambda x: x.modelType.astype(int), item=lambda x: x.itemCode.astype(int))
    d = d[d.year >= FIRST_YEAR].assign(key=lambda x: x.year * 10 + x.q)
    d = d.sort_values("modifiedDate").drop_duplicates(["model", "item", "key"], keep="last")   # latest restatement
    out = {}
    for name, model in (("bs", 1), ("is", 2), ("cf", 3)):
        m = d[(d.model == model) & d.item.isin(BH.MODEL[model])]
        w = m.pivot(index="item", columns="key", values="numericValue")
        w.index = [BH.MODEL[model][i] for i in w.index]
        out[name] = w.apply(pd.to_numeric, errors="coerce")
    return out


def build(cache: Path, dest: Path) -> dict:
    tickers = pd.read_csv(dest / "data" / "company_info.csv", encoding="utf-8-sig").company_id.tolist()
    rows, dropped = [], []
    for tk in tickers:
        st = load_quarters(fetch(tk, cache))
        if not st or any(k not in st for k in ("is", "bs", "cf")):
            dropped.append(f"{tk}: no quarterly statements")
            continue
        keys = sorted(set(st["is"].columns) | set(st["bs"].columns))
        if not keys:
            dropped.append(f"{tk}: no quarterly statements since {FIRST_YEAR}")
            continue
        for key in keys:
            for k in ("is", "bs", "cf"):
                if key not in st[k].columns:
                    st[k][key] = np.nan
            ok, i, b, c, _ = BR.company_year(tk, key, st["is"], st["bs"], st["cf"])
            if pd.isna(i.get("net_income_vnd_mn")) and pd.isna(i.get("revenue_vnd_mn")):
                dropped.append(f"{tk} {key // 10} Q{key % 10}: revenue and net income missing")
                continue
            r = {**i, **{k: v for k, v in b.items() if k not in i}, **{k: v for k, v in c.items() if k not in i}}
            r.update(fiscal_year=key // 10, quarter=key % 10)
            rows.append(r)
    q = pd.DataFrame(rows)
    q.insert(2, "quarter", q.pop("quarter"))
    q.insert(3, "period_end", pd.to_datetime(dict(year=q.fiscal_year, month=q.quarter * 3, day=1)) + pd.offsets.MonthEnd(0))
    q["period_end"] = q.period_end.dt.strftime("%Y-%m-%d")
    q = q.sort_values(["company_id", "fiscal_year", "quarter"]).reset_index(drop=True)
    report = {"source": "VNDirect public finance API, reportType QUARTER", "companies": int(q.company_id.nunique()),
              "rows": len(q), "first": f"{FIRST_YEAR} Q1",
              "last": f"{int(q.fiscal_year.max())} Q{int(q[q.fiscal_year == q.fiscal_year.max()].quarter.max())}",
              "dropped": dropped, "check": check(q, dest)}
    (dest / "quarterly").mkdir(exist_ok=True)
    q.to_csv(dest / "quarterly" / "quarterly.csv", index=False, encoding="utf-8-sig")
    (dest / "metadata" / "quarterly_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def check(q: pd.DataFrame, dest: Path) -> dict:
    """Agreement with the annual statements: share of company-years within 1 % (complete years only)."""
    qq = q[q.fiscal_year.isin(CHECK_YEARS)]
    full = qq.groupby(["company_id", "fiscal_year"]).quarter.nunique().eq(4)
    full = full[full].index
    out = {}
    for col, f in FLOW_CHECK.items():
        a = pd.read_csv(dest / "data" / f"{f}.csv", encoding="utf-8-sig").set_index(["company_id", "fiscal_year"])[col]
        s = qq.groupby(["company_id", "fiscal_year"])[col].sum(min_count=4).loc[full]
        out[col] = _agree(s, a)
    a = pd.read_csv(dest / "data" / "balance_sheet.csv", encoding="utf-8-sig").set_index(["company_id", "fiscal_year"])
    s = qq[qq.quarter == 4].set_index(["company_id", "fiscal_year"]).total_assets_vnd_mn
    out["total_assets_vnd_mn (Q4 vs year end)"] = _agree(s, a.total_assets_vnd_mn)
    return out


def _agree(s: pd.Series, a: pd.Series) -> dict:
    j = pd.concat([s.rename("q"), a.rename("a")], axis=1, join="inner").dropna()
    r = (j.q - j.a).abs() / j.a.abs().clip(lower=1.0)
    return {"compared": len(j), **{f"within_{t}pct": round(float((r <= t / 100).mean()), 4) if len(j) else None
                                   for t in (1, 5, 10)}}


def main() -> None:
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "history_cache"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "datapack_real"
    rep = build(cache, dest)
    print(json.dumps({k: v for k, v in rep.items() if k != "dropped"}, ensure_ascii=False, indent=1))
    print(len(rep["dropped"]), "dropped")


if __name__ == "__main__":
    main()
