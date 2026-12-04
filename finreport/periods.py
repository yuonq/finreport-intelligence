"""Figures for a quarter, a half year, nine months or the last four quarters, from the quarterly statements
(datapack_real/quarterly/quarterly.csv, built by tools/build_quarterly.py).

Flows (income statement, cash flow) are summed over the quarters of the period; balances are taken at the end of its
last quarter. Margins are recomputed from the summed figures. A period with a missing quarter is reported as
incomplete, never filled in. Deterministic: every number is a sum or a ratio of reported quarterly figures.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
# normalised (accent-free, lower-case) phrase -> quarters of the year
SPANS = [
    (r"\b(?:6|sau) thang (?:dau|dau nam)\b|\bnua dau( nam)?\b|\bban nien\b|\bh1\b|\b6t(?: dau)?\b|\bnua nam dau\b", (1, 2)),
    (r"\b(?:6|sau) thang (?:cuoi|cuoi nam)\b|\bnua cuoi( nam)?\b|\bh2\b", (3, 4)),
    (r"\b(?:9|chin) thang(?: dau)?(?: nam)?\b|\b9t\b", (1, 2, 3)),
    (r"\b(?:3|ba) thang dau( nam)?\b", (1,)),
]
QUARTER = re.compile(r"\b(?:quy|q)\s*(iv|iii|ii|i|[1-4])\b")
LATEST_Q = re.compile(r"\bquy (?:gan (?:day )?nhat|moi nhat|vua (?:qua|roi)|truoc)\b|\bquy nay\b")
TTM = re.compile(r"\b(?:4|bon) quy gan (?:day )?nhat\b|\b12 thang gan (?:day )?nhat\b|\bttm\b|\bltm\b")
BY_Q = re.compile(r"\b(?:theo|tung|cac|moi) quy\b|\bqua cac quy\b")

FLOW_HINT = ("revenue", "cost_of_goods", "gross_profit", "expense", "operating_profit", "income", "profit", "depreciation",
             "net_cash", "free_cash", "capital_expenditure", "dividends", "change_", "issuance", "repayment", "fx_effect", "proceeds")
RATIOS = {"gross_margin_pct": ("gross_profit_vnd_mn", "revenue_vnd_mn"),
          "net_margin_pct": ("net_income_vnd_mn", "revenue_vnd_mn"),
          "operating_margin_pct": ("operating_profit_vnd_mn", "revenue_vnd_mn"),
          "cfo_margin_pct": ("net_cash_from_operating_activities_vnd_mn", "revenue_vnd_mn"),
          "cfo_to_net_income_x": ("net_cash_from_operating_activities_vnd_mn", "net_income_vnd_mn")}
GROWTH = {"revenue_growth_pct": "revenue_vnd_mn"}
# field names the extended assistant may ask for (tool so_lieu_ky) -> column
FIELDS = {
    "doanh_thu": "revenue_vnd_mn", "gia_von": "cost_of_goods_sold_vnd_mn", "loi_nhuan_gop": "gross_profit_vnd_mn",
    "chi_phi_ban_hang": "selling_expense_vnd_mn", "chi_phi_quan_ly": "administrative_expense_vnd_mn",
    "loi_nhuan_hoat_dong": "operating_profit_vnd_mn", "doanh_thu_tai_chinh": "finance_income_vnd_mn",
    "chi_phi_lai_vay": "interest_expense_vnd_mn", "loi_nhuan_truoc_thue": "profit_before_tax_vnd_mn",
    "thue_thu_nhap": "income_tax_expense_vnd_mn", "loi_nhuan_sau_thue": "net_income_vnd_mn",
    "khau_hao": "depreciation_amortization_vnd_mn", "cfo": "net_cash_from_operating_activities_vnd_mn",
    "capex": "capital_expenditure_vnd_mn", "dong_tien_tu_do": "free_cash_flow_vnd_mn",
    "dong_tien_dau_tu": "net_cash_from_investing_activities_vnd_mn",
    "dong_tien_tai_chinh": "net_cash_from_financing_activities_vnd_mn", "co_tuc_da_tra": "dividends_paid_vnd_mn",
    "tien": "cash_and_cash_equivalents_vnd_mn", "phai_thu": "accounts_receivable_vnd_mn", "ton_kho": "inventory_vnd_mn",
    "tai_san_ngan_han": "total_current_assets_vnd_mn", "tong_tai_san": "total_assets_vnd_mn",
    "no_ngan_han": "total_current_liabilities_vnd_mn", "no_phai_tra": "total_liabilities_vnd_mn",
    "vay_ngan_han": "short_term_debt_vnd_mn", "vay_dai_han": "long_term_debt_vnd_mn", "tong_no_vay": "total_debt_vnd_mn",
    "von_chu_so_huu": "total_equity_vnd_mn", "bien_loi_nhuan_gop": "gross_margin_pct",
    "bien_loi_nhuan_rong": "net_margin_pct", "bien_loi_nhuan_hoat_dong": "operating_margin_pct",
    "cfo_tren_doanh_thu": "cfo_margin_pct", "cfo_tren_lnst": "cfo_to_net_income_x",
}
KY = {"Q1": ("span", (1,)), "Q2": ("span", (2,)), "Q3": ("span", (3,)), "Q4": ("span", (4,)),
      "6T_DAU": ("span", (1, 2)), "6T_CUOI": ("span", (3, 4)), "9T": ("span", (1, 2, 3)),
      "QUY_GAN_NHAT": ("span", ()), "4Q_GAN_NHAT": ("ttm", ()), "TUNG_QUY": ("by_quarter", ())}


@dataclass(frozen=True)
class Period:
    kind: str                 # "span" (quarters of one year), "ttm" (last 4 quarters) or "by_quarter" (each quarter)
    quarters: tuple = ()      # for "span"
    year: int | None = None   # None: latest year with the quarters

    def label(self, year: int | None = None, end: tuple | None = None) -> str:
        y = self.year if year is None else year
        if self.kind == "ttm":
            return "4 quý gần nhất" + (f" (đến quý {end[1]}/{end[0]})" if end else "")
        if self.kind == "by_quarter":
            return f"từng quý năm {y}" if y else "từng quý"
        q = self.quarters
        name = {(1, 2): "6 tháng đầu năm", (3, 4): "6 tháng cuối năm", (1, 2, 3): "9 tháng đầu năm",
                (1,): "quý 1", (1, 2, 3, 4): "cả năm (4 quý)"}.get(q)
        if name is None:
            name = f"quý {q[0]}" if len(q) == 1 else "quý " + ", ".join(map(str, q))
        if y is None:
            return name
        return f"{name}/{y}" if name.startswith("quý") else f"{name} {y}"


def parse(t: str) -> Period | None:
    """Period named in a normalised question, or None when the question is about a fiscal year."""
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", t)]
    y = years[-1] if years else None
    if TTM.search(t):
        return Period("ttm")
    if LATEST_Q.search(t):
        return Period("span", (), None)          # resolved to the latest reported quarter
    for pat, qs in SPANS:
        if re.search(pat, t):
            return Period("span", qs, y)
    m = QUARTER.findall(t)
    if m:
        qs = tuple(sorted({int(ROMAN.get(x, x)) for x in m}))
        return Period("span", qs, y)
    if BY_Q.search(t):
        return Period("by_quarter", (), y)
    return None


class Quarterly:
    def __init__(self, df: pd.DataFrame, stock_cols: set[str]):
        self.q = df.copy()
        self.q["key"] = self.q.fiscal_year * 10 + self.q.quarter
        if {"short_term_debt_vnd_mn", "long_term_debt_vnd_mn"} <= set(self.q.columns):
            self.q["total_debt_vnd_mn"] = self.q.short_term_debt_vnd_mn.fillna(0) + self.q.long_term_debt_vnd_mn.fillna(0)
        if {"net_cash_from_operating_activities_vnd_mn", "capital_expenditure_vnd_mn"} <= set(self.q.columns):
            # same definition as the annual metric: CFO plus capex (capex carries a minus sign)
            self.q["free_cash_flow_vnd_mn"] = self.q.net_cash_from_operating_activities_vnd_mn + self.q.capital_expenditure_vnd_mn
        self.stock = set(stock_cols) | {"total_debt_vnd_mn"}
        num = [c for c in self.q.columns if c.endswith("_vnd_mn") or c.endswith("_pct")]
        self.cols = [c for c in num if c not in ("key",)]
        self.last_key = int(self.q.key.max())

    @classmethod
    def load(cls, root: Path) -> Quarterly | None:
        p = Path(root) / "quarterly" / "quarterly.csv"
        if not p.is_file():
            return None
        bs = Path(root) / "data" / "balance_sheet.csv"
        stock = set(pd.read_csv(bs, nrows=0, encoding="utf-8-sig").columns) if bs.is_file() else set()
        return cls(pd.read_csv(p, encoding="utf-8-sig"), stock)

    def is_flow(self, col: str) -> bool:
        return col not in self.stock and any(h in col for h in FLOW_HINT)

    def supports(self, col: str) -> bool:
        return col in self.cols or col in RATIOS or col in GROWTH

    def latest(self, cid: str) -> tuple[int, int] | None:
        k = self.q[self.q.company_id == cid].key
        return (int(k.max()) // 10, int(k.max()) % 10) if len(k) else None

    def rows(self, cid: str) -> pd.DataFrame:
        return self.q[self.q.company_id == cid].set_index("key")

    def resolve(self, p: Period, cid: str | None) -> tuple[list[int], int]:
        """Quarter keys of the period and its year. Latest year that has every quarter of the span, for the company
        (or for the whole dataset when cid is None)."""
        keys = set(self.rows(cid).index) if cid else set(self.q.key)
        last = max(keys) if keys else self.last_key
        if p.kind == "ttm":
            out, k = [], last
            while len(out) < 4:
                out.insert(0, k)
                k = k - 1 if k % 10 > 1 else (k // 10 - 1) * 10 + 4
            return out, last // 10
        if p.kind == "by_quarter":
            y = p.year or last // 10
            return [y * 10 + q for q in range(1, 5) if y * 10 + q in keys], y
        qs = p.quarters or (last % 10,)
        if p.year:
            return [p.year * 10 + q for q in qs], p.year
        y = last // 10 if not p.quarters else None
        if y is None:
            for yy in range(last // 10, last // 10 - 3, -1):
                if all(yy * 10 + q in keys for q in qs):
                    y = yy
                    break
            y = y or last // 10
        return [y * 10 + q for q in qs], y

    def value(self, cid: str, col: str, keys: list[int]) -> dict:
        """{"value", "parts": [(key, v)], "missing": [keys], "kind"} for one company and period."""
        r = self.rows(cid)
        missing = [k for k in keys if k not in r.index]
        have = [k for k in keys if k in r.index]
        if col in RATIOS:
            a, b = RATIOS[col]
            na, nb = self.value(cid, a, keys), self.value(cid, b, keys)
            v = na["value"] / nb["value"] * (100 if col.endswith("_pct") else 1) \
                if na["value"] is not None and nb["value"] not in (None, 0) else None
            parts = [(k, (r.at[k, a] / r.at[k, b] * (100 if col.endswith("_pct") else 1)) if r.at[k, b] else None) for k in have]
            return {"value": v, "parts": parts, "missing": missing, "kind": "ratio"}
        if col not in r.columns:
            return {"value": None, "parts": [], "missing": keys, "kind": "none"}
        parts = [(k, None if pd.isna(r.at[k, col]) else float(r.at[k, col])) for k in have]
        vals = [v for _, v in parts if v is not None]
        if missing or len(vals) < len(keys):
            v = None
        elif self.is_flow(col):
            v = float(sum(vals))
        elif col.startswith("beginning_"):
            v = parts[0][1]
        else:
            v = parts[-1][1]
        return {"value": v, "parts": parts, "missing": missing, "kind": "flow" if self.is_flow(col) else "stock"}

    @staticmethod
    def prior(keys: list[int]) -> list[int]:
        return [k - 10 for k in keys]

    def table(self, cid: str, col: str, keys: list[int]) -> pd.DataFrame:
        cur, prv = self.value(cid, col, keys), self.value(cid, col, self.prior(keys))
        pv = dict(prv["parts"])
        rows = []
        for k, v in cur["parts"]:
            p = pv.get(k - 10)
            rows.append({"Kỳ": f"Quý {k % 10}/{k // 10}", "Giá trị": v, "Cùng kỳ năm trước": p,
                         "Thay đổi %": (v / p - 1) * 100 if v is not None and p not in (None, 0) and p > 0 else None})
        return pd.DataFrame(rows)

    def rank(self, col: str, keys: list[int], ids: list[str] | None = None, n: int = 10, asc: bool = False) -> pd.DataFrame:
        cids = ids or sorted(self.q.company_id.unique())
        vals = [(c, self.value(c, col, keys)["value"]) for c in cids]
        s = pd.DataFrame([(c, v) for c, v in vals if v is not None], columns=["company_id", "value"])
        return s.sort_values("value", ascending=asc).head(n).reset_index(drop=True)
