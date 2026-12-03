"""Verification screen: rerun the exact pipeline with edited thresholds and/or edited input figures, then diff."""
from __future__ import annotations

import shutil
import tempfile
import threading
from pathlib import Path

import numpy as np
import pandas as pd

from dataset import locate, rd
from presentation import KEY, REQUIRED
import kpi as KP  # noqa: E402
import pipeline as P  # noqa: E402
import signals as S  # noqa: E402

# ---------------- kiểm chứng: đổi ngưỡng / sửa số liệu đầu vào rồi chạy lại đúng pipeline ----------------
_LOCK = threading.Lock()

# Ngưỡng cho phép đổi trên giao diện: (khóa trong signals.TH, nhãn, min, max, bước)
TH_EDIT = [
    ("cfo_ni", "S3 · CFO/LNST dưới mức này là dòng tiền yếu (lần)", 0.3, 1.5, 0.05),
    ("ar_gap", "S1 · Phải thu tăng nhanh hơn doanh thu ít nhất (điểm %)", 5.0, 40.0, 1.0),
    ("ar_peer", "S1 · DSO cuối kỳ so với trung vị ngành từ (lần)", 1.0, 2.0, 0.05),
    ("inv_gap", "S2 · Tồn kho tăng nhanh hơn doanh thu ít nhất (điểm %)", 5.0, 40.0, 1.0),
    ("dio_peer", "S2 · DIO cuối kỳ so với trung vị ngành từ (lần)", 1.0, 2.0, 0.05),
    ("high_da", "S4 · Nợ vay / Tổng tài sản từ mức này là đòn bẩy cao (%)", 20.0, 60.0, 1.0),
    ("icr", "S4 · ICR dưới mức này là gánh nặng lãi vay (lần)", 1.0, 8.0, 0.25),
    ("debt_g", "S4 · Nợ vay tăng từ mức này là nợ tăng nhanh (%/năm)", 10.0, 60.0, 1.0),
    ("gm_d1", "S5 · Biên gộp giảm trong 1 năm từ (điểm %, số âm)", -6.0, -0.5, 0.25),
    ("risk_high", "Mức HIGH · risk_score từ", 0.2, 0.6, 0.01),
]

# 24 ngưỡng còn lại của bảng TH (signals.py), chia nhóm; hiện trong khối mở rộng «Tất cả 34 ngưỡng»
TH_MORE = [
    ("Tín hiệu rủi ro", [
        ("gm_d2", "S5 · Biên gộp giảm trong 2 năm từ (điểm %, số âm)", -8.0, -1.0, 0.25),
        ("om_d2", "S5 · Biên LN hoạt động giảm trong 2 năm từ (điểm %, số âm)", -10.0, -1.0, 0.25),
        ("low_om", "S5 · Biên LN hoạt động dưới mức này là biên thấp (%)", 0.0, 10.0, 0.25),
        ("dso_rise", "S1 · DSO cuối kỳ tăng trong 2 năm từ (ngày)", 5.0, 60.0, 1.0),
        ("dio_rise", "S2 · DIO cuối kỳ tăng trong 2 năm từ (ngày)", 5.0, 60.0, 1.0),
        ("da_d1", "S4 · Nợ vay / Tổng tài sản tăng trong năm từ (điểm %)", 0.0, 10.0, 0.25),
        ("icr_drop", "S4 · ICR còn không quá tỷ lệ này so với 2 năm trước (lần)", 0.2, 0.95, 0.05),
        ("cfo_ni_severe", "S3 · CFO/LNST dưới mức này là bậc nặng (lần)", 0.0, 1.2, 0.05),
        ("cfo_margin_liq", "S3 · CFO / doanh thu dưới mức này là tiền yếu (%)", -5.0, 10.0, 0.5),
        ("debt_mat", "S4 · Nợ vay đáo hạn trong 12 tháng từ (%)", 20.0, 80.0, 1.0),
    ]),
    ("Kịch bản và mức cảnh báo", [
        ("icr_crit", "Mức CRITICAL · ICR dưới (lần, kèm đòn bẩy cao)", 0.5, 6.0, 0.25),
        ("da_distress", "Kịch bản khó khăn tài chính · Nợ vay / Tổng tài sản từ (%)", 10.0, 60.0, 1.0),
        ("icr_liq", "Kịch bản căng thẳng thanh khoản · ICR dưới (lần)", 2.0, 12.0, 0.25),
        ("gm_d2_scn", "Kịch bản biên lợi nhuận suy giảm · biên gộp giảm 2 năm từ (điểm %)", -10.0, -1.0, 0.25),
        ("rev_hot", "Kịch bản rủi ro phải thu · tăng trưởng doanh thu dưới trung vị ngành × (lần)", 1.0, 2.0, 0.05),
        ("impr_gm_scn", "Kịch bản cải thiện vận hành · biên gộp tăng 2 năm từ (điểm %)", 0.0, 8.0, 0.25),
    ]),
    ("Tín hiệu tích cực", [
        ("impr_gm", "Biên gộp tăng mỗi năm từ (điểm %, 2 năm liền)", 0.0, 5.0, 0.25),
        ("delev_g", "Giảm nợ · nợ vay giảm từ (%, số âm)", -20.0, 0.0, 0.5),
        ("cfo_ni_good", "Dòng tiền tốt · CFO/LNST từ (lần)", 0.5, 2.0, 0.05),
        ("top_pct", "Dẫn đầu ngành · phân vị biên LN hoạt động từ", 0.5, 0.95, 0.05),
        ("cr_peer_pct", "Thanh khoản tốt · phân vị current ratio từ", 0.5, 0.95, 0.05),
        ("cr_min", "Thanh khoản tốt · current ratio tối thiểu (lần)", 1.0, 5.0, 0.1),
        ("low_da_pct", "Đòn bẩy thấp · phân vị Nợ vay / Tổng tài sản đến", 0.05, 0.5, 0.05),
        ("low_da_abs", "Đòn bẩy thấp · Nợ vay / Tổng tài sản dưới (%)", 5.0, 30.0, 1.0),
    ]),
]
TH_ALL = TH_EDIT + [t for _, grp in TH_MORE for t in grp]

# Trường gốc cho phép sửa trong tình huống kiểm chứng: (tệp, trường)
EDIT_FIELDS = [
    ("income_statement.csv", "revenue_vnd_mn"), ("income_statement.csv", "cost_of_goods_sold_vnd_mn"),
    ("income_statement.csv", "gross_profit_vnd_mn"), ("income_statement.csv", "operating_profit_vnd_mn"),
    ("income_statement.csv", "interest_expense_vnd_mn"), ("income_statement.csv", "net_income_vnd_mn"),
    ("balance_sheet.csv", "cash_and_cash_equivalents_vnd_mn"), ("balance_sheet.csv", "accounts_receivable_vnd_mn"),
    ("balance_sheet.csv", "inventory_vnd_mn"), ("balance_sheet.csv", "accounts_payable_vnd_mn"),
    ("balance_sheet.csv", "total_current_assets_vnd_mn"), ("balance_sheet.csv", "total_current_liabilities_vnd_mn"),
    ("balance_sheet.csv", "total_assets_vnd_mn"), ("balance_sheet.csv", "short_term_debt_vnd_mn"),
    ("balance_sheet.csv", "long_term_debt_vnd_mn"), ("balance_sheet.csv", "total_equity_vnd_mn"),
    ("cashflow.csv", "net_cash_from_operating_activities_vnd_mn"), ("cashflow.csv", "capital_expenditure_vnd_mn"),
    ("financial_notes.csv", "debt_maturing_within_12m_pct"),
]


def raw_value(root: Path, file: str, cid: str, y: int, field: str):
    df = pd.read_csv(root / "data" / file, encoding="utf-8-sig")
    v = df[(df.company_id == cid) & (df.fiscal_year == y)][field]
    return float(v.iloc[0]) if len(v) else np.nan


def run_variant(root: Path, th_over: dict | None = None, edits: dict | None = None, keep_identities: bool = True) -> dict:
    """Chạy lại nguyên pipeline với ngưỡng thay đổi và/hoặc số liệu đầu vào đã sửa.
    edits: {(tệp, company_id, năm, trường): giá trị mới}. Bộ dữ liệu gốc không bị sửa: bản sao nằm trong thư mục tạm.
    keep_identities: khi sửa doanh thu/giá vốn mà không sửa lợi nhuận gộp thì tính lại lợi nhuận gộp; LNST trên
    cashflow.csv đi theo LNST trên income_statement.csv."""
    src, applied = root, []
    if edits:
        src = Path(tempfile.mkdtemp(prefix="finreport_edit_"))
    try:
        return _run_variant(root, src, applied, th_over, edits, keep_identities)
    finally:                         # dọn bản sao tạm cả khi engine lỗi giữa chừng
        if edits:
            shutil.rmtree(src, ignore_errors=True)


def _run_variant(root: Path, src: Path, applied: list, th_over, edits, keep_identities) -> dict:
    if edits:
        shutil.copytree(root / "data", src / "data")
        frames = {f: pd.read_csv(src / "data" / f, encoding="utf-8-sig") for f in REQUIRED}
        # cột số nguyên (trừ năm) đổi sang số thực: để nhận số lẻ, ô trống (NaN) và giá trị tự cân đối
        for df in frames.values():
            for col in df.columns:
                if col != "fiscal_year" and df[col].dtype.kind in "iu":
                    df[col] = df[col].astype(float)
        for (fl, cid, y, field), v in edits.items():
            df = frames[fl]
            msk = (df.company_id == cid) & (df.fiscal_year == y)
            old = df.loc[msk, field].iloc[0]
            df.loc[msk, field] = v
            applied.append({"Tệp": fl, "Trường": field, "Công ty": cid, "Năm": y, "Gốc": old, "Mới": v})
        if keep_identities:
            touched = {(c, y) for (_, c, y, _) in edits}
            for cid, y in touched:
                isd = frames["income_statement.csv"]
                msk = (isd.company_id == cid) & (isd.fiscal_year == y)
                keys = {k[3] for k in edits if k[1] == cid and k[2] == y}
                if keys & {"revenue_vnd_mn", "cost_of_goods_sold_vnd_mn"} and "gross_profit_vnd_mn" not in keys:
                    gp = isd.loc[msk, "revenue_vnd_mn"].iloc[0] - isd.loc[msk, "cost_of_goods_sold_vnd_mn"].iloc[0]
                    applied.append({"Tệp": "income_statement.csv", "Trường": "gross_profit_vnd_mn", "Công ty": cid, "Năm": y,
                                    "Gốc": isd.loc[msk, "gross_profit_vnd_mn"].iloc[0], "Mới": gp, "Ghi chú": "tự cân đối"})
                    isd.loc[msk, "gross_profit_vnd_mn"] = gp
                if "net_income_vnd_mn" in keys:
                    cfd = frames["cashflow.csv"]
                    m2 = (cfd.company_id == cid) & (cfd.fiscal_year == y)
                    cfd.loc[m2, "net_income_vnd_mn"] = isd.loc[msk, "net_income_vnd_mn"].iloc[0]
        for f, df in frames.items():
            df.to_csv(src / "data" / f, index=False, encoding="utf-8-sig")
    with _LOCK:                      # TH là dict dùng chung của engine: đổi tạm, chạy, trả lại nguyên trạng
        old_th = dict(S.TH)
        try:
            if th_over:
                S.TH.update(th_over)
            out, audit, validation, f, s, comp, ms = P.run(src)
        finally:
            S.TH.clear(); S.TH.update(old_th)
    alerts = KP.alert_eval(out, f, rd(locate(root, "scenario_labels*.csv")))
    return {"out": out, "audit": audit, "validation": validation, "features": f, "alerts": alerts, "ms": ms,
            "applied": pd.DataFrame(applied)}


def diff_outputs(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    cols = ["predicted_severity", "predicted_primary_scenario", "predicted_overall_health", "risk_score", "priority_rank"]
    m = a[KEY + cols].merge(b[KEY + cols], on=KEY, suffixes=("_goc", "_moi"))
    ch = (m.predicted_severity_goc != m.predicted_severity_moi) | \
         (m.predicted_primary_scenario_goc != m.predicted_primary_scenario_moi) | \
         (m.predicted_overall_health_goc != m.predicted_overall_health_moi)
    return m[ch].sort_values(KEY)
