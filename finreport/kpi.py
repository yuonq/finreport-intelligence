"""Bộ KPI đánh giá: Calculation Accuracy, Alert Precision/Recall/F1, High/Critical Recall,
Evidence Traceability. Dùng chung cho evaluate.py (dòng lệnh) và giao diện Streamlit.
Mọi hàm chỉ chấm khi bộ dữ liệu có tệp đáp án tương ứng trong reference; không có thì trả về None.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import metrics as M
import signals as S

SEV = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

# Ba phương án đơn giản dùng làm baseline
BASELINE_NAMES = {
    "BDT_revenue_profit_only": "B-DT: chỉ nhìn doanh thu và lợi nhuận",
    "B0_static_textbook_thresholds": "B0: ngưỡng giáo khoa một chỉ tiêu",
    "B1_peer_outlier_single_year": "B1: chỉ lệch ngành trong một năm (|z| > 2)",
}


def tol_by_unit(col: str) -> float:
    return 0.05 if col.endswith("_pct") else 0.01 if col.endswith("_x") else 0.2 if col.endswith("_days") else 0.5


def calc_accuracy(m: pd.DataFrame, sample: pd.DataFrame | None, template_metrics=None):
    """So từng ô chỉ tiêu với bảng metrics mẫu. Bảng mẫu không kèm sai số cho phép, nên dùng sai số theo đơn vị
    do dự án đặt (tol_by_unit): % ±0,05; lần ±0,01; ngày ±0,2; triệu VND ±0,5. Cột match (khớp sau làm tròn) là cách đếm chặt hơn."""
    if sample is None or sample.empty:
        return None, None
    cmp_ = M.compare_to_sample(m, sample)
    cmp_["match_tol"] = [abs(a - b) <= tol_by_unit(c) for a, b, c in zip(cmp_.computed, cmp_.reference, cmp_.metric)]
    summary = {"cells": int(len(cmp_)), "match_tol": int(cmp_.match_tol.sum()), "match_strict": int(cmp_.match.sum())}
    if template_metrics:   # chỉ 18 chỉ tiêu của template kết quả (18 dòng mẫu × 18 chỉ tiêu = 324 ô)
        t = cmp_[cmp_.metric.isin(template_metrics)]
        summary.update({"cells_template": int(len(t)), "match_template": int(t.match_tol.sum())})
    return cmp_, summary


def _binary(pred_alert, df):
    gold = df.severity.map(SEV) >= 1
    tp = int((pred_alert & gold).sum()); fp = int((pred_alert & ~gold).sum()); fn = int((~pred_alert & gold).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    hc = df.severity.map(SEV) >= 2
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
            "high_critical_recall": round(float((pred_alert & hc).sum() / hc.sum()), 4) if hc.sum() else None,
            "tp": tp, "fp": fp, "fn": fn, "hc_total": int(hc.sum()), "hc_hit": int((pred_alert & hc).sum())}


def _tag_prf(pred, gold):
    tp = fp = fn = 0
    for p, g in zip(pred, gold):
        p = set(filter(None, str(p).split(";"))) if isinstance(p, str) else set()
        g = set(filter(None, str(g).split(";")))
        tp += len(p & g); fp += len(p - g); fn += len(g - p)
    P_ = tp / (tp + fp) if tp + fp else 0; R_ = tp / (tp + fn) if tp + fn else 0
    return round(P_, 4), round(R_, 4), round(2 * P_ * R_ / (P_ + R_), 4) if P_ + R_ else 0


def alert_eval(out: pd.DataFrame, f: pd.DataFrame, lab: pd.DataFrame | None):
    """Chấm hệ thống và 3 baseline trên nhãn tình huống mẫu (in-sample nếu ngưỡng đã chỉnh trên chính bộ này)."""
    if lab is None or lab.empty:
        return None
    lab = lab.fillna("").rename(columns={"alert_tags": "gold_tags"})
    ev = lab.merge(out, on=S.KEY)
    if ev.empty:
        return None
    ours_alert = ev.predicted_severity.map(SEV) >= 1
    # Hệ thống: ca HIGH/CRITICAL chỉ tính là bắt được khi xếp đúng mức >= HIGH
    hc = ev.severity.map(SEV) >= 2
    ours = _binary(ours_alert, ev)
    ours["hc_hit"] = int((hc & (ev.predicted_severity.map(SEV) >= 2)).sum())
    ours["high_critical_recall"] = round(ours["hc_hit"] / hc.sum(), 4) if hc.sum() else None
    res = {
        "labels_n": int(len(ev)),
        "ours": {
            "scenario_accuracy": round(float((ev.predicted_primary_scenario == ev.primary_scenario).mean()), 3),
            "severity_accuracy": round(float((ev.predicted_severity == ev.severity).mean()), 3),
            "health_accuracy": round(float((ev.predicted_overall_health == ev.overall_health).mean()), 3),
            "tag_micro_PRF": _tag_prf(ev.alert_tags, ev.gold_tags),
            "alert_detection": ours,
        },
    }
    # ---- Baselines (không có mức nghiêm trọng: có cảnh báo bất kỳ là tính bắt được)
    f = f.copy()
    ni_prev = f.groupby("company_id").net_income_vnd_mn.shift(1)
    f["_ni_growth"] = (f.net_income_vnd_mn - ni_prev) / ni_prev.abs() * 100
    fe = f.merge(lab, on=S.KEY)
    bdt = (fe.revenue_growth_pct < 0) | (fe._ni_growth < 0) | (fe.net_income_vnd_mn < 0)
    b0 = (fe.current_ratio_x < 1.5) | (fe.debt_to_equity_x > 1.0) | (fe.interest_coverage_x < 3) | \
         (fe.cfo_vnd_mn < 0) | (fe.net_income_vnd_mn < 0)
    risk_dir = {"gross_margin_pct": -1, "operating_margin_pct": -1, "dso_end_days": 1, "dio_end_days": 1,
                "debt_to_assets_pct": 1, "current_ratio_x": -1, "revenue_growth_pct": -1, "interest_coverage_x": -1}
    b1 = np.zeros(len(fe), dtype=bool)
    for col, sgn in risk_dir.items():
        b1 |= (sgn * fe[f"{col}_robust_z"] > 2).fillna(False).to_numpy()
    res["baselines"] = {
        "BDT_revenue_profit_only": _binary(bdt.fillna(False), fe),
        "B0_static_textbook_thresholds": _binary(b0.fillna(False), fe),
        "B1_peer_outlier_single_year": _binary(pd.Series(b1, index=fe.index), fe),
    }
    res["compare"] = ev
    return res


def evidence_cells(out: pd.DataFrame, dedupe: bool = False):
    """Tách evidence_fields thành từng ô (công ty, tệp, trường, năm). Năm dạng 2023-2024 -> 2 ô.
    dedupe=False giữ đúng cách đếm của trace_test.py (mỗi lần nhắc là một ô); dedupe=True dùng để hiển thị."""
    cells = []
    for _, r in out.iterrows():
        e = r.evidence_fields
        if not isinstance(e, str) or not e:
            continue
        for chunk in e.split(" || "):
            cid, body = chunk.split(":", 1)
            for part in body.split("|"):
                fl, rest = part.split(":", 1)
                fields, period = rest.split("@")
                ys = [int(y) for y in period.split("-")]
                years = list(range(ys[0], ys[-1] + 1))
                for fd in fields.split(";"):
                    for y in years:
                        cells.append((cid, fl, fd, y, r.company_id, int(r.fiscal_year)))
    df = pd.DataFrame(cells, columns=["company_id", "file", "field", "year", "alert_company", "alert_year"])
    return df.drop_duplicates() if dedupe else df


def traceability(out: pd.DataFrame, raw: dict):
    """Mỗi ô bằng chứng phải tồn tại trong bộ dữ liệu và có giá trị."""
    cells = evidence_cells(out)
    files = {M.FILES[k]: v.set_index(S.KEY) for k, v in raw.items() if k != "company"}
    ok = []
    for c in cells.itertuples():
        df = files.get(c.file)
        good = df is not None and c.field in df.columns and (c.company_id, c.year) in df.index \
            and pd.notna(df.loc[(c.company_id, c.year), c.field]) \
            and c.company_id == c.alert_company and c.year <= c.alert_year
        ok.append(bool(good))
    cells["resolvable"] = ok
    return cells, {"cells": int(len(cells)), "resolvable": int(sum(ok))}
