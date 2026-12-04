"""FinReport Intelligence - End-to-end pipeline:
Load → Validate → Calculate → Trend & Peer → Signals → Verify → Explain/Trace → Number-guard → Outputs
Usage: python -I pipeline.py <datapack_dir> <out_dir>
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as M
from . import signals as S
from . import guard as G

MODEL_NAME = "FinReport-RuleEngine-v1.0 (Python/pandas, rule-based + peer benchmark)"
TEMPLATE_METRICS = ["revenue_growth_pct", "gross_margin_pct", "operating_margin_pct", "net_margin_pct",
                    "current_ratio_x", "quick_ratio_x", "debt_to_assets_pct", "debt_to_equity_x", "roa_pct",
                    "roe_pct", "cfo_margin_pct", "cfo_to_net_income_x", "free_cash_flow_vnd_mn", "dso_days",
                    "inventory_days", "dpo_days", "interest_coverage_x", "working_capital_vnd_mn"]
ROUND = {"_pct": 4, "_x": 4, "_days": 2, "_vnd_mn": 0}


def _round(col, v):
    for suf, d in ROUND.items():
        if col.endswith(suf):
            return v if pd.isna(v) else (int(round(v)) if d == 0 else round(float(v), d))
    return v


# ---------------------------------------------------------------- verify (independent of the vectorised code)
def _div(a, b, zero_is_nan=False):
    """Scalar division with pandas semantics (x/0 = ±inf, 0/0 = NaN), so real data with a zero denominator
    (no borrowings, no inventory) is compared instead of raising ZeroDivisionError."""
    if b == 0:
        return np.nan if zero_is_nan or a == 0 else np.sign(a) * np.inf
    return a / b


def verify_row(raw_idx: dict, cid: str, yr: int, mrow: pd.Series) -> list[str]:
    """Recompute each metric directly from the raw cells (scalar code) and compare with the pipeline result."""
    i, b, c = raw_idx["is"].get((cid, yr)), raw_idx["bs"].get((cid, yr)), raw_idx["cf"].get((cid, yr))
    bp = raw_idx["bs"].get((cid, yr - 1))
    ip = raw_idx["is"].get((cid, yr - 1))
    chk = {
        "gross_margin_pct": _div(i["gross_profit_vnd_mn"], i["revenue_vnd_mn"]) * 100,
        "operating_margin_pct": _div(i["operating_profit_vnd_mn"], i["revenue_vnd_mn"]) * 100,
        "net_margin_pct": _div(i["net_income_vnd_mn"], i["revenue_vnd_mn"]) * 100,
        "current_ratio_x": _div(b["total_current_assets_vnd_mn"], b["total_current_liabilities_vnd_mn"]),
        "debt_to_assets_pct": _div(b["short_term_debt_vnd_mn"] + b["long_term_debt_vnd_mn"], b["total_assets_vnd_mn"]) * 100,
        "cfo_margin_pct": _div(c["net_cash_from_operating_activities_vnd_mn"], i["revenue_vnd_mn"]) * 100,
        "free_cash_flow_vnd_mn": c["net_cash_from_operating_activities_vnd_mn"] + c["capital_expenditure_vnd_mn"],
        "interest_coverage_x": _div(i["operating_profit_vnd_mn"], i["interest_expense_vnd_mn"], zero_is_nan=True),
        "working_capital_vnd_mn": b["total_current_assets_vnd_mn"] - b["total_current_liabilities_vnd_mn"],
        "quick_ratio_x": _div(b["cash_and_cash_equivalents_vnd_mn"] + b["accounts_receivable_vnd_mn"], b["total_current_liabilities_vnd_mn"]),
        "debt_to_equity_x": _div(b["short_term_debt_vnd_mn"] + b["long_term_debt_vnd_mn"], b["total_equity_vnd_mn"]),
    }
    if i["net_income_vnd_mn"] != 0:
        chk["cfo_to_net_income_x"] = _div(c["net_cash_from_operating_activities_vnd_mn"], i["net_income_vnd_mn"])
    if bp is not None and ip is not None:
        chk["revenue_growth_pct"] = _div(i["revenue_vnd_mn"] - ip["revenue_vnd_mn"], abs(ip["revenue_vnd_mn"])) * 100
        chk["dso_days"] = _div((b["accounts_receivable_vnd_mn"] + bp["accounts_receivable_vnd_mn"]) / 2, i["revenue_vnd_mn"]) * 365
        chk["inventory_days"] = _div((b["inventory_vnd_mn"] + bp["inventory_vnd_mn"]) / 2, i["cost_of_goods_sold_vnd_mn"]) * 365
        chk["dpo_days"] = _div((b["accounts_payable_vnd_mn"] + bp["accounts_payable_vnd_mn"]) / 2, i["cost_of_goods_sold_vnd_mn"]) * 365
        chk["roa_pct"] = _div(i["net_income_vnd_mn"], (b["total_assets_vnd_mn"] + bp["total_assets_vnd_mn"]) / 2) * 100
        chk["roe_pct"] = _div(i["net_income_vnd_mn"], (b["total_equity_vnd_mn"] + bp["total_equity_vnd_mn"]) / 2) * 100
    fails = []
    # a blank input cell is a data error; flag it here so equal_nan below only forgives NaN from a zero denominator
    blank = [k for row in (i, b, c) for k, v in row.items() if k not in ("company_id", "fiscal_year") and pd.isna(v)]
    if blank:
        fails.append("blank cell: " + ", ".join(blank))
    for k, v in chk.items():
        if not np.isclose(v, mrow[k], rtol=1e-9, atol=1e-6, equal_nan=True):
            fails.append(f"{k}: pipeline={mrow[k]} recompute={v}")
    # accounting identities for this company-year
    if abs(b["total_assets_vnd_mn"] - b["total_liabilities_vnd_mn"] - b["total_equity_vnd_mn"]) > 1:
        fails.append("A≠L+E")
    if abs(c["ending_cash_vnd_mn"] - b["cash_and_cash_equivalents_vnd_mn"]) > 1:
        fails.append("Ending cash≠BS cash")
    return fails


# ---------------------------------------------------------------- explain
def _fmt(v, unit, lang="vi"):
    if pd.isna(v):
        return "n/a"
    day, pp = ("days", "pp") if lang == "en" else ("ngày", "điểm %")
    return {"%": f"{v:.1f}%", "x": f"{v:.2f}x", "d": f"{v:.0f} {day}", "pp": f"{v:+.1f} {pp}"}[unit]


def explain(r: pd.Series, sig: pd.Series, scenario: str, severity: str, lang: str = "vi",
            level: str = "") -> tuple[str, str]:
    """Return (alert_reason with figures, evidence_fields traced as file:field@period).
    lang="vi" (default, used in the output files) or "en" (English UI). Both use the same numbers and both pass the number-guard."""
    y, y1, y2 = int(r.fiscal_year), int(r.fiscal_year) - 1, int(r.fiscal_year) - 2
    first = int(r.first_year)
    span2 = f"{max(y2, first)}-{y}" if y > first else f"{y}"
    span1 = f"{y1}-{y}" if r.has_history else f"{y}"     # never cite a year that has no data
    en = lang == "en"
    f = lambda v, u: _fmt(v, u, lang)  # noqa: E731
    L = lambda vi, eng: eng if en else vi  # noqa: E731
    parts, ev = [], []

    def add(text, evidence):
        parts.append(text)
        ev.append(evidence)

    on = {k for k, v in sig.items() if v}
    if "GM_DECLINE" in on or "MARGIN_IMPROVEMENT" in on:
        add(L(f"Biên gộp {f(r.gross_margin_pct, '%')} ({f(r.gross_margin_pct_d2, 'pp')} so với {max(y2, first)}; "
              f"median ngành {f(r.gross_margin_pct_peer_med, '%')})",
              f"Gross margin {f(r.gross_margin_pct, '%')} ({f(r.gross_margin_pct_d2, 'pp')} vs {max(y2, first)}; "
              f"industry median {f(r.gross_margin_pct_peer_med, '%')})"),
            f"income_statement.csv:gross_profit_vnd_mn;revenue_vnd_mn@{span2}")
    if "OM_PRESSURE" in on or "LOW_MARGIN" in on:
        add(L(f"Biên LN hoạt động {f(r.operating_margin_pct, '%')} ({f(r.operating_margin_pct_d2, 'pp')}), "
              f"biên ròng {f(r.net_margin_pct, '%')}",
              f"Operating margin {f(r.operating_margin_pct, '%')} ({f(r.operating_margin_pct_d2, 'pp')}), "
              f"net margin {f(r.net_margin_pct, '%')}"),
            f"income_statement.csv:operating_profit_vnd_mn;net_income_vnd_mn;revenue_vnd_mn@{span2}")
    if on & {"CFO_WEAK", "CFO_NEGATIVE"}:
        cn = f(r.cfo_to_net_income_x, 'x') if r.net_income_vnd_mn > 0 else L("N/M (LNST ≤ 0)", "N/M (net income ≤ 0)")
        add(L(f"CFO {r.cfo_vnd_mn:,.0f} tr.VND, CFO/LNST {cn}, CFO margin {f(r.cfo_margin_pct, '%')}",
              f"CFO {r.cfo_vnd_mn:,.0f} VND mn, CFO/net income {cn}, CFO margin {f(r.cfo_margin_pct, '%')}"),
            f"cashflow.csv:net_cash_from_operating_activities_vnd_mn@{y}|income_statement.csv:net_income_vnd_mn;revenue_vnd_mn@{y}")
    if "AR_RISK" in on or (scenario == "LIQUIDITY_STRESS"):
        add(L(f"Phải thu tăng {f(r.accounts_receivable_growth_pct, '%')} vs doanh thu {f(r.revenue_growth_pct, '%')}; "
              f"DSO cuối kỳ {f(r.dso_end_days, 'd')} (ngành {f(r.dso_end_days_peer_med, 'd')})",
              f"Receivables up {f(r.accounts_receivable_growth_pct, '%')} vs revenue {f(r.revenue_growth_pct, '%')}; "
              f"period-end DSO {f(r.dso_end_days, 'd')} (industry {f(r.dso_end_days_peer_med, 'd')})"),
            f"balance_sheet.csv:accounts_receivable_vnd_mn@{span1}|income_statement.csv:revenue_vnd_mn@{span1}")
    if "INV_RISK" in on or (scenario == "LIQUIDITY_STRESS"):
        add(L(f"Tồn kho tăng {f(r.inventory_growth_pct, '%')}; số ngày tồn kho cuối kỳ {f(r.dio_end_days, 'd')} "
              f"(ngành {f(r.dio_end_days_peer_med, 'd')})",
              f"Inventory up {f(r.inventory_growth_pct, '%')}; period-end inventory days {f(r.dio_end_days, 'd')} "
              f"(industry {f(r.dio_end_days_peer_med, 'd')})"),
            f"balance_sheet.csv:inventory_vnd_mn@{span1}|income_statement.csv:cost_of_goods_sold_vnd_mn@{y}")
    if on & {"DEBT_EXPANSION", "HIGH_LEVERAGE", "DELEVERAGING", "LOW_LEVERAGE"}:
        g = "" if pd.isna(r.total_debt_growth_pct) else L(f"Nợ vay {r.total_debt_growth_pct:+.1f}% YoY, ",
                                                           f"Debt {r.total_debt_growth_pct:+.1f}% YoY, ")
        add(f"{g}D/A {f(r.debt_to_assets_pct, '%')} ({L('ngành', 'industry')} {f(r.debt_to_assets_pct_peer_med, '%')})",
            f"balance_sheet.csv:short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn@{span1}")
    if "INTEREST_BURDEN" in on:
        add(f"ICR {f(r.interest_coverage_x, 'x')} ({L('từ', 'from')} {f(r.interest_coverage_x - r.interest_coverage_x_d2, 'x')})",
            f"income_statement.csv:operating_profit_vnd_mn;interest_expense_vnd_mn@{span2}")
    if "LIQUIDITY_PRESSURE" in on or scenario == "LIQUIDITY_STRESS":
        add(L(f"Nợ đáo hạn ≤12 tháng {r.debt_maturing_12m_pct:.0f}%, current ratio {f(r.current_ratio_x, 'x')}",
              f"Debt maturing ≤12 months {r.debt_maturing_12m_pct:.0f}%, current ratio {f(r.current_ratio_x, 'x')}"),
            f"financial_notes.csv:debt_maturing_within_12m_pct@{y}|balance_sheet.csv:total_current_assets_vnd_mn;total_current_liabilities_vnd_mn@{y}")
    if "WC_IMPROVEMENT" in on and scenario in S.POSITIVE:
        add(L(f"DSO cuối kỳ {f(r.dso_end_days, 'd')} ({r.dso_end_days_d1:+.0f}), DIO {f(r.dio_end_days, 'd')} ({r.dio_end_days_d1:+.0f})",
              f"Period-end DSO {f(r.dso_end_days, 'd')} ({r.dso_end_days_d1:+.0f}), DIO {f(r.dio_end_days, 'd')} ({r.dio_end_days_d1:+.0f})"),
            f"balance_sheet.csv:accounts_receivable_vnd_mn;inventory_vnd_mn@{span1}|income_statement.csv:revenue_vnd_mn;cost_of_goods_sold_vnd_mn@{y}")
    if scenario == "STRONG_PERFORMANCE":
        add(L(f"Tăng trưởng DT {f(r.revenue_growth_pct, '%')}, biên HĐ {f(r.operating_margin_pct, '%')} (top ngành), "
              f"current ratio {f(r.current_ratio_x, 'x')}",
              f"Revenue growth {f(r.revenue_growth_pct, '%')}, operating margin {f(r.operating_margin_pct, '%')} (industry top), "
              f"current ratio {f(r.current_ratio_x, 'x')}"),
            f"income_statement.csv:revenue_vnd_mn;operating_profit_vnd_mn@{span1}|balance_sheet.csv:total_current_assets_vnd_mn;total_current_liabilities_vnd_mn@{y}")
    if level:   # level rules (TH_VN profile only); no figures in this clause
        codes = level.split(";")
        add(L("Mức tuyệt đối: " + ", ".join(S.LEVEL_TEXT[k][0] for k in codes),
              "Level rules: " + ", ".join(S.LEVEL_TEXT[k][1] for k in codes)),
            f"income_statement.csv:net_income_vnd_mn@{span1}|balance_sheet.csv:total_equity_vnd_mn;retained_earnings_vnd_mn@{y}")
    if not parts:
        cn = f(r.cfo_to_net_income_x, 'x') if r.net_income_vnd_mn > 0 else 'N/M'
        add(L(f"Các chỉ tiêu ổn định: biên gộp {f(r.gross_margin_pct, '%')}, CFO/LNST {cn}, D/A {f(r.debt_to_assets_pct, '%')}",
              f"Stable indicators: gross margin {f(r.gross_margin_pct, '%')}, CFO/net income {cn}, D/A {f(r.debt_to_assets_pct, '%')}"),
            f"income_statement.csv:gross_profit_vnd_mn;revenue_vnd_mn;net_income_vnd_mn@{y}|cashflow.csv:net_cash_from_operating_activities_vnd_mn@{y}|balance_sheet.csv:total_assets_vnd_mn@{y}")
    note = "" if r.has_history else L(
        f" [Năm đầu kỳ dữ liệu: không có số {first - 1} nên chỉ đánh giá mức & so sánh ngành, không đánh giá xu hướng]",
        f" [First year of data: no {first - 1} figures, so only levels and the industry comparison are assessed, not trends]")
    reason = f"{scenario} ({severity}): " + "; ".join(parts) + "." + note
    return reason, " || ".join(f"{r.company_id}:{e}" for e in ev)


def confidence(r, sig, scenario, verify_fails) -> float:
    c = 0.9
    if not r.has_history:
        c -= 0.25                       # no trend available
    elif pd.isna(r.gross_margin_pct_d2) or r.fiscal_year == r.first_year + 1:
        c -= 0.10                       # only one year of history
    if verify_fails:
        c -= 0.4
    n_risk = int(sig[S.RISK_SIGNALS].sum())
    if scenario in S.POSITIVE and n_risk > 0:
        c -= 0.1                        # conflicting signals
    if scenario not in S.POSITIVE and n_risk == 1:
        c -= 0.1                        # a single isolated signal
    return round(max(0.05, min(c, 0.98)), 2)


def run(root: Path, th: dict | None = None):
    """th: threshold profile (default signals.TH, read at call time so UI edits to S.TH apply; S.TH_VN for real data)."""
    th = S.TH if th is None else th
    t0 = time.perf_counter()
    raw = M.load(root / "data")
    validation = M.validate(raw)
    m = M.compute(raw)
    if th.get("peer_by_industry") and "industry" in raw["company"].columns:
        pg = dict(zip(raw["company"].company_id, S.peer_groups(raw["company"])))
        m["peer_group"] = m.company_id.map(pg).fillna("other")
    t_calc = time.perf_counter()
    f = S.features(m)
    s = S.detect(f, th)
    comp = S.component_scores(f)
    risk = S.risk_score(comp)
    cl = S.classify(f, s, risk, th)
    raw_idx = {k: {(r.company_id, int(r.fiscal_year)): r for _, r in raw[k].iterrows()} for k in ["is", "bs", "cf"]}

    # data-quality flag: company-years that failed an integrity check (accounting identity, cash continuity)
    vf = validation[(validation.status != "PASS") & (validation.company_id != "ALL")]
    dq = {}
    for v in vf.itertuples():
        dq.setdefault((v.company_id, int(v.fiscal_year)), []).append(v.check)

    rows, audit = [], []
    for i in f.index:
        r, sig = f.loc[i], s.loc[i]
        t_row = time.perf_counter()
        fails = verify_row(raw_idx, r.company_id, int(r.fiscal_year), r)
        sc, sev = cl.scenario[i], cl.severity[i]
        lv = cl.level_flags[i]
        reason, evidence = explain(r, sig, sc, sev, level=lv)
        guard_issues = G.check(reason, r, sc, sev)      # number-guard: block any number without evidence
        reason_en, _ = explain(r, sig, sc, sev, lang="en", level=lv)
        guard_issues_en = G.check(reason_en, r, sc, sev)  # the English (UI) text must pass the number-guard too
        conf = confidence(r, sig, sc, fails)
        if guard_issues:                                  # never publish unverified commentary
            reason = f"{sc} ({sev}): [CẦN NGƯỜI XEM – number-guard chặn nhận xét tự động: {'; '.join(guard_issues)}]"
            conf = min(conf, 0.3)
        if guard_issues_en:
            reason_en = f"{sc} ({sev}): [NEEDS REVIEW – number-guard blocked the automatic commentary: {'; '.join(guard_issues_en)}]"
        dq_fail = dq.get((r.company_id, int(r.fiscal_year)), [])
        if dq_fail:                                       # unbalanced data: still computed, but confidence lowered for human review
            conf = min(conf, 0.5)
        tags = S.tags_for(sc, sig, r)
        rows.append({
            **{k: r[k] for k in S.KEY},
            **{k: _round(k, r[k]) for k in TEMPLATE_METRICS},
            "risk_score": round(cl.risk_score[i], 4),
            "predicted_primary_scenario": sc,
            "predicted_severity": sev,
            "predicted_overall_health": cl.health[i],
            "alert_tags": ";".join(tags),
            "alert_reason": reason,
            "alert_reason_en": reason_en,
            "evidence_fields": evidence,
            "priority_rank": None,
            "confidence": conf,
            "model_name": MODEL_NAME,
            "_t_row": time.perf_counter() - t_row,
        })
        audit.append({**{k: r[k] for k in S.KEY}, "verify_status": "PASS" if not fails else "FAIL",
                      "verify_detail": "; ".join(fails),
                      "guard_numbers_checked": len(G.tokens(reason)),
                      "guard_status": "PASS" if not guard_issues else "BLOCK",
                      "guard_detail": "; ".join(guard_issues),
                      "guard_status_en": "PASS" if not guard_issues_en else "BLOCK", "signals_on": ";".join(k for k, v in sig.items() if v),
                      "severity_rule": cl.severity_reason[i],
                      "data_quality": "PASS" if not dq_fail else "FAIL: " + "; ".join(dq_fail),
                      **{f"score_{k}": round(float(comp.loc[i, k]), 4) for k in comp.columns}})
    out = pd.DataFrame(rows)
    # priority: within each year, order by severity then risk_score (1 = review first)
    out["_sev"] = out.predicted_severity.map(S.SEV_ORDER)
    out = out.sort_values(["fiscal_year", "_sev", "risk_score"], ascending=[True, True, False])
    out["priority_rank"] = out.groupby("fiscal_year").cumcount() + 1
    out = out.sort_values(S.KEY)
    total_ms = (time.perf_counter() - t0) * 1000
    # processing time: shared part (load + calc + features) split evenly, plus each row's own time
    shared_ms = (t_calc - t0) * 1000 / len(out)
    out["processing_time_ms"] = (out._t_row * 1000 + shared_ms).round(2)
    out = out.drop(columns=["_sev", "_t_row"])
    return out, pd.DataFrame(audit), validation, f, s, comp, total_ms


if __name__ == "__main__":
    root, outdir = Path(sys.argv[1]), Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    out, audit, validation, f, s, comp, total_ms = run(root)
    tmpl = pd.read_csv(sys.argv[3], encoding="utf-8-sig") if len(sys.argv) > 3 else None
    if tmpl is not None:   # keep the template's schema and row order
        out = tmpl[S.KEY].merge(out, on=S.KEY, how="left")[tmpl.columns]
    out.to_csv(outdir / "alerts_output.csv", index=False, encoding="utf-8-sig")
    audit.to_csv(outdir / "audit_trail.csv", index=False, encoding="utf-8-sig")
    validation.to_csv(outdir / "validation_report.csv", index=False, encoding="utf-8-sig")
    f.to_csv(outdir / "features_full.csv", index=False, encoding="utf-8-sig")
    print(f"done: {len(out)} rows, total {total_ms:.0f} ms, verify fails={int((audit.verify_status=='FAIL').sum())}, "
          f"guard blocks={int((audit.guard_status=='BLOCK').sum())} ({int(audit.guard_numbers_checked.sum())} numbers checked)")
