"""FinReport Intelligence - Signal detection, scoring and scenario classification.

Three layers, all of them transparent rules (nothing is learned from the labels):
  1) Features: trends (YoY, 2-year) and a per-year peer benchmark (median, ratio to median, percentile, robust z).
     Only data up to year t is used (no look-ahead). The first year has no trend, so only levels and peers apply.
  2) Atomic signals: each signal has a condition, a measured value and evidence cells (file:field@period).
  3) Scenario layer: combinations of signals -> primary scenario, severity, overall health, risk_score.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

KEY = ["company_id", "fiscal_year"]


def ramp(x, lo, hi):
    """0 when x <= lo, 1 when x >= hi, linear in between. NaN -> 0."""
    x = np.asarray(x, dtype=float)
    r = np.clip((x - lo) / (hi - lo), 0, 1)
    return np.where(np.isnan(r), 0.0, r)


# ---------------------------------------------------------------- features
def features(m: pd.DataFrame) -> pd.DataFrame:
    f = m.sort_values(KEY).reset_index(drop=True).copy()
    g = f.groupby("company_id")

    def lag(col, k):
        v = g[col].shift(k)
        ok = g["fiscal_year"].shift(k) == f["fiscal_year"] - k
        return v.where(ok)

    for col in ["gross_margin_pct", "operating_margin_pct", "net_margin_pct", "debt_to_assets_pct",
                "dso_end_days", "dio_end_days", "current_ratio_x", "interest_coverage_x"]:
        f[f"{col}_d1"] = f[col] - lag(col, 1)
        # 2-year change; with only one year of history, fall back to the 1-year change (no extrapolation)
        f[f"{col}_d2"] = (f[col] - lag(col, 2)).fillna(f[f"{col}_d1"])

    f["ar_minus_rev_growth"] = f.accounts_receivable_growth_pct - f.revenue_growth_pct
    f["inv_minus_rev_growth"] = f.inventory_growth_pct - f.revenue_growth_pct
    f["ni_margin_trend"] = f["net_margin_pct_d2"]
    f["net_income_prev_vnd_mn"] = lag("net_income_vnd_mn", 1)

    # Peer benchmark per year; per (year, peer_group) when compute() output carries a peer_group column
    # (TH_VN: one industry at a time, see peer_groups). The synthetic dataset is one sub-industry, so no column.
    by = ["fiscal_year", "peer_group"] if "peer_group" in f.columns else "fiscal_year"
    for col in ["gross_margin_pct", "operating_margin_pct", "dso_end_days", "dio_end_days",
                "debt_to_assets_pct", "current_ratio_x", "revenue_growth_pct", "interest_coverage_x"]:
        yr = f.groupby(by)[col]
        f[f"{col}_peer_med"] = yr.transform("median")
        f[f"{col}_peer_rel"] = f[col] / f[f"{col}_peer_med"]
        f[f"{col}_peer_pct"] = yr.rank(pct=True)
        mad = yr.transform(lambda s: (s - s.median()).abs().median())
        f[f"{col}_robust_z"] = (f[col] - f[f"{col}_peer_med"]) / (1.4826 * mad)
    f["has_history"] = f["revenue_growth_pct"].notna()
    f["first_year"] = g["fiscal_year"].transform("min")
    return f


# ---------------------------------------------------------------- atomic signals
# name -> (direction, Vietnamese description used in the commentary, evidence fields)
SIGNAL_META = {
    "GM_DECLINE": ("risk", "Biên lợi nhuận gộp giảm",
                   "income_statement.csv:gross_profit_vnd_mn;revenue_vnd_mn"),
    "OM_PRESSURE": ("risk", "Biên lợi nhuận hoạt động thu hẹp mạnh",
                    "income_statement.csv:operating_profit_vnd_mn;revenue_vnd_mn"),
    "LOW_MARGIN": ("risk", "Biên lợi nhuận rất thấp/lỗ",
                   "income_statement.csv:operating_profit_vnd_mn;net_income_vnd_mn;revenue_vnd_mn"),
    "CFO_WEAK": ("risk", "Lợi nhuận chuyển hóa thành tiền yếu (CFO/NI thấp)",
                 "cashflow.csv:net_cash_from_operating_activities_vnd_mn|income_statement.csv:net_income_vnd_mn"),
    "CFO_NEGATIVE": ("risk", "CFO âm",
                     "cashflow.csv:net_cash_from_operating_activities_vnd_mn"),
    "AR_RISK": ("risk", "Phải thu tăng nhanh hơn doanh thu, DSO cao",
                "balance_sheet.csv:accounts_receivable_vnd_mn|income_statement.csv:revenue_vnd_mn"),
    "INV_RISK": ("risk", "Tồn kho tích tụ, số ngày tồn kho cao",
                 "balance_sheet.csv:inventory_vnd_mn|income_statement.csv:cost_of_goods_sold_vnd_mn;revenue_vnd_mn"),
    "DEBT_EXPANSION": ("risk", "Nợ vay tăng nhanh, đòn bẩy tăng",
                       "balance_sheet.csv:short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn"),
    "INTEREST_BURDEN": ("risk", "Khả năng trả lãi suy giảm",
                        "income_statement.csv:operating_profit_vnd_mn;interest_expense_vnd_mn"),
    "HIGH_LEVERAGE": ("risk", "Đòn bẩy ở mức cao",
                      "balance_sheet.csv:short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn"),
    "LIQUIDITY_PRESSURE": ("risk", "Áp lực thanh khoản (tiền yếu + nợ đáo hạn ngắn)",
                           "cashflow.csv:net_cash_from_operating_activities_vnd_mn|balance_sheet.csv:total_current_assets_vnd_mn;total_current_liabilities_vnd_mn|financial_notes.csv:debt_maturing_within_12m_pct"),
    "MARGIN_IMPROVEMENT": ("positive", "Biên lợi nhuận cải thiện",
                           "income_statement.csv:gross_profit_vnd_mn;operating_profit_vnd_mn;revenue_vnd_mn"),
    "DELEVERAGING": ("positive", "Giảm nợ vay và đòn bẩy",
                     "balance_sheet.csv:short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn"),
    "WC_IMPROVEMENT": ("positive", "Vốn lưu động cải thiện (DSO, DIO giảm)",
                       "balance_sheet.csv:accounts_receivable_vnd_mn;inventory_vnd_mn|income_statement.csv:revenue_vnd_mn;cost_of_goods_sold_vnd_mn"),
    "STRONG_GROWTH": ("positive", "Tăng trưởng có lợi nhuận và dòng tiền tốt",
                      "income_statement.csv:revenue_vnd_mn;operating_profit_vnd_mn|cashflow.csv:net_cash_from_operating_activities_vnd_mn"),
    "STRONG_LIQUIDITY": ("positive", "Thanh khoản mạnh so với ngành",
                         "balance_sheet.csv:total_current_assets_vnd_mn;total_current_liabilities_vnd_mn"),
    "LOW_LEVERAGE": ("positive", "Đòn bẩy thấp so với ngành",
                     "balance_sheet.csv:short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn"),
}

TH = dict(  # every threshold in one table; each has a financial meaning and can be changed live in the UI
    gm_d1=-1.5, gm_d2=-3.0, om_d2=-4.0, low_om=3.0,
    cfo_ni=0.80, ar_gap=15.0, ar_peer=1.30, dso_rise=20.0,
    inv_gap=15.0, dio_peer=1.25, dio_rise=20.0,
    debt_g=25.0, da_d1=2.5, icr=4.0, high_da=35.0,
    impr_gm=1.0, delev_g=-2.0, cr_peer_pct=0.75, low_da_pct=0.25,
    # thresholds that used to be written inline in the rules, now declared here (values unchanged)
    cfo_ni_severe=0.60,   # CFO/net income: severe level (HIGH escalation, weak cash in LIQUIDITY_PRESSURE and LIQUIDITY_STRESS)
    cfo_margin_liq=2.0,   # CFO/revenue (%) below this counts as weak cash in the liquidity signal
    debt_mat=40.0,        # % of debt maturing within 12 months; the data only holds 35, 42 and 48, so any cut-off in (35; 42] gives the same result
    icr_crit=3.0,         # ICR: critical level (together with D/A >= high_da)
    icr_liq=6.0,          # ICR: watch level, used only with the 3 other LIQUIDITY_STRESS conditions (catches the early stage)
    da_distress=30.0,     # D/A (%) for DISTRESS_BASELINE and for HIGH escalation when debt grows fast
    risk_high=0.35,       # risk_score: HIGH level
    gm_d2_scn=-4.0,       # 2-year gross-margin fall: MARGIN_DETERIORATION condition
    impr_gm_scn=2.0,      # 2-year gross-margin rise: OPERATIONAL_IMPROVEMENT condition
    top_pct=0.75,         # top 25 % of the industry
    cr_min=3.0, low_da_abs=15.0, icr_drop=0.6,
    cfo_ni_good=1.0,      # CFO/net income: good level (positive signals)
    rev_hot=1.25,         # hot revenue growth: > 1.25 × industry median
)


# Profile for listed Vietnamese companies (datapack_real/). TH above stays the default and is unchanged, so every
# result on the synthetic dataset is unchanged. TH_VN adds level rules (losses, negative equity, accumulated losses:
# what the exchange acts on) that override a "positive" scenario, and re-calibrated values for a few thresholds.
# The values marked "calibrated" come from tools/real_calibration.py, fitted on fiscal years 2023-2024 only;
# fiscal year 2025 is kept for the test (outputs/real_calibration.json).
LEVEL_TEXT = {  # code -> (Vietnamese, English); no figures, so the number-guard has nothing to check
    "NET_LOSS": ("lỗ ròng", "net loss"),
    "CONSEC_LOSS": ("lỗ hai năm liên tiếp", "losses two years in a row"),
    "NEG_EQUITY": ("vốn chủ sở hữu âm", "negative equity"),
    "ACCUM_LOSS": ("lỗ lũy kế (LNST chưa phân phối âm)", "accumulated losses (negative retained earnings)"),
}
# calibrated (fit 2023-2024, objective F1 of severity >= HIGH): icr 4 -> 3, risk_high 0.35 -> 0.65, accumulated-loss
# rule on; debt_mat 40 and high_da 35 were kept by the fit. The fit surface is almost flat: the level rules carry the gain.
TH_VN = {**TH, "level_rules": True, "accum_loss": True, "icr": 3.0, "risk_high": 0.65, "peer_by_industry": True}
MIN_PEER_GROUP = 8   # industries with fewer companies are pooled into one "other" peer group


def peer_groups(company: pd.DataFrame, min_group: int = MIN_PEER_GROUP) -> pd.Series:
    """Peer group per company: its industry, or "other" when the industry has fewer than min_group companies."""
    size = company.industry.map(company.industry.value_counts())
    return company.industry.where(size >= min_group, "other")


def level_flags(r, th=TH) -> list[str]:
    """Level rules, active only in profiles with th["level_rules"] (TH_VN). Returns LEVEL_TEXT codes."""
    if not th.get("level_rules"):
        return []
    out = []
    if r.net_income_vnd_mn < 0:
        out.append("NET_LOSS")
        if getattr(r, "net_income_prev_vnd_mn", np.nan) < 0:
            out.append("CONSEC_LOSS")
    if getattr(r, "total_equity_vnd_mn", np.nan) <= 0:
        out.append("NEG_EQUITY")
    if th.get("accum_loss") and getattr(r, "retained_earnings_vnd_mn", np.nan) < 0:
        out.append("ACCUM_LOSS")
    return out


def detect(f: pd.DataFrame, th=TH) -> pd.DataFrame:
    s = pd.DataFrame(index=f.index)
    ni_pos = f.net_income_vnd_mn > 0
    s["GM_DECLINE"] = (f.gross_margin_pct_d1 <= th["gm_d1"]) | (f.gross_margin_pct_d2 <= th["gm_d2"])
    s["OM_PRESSURE"] = f.operating_margin_pct_d2 <= th["om_d2"]
    s["LOW_MARGIN"] = (f.operating_margin_pct < th["low_om"]) | (f.net_margin_pct < 0)
    s["CFO_NEGATIVE"] = f.cfo_vnd_mn < 0
    s["CFO_WEAK"] = (ni_pos & (f.cfo_to_net_income_x < th["cfo_ni"])) | s["CFO_NEGATIVE"]
    s["AR_RISK"] = ((f.ar_minus_rev_growth >= th["ar_gap"]) &
                    ((f.dso_end_days_peer_rel >= th["ar_peer"]) | (f.dso_end_days_d2 >= th["dso_rise"])))
    s["INV_RISK"] = ((f.inv_minus_rev_growth >= th["inv_gap"]) &
                     ((f.dio_end_days_peer_rel >= th["dio_peer"]) | (f.dio_end_days_d2 >= th["dio_rise"])))
    s["DEBT_EXPANSION"] = (f.total_debt_growth_pct >= th["debt_g"]) & (f.debt_to_assets_pct_d1 >= th["da_d1"])
    icr_prev2 = f.interest_coverage_x - f.interest_coverage_x_d2
    s["INTEREST_BURDEN"] = ((f.interest_coverage_x < th["icr"]) & ~(f.interest_coverage_x_d2 > 0)) | \
                           (f.interest_coverage_x / icr_prev2 <= th["icr_drop"])   # low ICR, or ICR down >= 40 % over 2 years
    s["HIGH_LEVERAGE"] = f.debt_to_assets_pct >= th["high_da"]
    s["LIQUIDITY_PRESSURE"] = ((ni_pos & (f.cfo_to_net_income_x < th["cfo_ni_severe"])) | s["CFO_NEGATIVE"] |
                               (f.cfo_margin_pct < th["cfo_margin_liq"])) & \
                              (f.debt_maturing_12m_pct >= th["debt_mat"]) & (f.interest_coverage_x < th["icr"])
    s["MARGIN_IMPROVEMENT"] = (f.gross_margin_pct_d1 >= th["impr_gm"]) & (f.gross_margin_pct_d2 >= th["impr_gm"])
    s["DELEVERAGING"] = (f.total_debt_growth_pct <= th["delev_g"]) & (f.debt_to_assets_pct_d1 < 0)
    s["WC_IMPROVEMENT"] = (f.dso_end_days_d1 < 0) & (f.dio_end_days_d1 < 0) & \
                          (f.ar_minus_rev_growth < 0) & (f.inv_minus_rev_growth < 0)
    s["STRONG_GROWTH"] = (f.revenue_growth_pct >= f.revenue_growth_pct_peer_med) & \
                         (f.operating_margin_pct_peer_pct >= th["top_pct"]) & ni_pos & (f.cfo_to_net_income_x >= th["cfo_ni_good"])
    s["STRONG_LIQUIDITY"] = (f.current_ratio_x_peer_pct >= th["cr_peer_pct"]) & ni_pos & (f.cfo_to_net_income_x >= th["cfo_ni_good"]) & \
                            (f.current_ratio_x >= th["cr_min"])
    s["LOW_LEVERAGE"] = (f.debt_to_assets_pct_peer_pct <= th["low_da_pct"]) & (f.debt_to_assets_pct < th["low_da_abs"])
    return s.fillna(False).astype(bool)


# ---------------------------------------------------------------- risk score
def component_scores(f: pd.DataFrame) -> pd.DataFrame:
    c = pd.DataFrame(index=f.index)
    cfo_ni = f.cfo_to_net_income_x.where(f.net_income_vnd_mn > 0)
    cash = np.maximum(ramp(-cfo_ni, -1.0, -0.2), np.where(f.cfo_vnd_mn < 0, 1.0, 0.0))
    cash = np.maximum(cash, ramp(-f.cfo_margin_pct, -10, 0))
    c["cash_quality"] = cash
    c["profitability"] = np.maximum.reduce([
        ramp(-f.operating_margin_pct, -12, 0),
        ramp(-f.gross_margin_pct_d2, 1.0, 7.0),
        ramp(-f.operating_margin_pct_d2, 1.0, 8.0)])
    c["receivables"] = np.maximum(ramp(f.dso_end_days_peer_rel, 1.1, 2.1) * ramp(f.ar_minus_rev_growth, 0, 20),
                                  ramp(f.dso_end_days_peer_rel, 1.4, 2.4))
    c["inventory"] = np.maximum(ramp(f.dio_end_days_peer_rel, 1.1, 2.0) * ramp(f.inv_minus_rev_growth, 0, 20),
                                ramp(f.dio_end_days_peer_rel, 1.4, 2.2))
    c["leverage"] = np.maximum.reduce([
        ramp(f.debt_to_assets_pct, 22, 40),
        ramp(-f.interest_coverage_x, -8, -1),
        ramp(f.total_debt_growth_pct, 10, 50) * ramp(f.debt_to_assets_pct_d1, 0, 5)])
    c["liquidity"] = np.maximum(ramp(-f.current_ratio_x, -2.2, -1.5),
                                ramp(f.debt_maturing_12m_pct, 36, 50) * np.maximum(cash, 0.3))
    return c


WEIGHTS = {"cash_quality": 0.22, "profitability": 0.22, "receivables": 0.14,
           "inventory": 0.14, "leverage": 0.18, "liquidity": 0.10}


def risk_score(c: pd.DataFrame) -> pd.Series:
    # 50 % weighted average + 50 % worst component (one severe isolated risk still shows up)
    wavg = sum(c[k] * w for k, w in WEIGHTS.items())
    worst = c[list(WEIGHTS)].max(axis=1)
    return (0.5 * wavg + 0.5 * worst).clip(0, 1)


# ---------------------------------------------------------------- scenario layer
POSITIVE = {"NORMAL_STABLE", "STRONG_PERFORMANCE", "OPERATIONAL_IMPROVEMENT", "FINANCIAL_RECOVERY"}
RISK_SIGNALS = [k for k, v in SIGNAL_META.items() if v[0] == "risk"]
MATERIAL_PEER = 1.5   # secondary tags (receivables/inventory) only when >= 50 % above the industry median


def _scenario(r, sig, was_distressed, th=TH):
    lev = bool(sig.DEBT_EXPANSION or sig.HIGH_LEVERAGE)
    families = int(sig.GM_DECLINE) + int(sig.AR_RISK) + int(sig.INV_RISK) + int(lev)
    distress_now = bool(sig.LOW_MARGIN and r.debt_to_assets_pct >= th["da_distress"])
    improving = bool(sig.MARGIN_IMPROVEMENT and (sig.DELEVERAGING or sig.WC_IMPROVEMENT))
    cash_weak = bool(sig.CFO_NEGATIVE or (r.net_income_vnd_mn > 0 and r.cfo_to_net_income_x < th["cfo_ni_severe"]))
    wc_build = bool((r.ar_minus_rev_growth >= th["ar_gap"]) or (r.inv_minus_rev_growth >= th["inv_gap"]))

    if families >= 3:
        return "MULTI_FACTOR_STRESS"
    if distress_now and not improving:
        return "DISTRESS_BASELINE"
    if was_distressed and improving:
        return "FINANCIAL_RECOVERY"
    if cash_weak and wc_build and r.debt_maturing_12m_pct >= th["debt_mat"] and r.interest_coverage_x < th["icr_liq"]:
        return "LIQUIDITY_STRESS"
    if sig.GM_DECLINE and (sig.OM_PRESSURE or r.gross_margin_pct_d2 <= th["gm_d2_scn"]):
        return "MARGIN_DETERIORATION"
    if sig.DEBT_EXPANSION:
        return "DEBT_EXPANSION"
    if sig.INV_RISK and not sig.AR_RISK:
        return "INVENTORY_BUILDUP"
    if sig.AR_RISK and not sig.INV_RISK and r.revenue_growth_pct < r.revenue_growth_pct_peer_med * th["rev_hot"]:
        return "RECEIVABLES_RISK"
    if sig.CFO_WEAK and (sig.AR_RISK or sig.INV_RISK or wc_build):
        # top-of-industry margin but cash does not come in -> PROFIT_CASH_DIVERGENCE
        # hot revenue growth, average margin, cash does not come in -> REVENUE_GROWTH_WEAK_CASH
        return "PROFIT_CASH_DIVERGENCE" if r.operating_margin_pct_peer_pct >= th["top_pct"] else "REVENUE_GROWTH_WEAK_CASH"
    if improving and r.gross_margin_pct_d2 >= th["impr_gm_scn"]:
        return "OPERATIONAL_IMPROVEMENT"
    if sig.STRONG_GROWTH and sig.LOW_LEVERAGE:
        return "STRONG_PERFORMANCE"
    if improving:
        return "OPERATIONAL_IMPROVEMENT"
    if sig.GM_DECLINE:
        return "MARGIN_DETERIORATION"
    if sig.CFO_WEAK:
        return "PROFIT_CASH_DIVERGENCE" if r.operating_margin_pct_peer_pct >= th["top_pct"] else "REVENUE_GROWTH_WEAK_CASH"
    return "NORMAL_STABLE"


def _severity(r, sig, scenario, risk, th=TH):
    """Escalation ladder: each step has an explicit financial reason (returned as Vietnamese text for the UI)."""
    lv = level_flags(r, th)
    if lv:                              # TH_VN only: a level rule is never switched off by a positive scenario
        return "CRITICAL", "Mức tuyệt đối: " + "; ".join(LEVEL_TEXT[k][0] for k in lv)
    if scenario in POSITIVE:
        return "LOW", "Không có tín hiệu rủi ro chính"
    n_risk = sum(bool(sig[k]) for k in RISK_SIGNALS)
    if r.net_income_vnd_mn < 0 or sig.CFO_NEGATIVE:
        return "CRITICAL", "Lỗ ròng hoặc CFO âm"
    if r.interest_coverage_x < th["icr_crit"] and r.debt_to_assets_pct >= th["high_da"]:
        return "CRITICAL", f"Đòn bẩy cao (D/A≥{th['high_da']:g}%) và ICR<{th['icr_crit']:g}"
    if n_risk >= 1 and (risk >= th["risk_high"] or (r.net_income_vnd_mn > 0 and r.cfo_to_net_income_x < th["cfo_ni_severe"])
                        or r.interest_coverage_x < th["icr"] or sig.OM_PRESSURE
                        or (sig.DEBT_EXPANSION and r.debt_to_assets_pct >= th["da_distress"])):
        return "HIGH", (f"Tín hiệu rủi ro + (risk≥{th['risk_high']:g} | CFO/NI<{th['cfo_ni_severe']:g} | ICR<{th['icr']:g} | "
                        f"biên HĐ giảm mạnh | nợ tăng nhanh khi D/A≥{th['da_distress']:g}%)")
    if n_risk >= 1:
        return "MEDIUM", "Có tín hiệu rủi ro ở mức sớm"
    return "LOW", "Không có tín hiệu rủi ro chính"


def _health(scenario, severity, n_risk):
    if severity == "CRITICAL" and scenario in POSITIVE:
        return "HIGH_RISK"   # only reachable through a level rule (TH_VN); positive scenarios are LOW otherwise
    if scenario == "FINANCIAL_RECOVERY":
        return "RECOVERING"
    if scenario in POSITIVE:
        return "HEALTHY"
    if severity == "CRITICAL":
        return "HIGH_RISK"
    if severity == "HIGH" and scenario in {"MARGIN_DETERIORATION", "LIQUIDITY_STRESS", "MULTI_FACTOR_STRESS"}:
        return "HIGH_RISK"   # structural decline: profitability / liquidity / multi-factor
    if severity == "LOW" and n_risk == 0:
        return "HEALTHY"
    return "WATCH"


SEV_FLOOR = {"CRITICAL": 0.72, "HIGH": 0.42, "MEDIUM": 0.20, "LOW": 0.0}
SEV_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


class _Rec(dict):
    """A row as a dict with attribute access (r.col): same reads as a pandas row, about 10x faster in the loop below."""
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k) from None


def classify(f: pd.DataFrame, s: pd.DataFrame, risk: pd.Series, th=TH) -> pd.DataFrame:
    rows, seen = [], {}
    recs = dict(zip(f.index, map(_Rec, f.to_dict("records"))))
    sigs = dict(zip(s.index, map(_Rec, s.to_dict("records"))))
    for i in f.index:
        r, sig = recs[i], sigs[i]
        sc = _scenario(r, sig, seen.get(r.company_id, False), th)
        seen[r.company_id] = seen.get(r.company_id, False) or bool(sig.LOW_MARGIN and r.debt_to_assets_pct >= th["da_distress"])
        sev, sev_reason = _severity(r, sig, sc, risk[i], th)
        n_risk = sum(bool(sig[k]) for k in RISK_SIGNALS)
        rs = float(risk[i]) if (sc in POSITIVE and sev == "LOW") else max(float(risk[i]), SEV_FLOOR[sev])
        rows.append({"scenario": sc, "severity": sev, "severity_reason": sev_reason,
                     "level_flags": ";".join(level_flags(r, th)),
                     "health": _health(sc, sev, n_risk), "risk_score": round(rs, 4), "n_risk_signals": n_risk})
    return pd.DataFrame(rows, index=f.index)


def tags_for(scenario: str, sig: pd.Series, r: pd.Series) -> list[str]:
    """Atomic signals -> tags from the public taxonomy. Only signals that are on become tags."""
    on = {k for k, v in sig.items() if v}
    ar_mat = r.dso_end_days_peer_rel >= MATERIAL_PEER
    inv_mat = r.dio_end_days_peer_rel >= MATERIAL_PEER
    T = {
        "NORMAL_STABLE": [],
        "MULTI_FACTOR_STRESS": [("GM_DECLINE" in on, "MARGIN_DETERIORATION"), ("AR_RISK" in on, "RECEIVABLES_RISK"),
                                ("INV_RISK" in on, "INVENTORY_RISK"),
                                (bool(on & {"DEBT_EXPANSION", "HIGH_LEVERAGE"}), "LEVERAGE_RISK")],
        "DISTRESS_BASELINE": [("LOW_MARGIN" in on, "LOW_MARGIN"), ("HIGH_LEVERAGE" in on, "HIGH_LEVERAGE"),
                              (bool(on & {"LIQUIDITY_PRESSURE", "CFO_NEGATIVE"}), "LIQUIDITY_PRESSURE")],
        "FINANCIAL_RECOVERY": [("MARGIN_IMPROVEMENT" in on, "MARGIN_RECOVERY"), ("DELEVERAGING" in on, "DELEVERAGING"),
                               ("WC_IMPROVEMENT" in on, "WORKING_CAPITAL_IMPROVEMENT")],
        "OPERATIONAL_IMPROVEMENT": [("MARGIN_IMPROVEMENT" in on, "MARGIN_IMPROVEMENT"),
                                    ("WC_IMPROVEMENT" in on, "WORKING_CAPITAL_IMPROVEMENT"),
                                    ("DELEVERAGING" in on, "DELEVERAGING")],
        "STRONG_PERFORMANCE": [("STRONG_GROWTH" in on, "STRONG_GROWTH"), ("STRONG_LIQUIDITY" in on, "STRONG_LIQUIDITY"),
                               ("LOW_LEVERAGE" in on, "LOW_LEVERAGE")],
        "LIQUIDITY_STRESS": [(True, "LIQUIDITY_STRESS"), (True, "WORKING_CAPITAL_PRESSURE"),
                             ("AR_RISK" in on and ar_mat, "RECEIVABLES_RISK"), (inv_mat, "INVENTORY_RISK")],
        "PROFIT_CASH_DIVERGENCE": [(True, "PROFIT_CASH_DIVERGENCE"),
                                   (bool(on & {"AR_RISK", "INV_RISK"}), "WORKING_CAPITAL_PRESSURE")],
        "REVENUE_GROWTH_WEAK_CASH": [("CFO_WEAK" in on, "CFO_WEAKNESS"), ("AR_RISK" in on and ar_mat, "RECEIVABLES_RISK"),
                                     ("INV_RISK" in on and inv_mat, "INVENTORY_RISK")],
        "RECEIVABLES_RISK": [(True, "RECEIVABLES_RISK"), ("CFO_WEAK" in on, "CFO_PRESSURE")],
        "INVENTORY_BUILDUP": [(True, "INVENTORY_RISK"), ("CFO_WEAK" in on, "CFO_PRESSURE")],
        "DEBT_EXPANSION": [(True, "LEVERAGE_RISK"), ("INTEREST_BURDEN" in on, "INTEREST_BURDEN")],
        "MARGIN_DETERIORATION": [("GM_DECLINE" in on, "GROSS_MARGIN_DECLINE"), ("OM_PRESSURE" in on, "PROFITABILITY_PRESSURE")],
    }
    return [name for cond, name in T[scenario] if cond]
