"""Round 3 features (docs/design-scorecard-brief.md): one row per company-year, dated at the prediction date.

Three groups, every value known *before* the prediction date (the day the fiscal-year statements were published):

- accounting: Altman Z'' ratios (WC/TA, RE/TA, EBIT/TA, book equity/TL) and the published Z'' score, profitability,
  leverage, liquidity, cash conversion, growth, loss history, and the round-2 engine's risk score;
- market (adjusted prices up to the prediction date): 12-month excess return over the median stock, 12-month
  volatility, log market cap, log price, and the naive distance to default of Bharath & Shumway (2008);
- notices (exchange and company disclosures in the 12 months before the prediction date): qualified / adverse /
  disclaimed audit opinion, late filing or filing extension, explanation of a profit gap before vs after audit,
  auditor change, chief accountant / CFO resignation, tax penalty; plus the exchange status at the prediction date.

Title rules for notices are written on notices from 2023 onward only (same discipline as tools/history_labels.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
from history_labels import classify, fold  # noqa: E402

KEY = ["company_id", "fiscal_year"]
PAR_VND = 10_000          # par value of Vietnamese shares: shares = share capital / 10,000 VND


# ---------------------------------------------------------------- accounting
def accounting(dp: Path) -> pd.DataFrame:
    d = dp / "data"
    rd = lambda f: pd.read_csv(d / f, encoding="utf-8-sig")  # noqa: E731
    is_, bs, cf = rd("income_statement.csv"), rd("balance_sheet.csv"), rd("cashflow.csv")
    m = is_.merge(bs, on=KEY).merge(cf[KEY + ["net_cash_from_operating_activities_vnd_mn"]], on=KEY)
    ta = m.total_assets_vnd_mn.where(m.total_assets_vnd_mn > 0)
    tl = m.total_liabilities_vnd_mn.where(m.total_liabilities_vnd_mn > 0)
    f = m[KEY].copy()
    f["wc_ta"] = (m.total_current_assets_vnd_mn - m.total_current_liabilities_vnd_mn) / ta
    f["re_ta"] = m.retained_earnings_vnd_mn / ta
    f["ebit_ta"] = m.operating_profit_vnd_mn / ta
    f["bve_tl"] = (m.total_equity_vnd_mn / tl).clip(-5, 20)
    f["altman_z2"] = 3.25 + 6.56 * f.wc_ta + 3.26 * f.re_ta + 6.72 * f.ebit_ta + 1.05 * f.bve_tl
    f["ni_ta"] = m.net_income_vnd_mn / ta
    f["tl_ta"] = m.total_liabilities_vnd_mn / ta
    f["cash_ta"] = m.cash_and_cash_equivalents_vnd_mn / ta
    f["cfo_tl"] = (m.net_cash_from_operating_activities_vnd_mn / tl).clip(-5, 5)
    debt = m.short_term_debt_vnd_mn + m.long_term_debt_vnd_mn
    f["st_debt_share"] = (m.short_term_debt_vnd_mn / debt.where(debt > 0)).fillna(0)
    f["icr_capped"] = (m.operating_profit_vnd_mn / m.interest_expense_vnd_mn.where(m.interest_expense_vnd_mn > 0)).clip(-10, 20).fillna(20)
    f["net_loss"] = (m.net_income_vnd_mn < 0).astype(int)
    f["neg_equity"] = (m.total_equity_vnd_mn <= 0).astype(int)
    f["log_assets"] = np.log(ta)
    f = f.sort_values(KEY)
    g = f.groupby("company_id")
    prev_ok = g.fiscal_year.shift(1) == f.fiscal_year - 1
    rev = m.set_index(KEY).revenue_vnd_mn.reindex(pd.MultiIndex.from_frame(f[KEY])).to_numpy()
    f["_rev"] = rev
    f["sales_growth"] = (f._rev / g._rev.shift(1) - 1).where(prev_ok).clip(-1, 3)
    f["ni_ta_change"] = (f.ni_ta - g.ni_ta.shift(1)).where(prev_ok)
    f["loss_prev"] = g.net_loss.shift(1).where(prev_ok)
    for c in ("wc_ta", "re_ta", "ebit_ta", "ni_ta", "tl_ta", "cash_ta"):
        f[c] = f[c].clip(-3, 3)
    return f.drop(columns="_rev")


# ---------------------------------------------------------------- market
def _prices(cache: Path, tk: str) -> pd.DataFrame:
    p = cache / "prices" / f"{tk}.json"
    if not p.is_file():
        return pd.DataFrame()
    d = pd.DataFrame(json.loads(p.read_bytes()).get("data", []))
    if d.empty:
        return d
    d["date"] = pd.to_datetime(d.date)
    return d.sort_values("date")[["date", "close", "adClose", "nmVolume"]]


def market(cache: Path, rows: pd.DataFrame, shares: pd.Series, debt_face: pd.Series) -> pd.DataFrame:
    """rows: company_id, fiscal_year, prediction_date. shares (count) and debt_face (VND million) indexed like rows."""
    out = []
    for tk, g in rows.groupby("company_id"):
        px = _prices(cache, tk)
        for i, r in g.iterrows():
            rec = {"company_id": tk, "fiscal_year": r.fiscal_year}
            if not px.empty:
                t = pd.Timestamp(r.prediction_date)
                w = px[(px.date < t) & (px.date >= t - pd.DateOffset(months=12))]
                if len(w) >= 120:
                    ret = np.log(w.adClose).diff().dropna()
                    sig_e = float(ret.std() * np.sqrt(252))
                    r12 = float(w.adClose.iloc[-1] / w.adClose.iloc[0] - 1)
                    price = float(w.close.iloc[-1])                         # thousand VND
                    e = price * 1000 * shares.get(i, np.nan) / 1e6          # VND million
                    fdebt = debt_face.get(i, np.nan)
                    rec.update(ret_12m=r12, vol_12m=sig_e, log_price=np.log(max(price, 0.1)),
                               log_mcap=np.log(e) if e and e > 0 else np.nan,
                               zero_volume_share=float((w.nmVolume <= 0).mean()))
                    if e and e > 0 and fdebt is not None and not np.isnan(fdebt):
                        f = max(fdebt, 1e-6)
                        sig_d = 0.05 + 0.25 * sig_e
                        sig_v = e / (e + f) * sig_e + f / (e + f) * sig_d
                        rec["naive_dd"] = (np.log((e + f) / f) + (r12 - 0.5 * sig_v ** 2)) / sig_v if sig_v > 0 else np.nan
            out.append(rec)
    m = pd.DataFrame(out)
    if "ret_12m" in m:   # excess over the cross-sectional median of the same fiscal year
        m["exret_12m"] = (m.ret_12m - m.groupby("fiscal_year").ret_12m.transform("median")).clip(-1, 3)
    if "naive_dd" in m:   # nearly debt-free firms give DD in the thousands; cap before fitting (no outcome used)
        m["naive_dd"] = m.naive_dd.clip(-5, 20)
    return m


# ---------------------------------------------------------------- notices
NOTICE_RULES = {
    "audit_modified": r"y kien (?:kiem toan )?(?:ngoai tru|tu choi|trai nguoc)|ngoai tru (?:cua|trong) (?:bao cao|y kien)|khong dua ra y kien",
    "late_filing": r"cham (?:cong bo|nop|cbtt)|gia han (?:cong bo|nop|thoi gian cong bo)|vi pham (?:nghia vu )?cong bo thong tin",
    "profit_gap_explained": r"giai trinh[^.]{0,80}(?:chenh lech|truoc va sau kiem toan|sau kiem toan|sau soat xet)",
    "auditor_change": r"thay doi (?:cong ty|don vi|to chuc) kiem toan|lua chon lai (?:cong ty|don vi) kiem toan",
    "cfo_resign": r"(?:mien nhiem|tu nhiem|thoi giu chuc|tu chuc|cham dut)[^.]{0,60}(?:ke toan truong|giam doc tai chinh)",
    "tax_penalty": r"xu phat[^.]{0,60}thue|truy thu thue|cuong che[^.]{0,40}thue",
}
OUT_OF_STATUS = re.compile(r"ra khoi (?:dien|tinh trang)|thoat khoi dien|duoc giao dich (?:binh thuong|tro lai|toan thoi gian)")


def notice_flags(notices: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    n = notices.assign(f=notices.title.map(fold), d=pd.to_datetime(notices.date), kind=notices.title.map(classify))
    out = []
    for tk, g in rows.groupby("company_id"):
        e = n[n.company_id == tk].sort_values("d")
        for _, r in g.iterrows():
            t = pd.Timestamp(r.prediction_date)
            w = e[(e.d < t) & (e.d >= t - pd.DateOffset(months=12))]
            rec = {"company_id": tk, "fiscal_year": r.fiscal_year}
            for k, pat in NOTICE_RULES.items():
                rec[k] = int(w.f.str.contains(pat, regex=True).any())
            before = e[e.d < t]
            into = before[before.kind.isin(["WARNING", "CONTROL", "RESTRICTED_TRADING", "SUSPENSION"])]
            out_ = before[before.f.str.contains(OUT_OF_STATUS)]
            last_in = into.d.max() if len(into) else pd.NaT
            last_out = out_.d.max() if len(out_) else pd.NaT
            rec["under_status"] = int(pd.notna(last_in) and (pd.isna(last_out) or last_in > last_out))
            out.append(rec)
    return pd.DataFrame(out)
