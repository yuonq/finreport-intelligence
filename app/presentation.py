"""Display layer shared by every screen: design tokens (colours), labels for engine codes, metric metadata
and number formatting (Vietnamese 12.345,6 or English 12,345.6 depending on the UI language)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
try:   # installed with `pip install -e .`; a checkout that only installed requirements.txt (Streamlit Cloud) falls back here
    import finreport  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(ROOT))
from finreport import ask as A  # noqa: E402
from finreport import metrics as M  # noqa: E402
from i18n import LDict, T, is_en  # noqa: E402

KEY = ["company_id", "fiscal_year"]
REQUIRED = list(M.FILES.values())
SEV_N = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
# ---------------- Design tokens: NGUỒN DUY NHẤT cho màu của giao diện (CSS :root, bảng, bản đồ, biểu đồ Plotly)
# Tầng nguyên thủy (giá trị thô) → tầng ngữ nghĩa (tên theo công dụng). Mọi cặp chữ/nền đã kiểm tra tương phản
# WCAG ≥ 4,5:1 (11/11/2026). Đổi màu ở đây là đổi trên toàn app.
PALETTE = {
    "navy": "#0A2540", "cobalt": "#1456F0", "cobalt-soft": "#DCE8FF", "teal": "#0D9488", "teal-text": "#0F766E",
    "gold": "#E0A526", "amber": "#F59E0B", "cyan": "#06B6D4",
    "ink": "#0A2540", "text-2": "#344054", "muted": "#475569", "subtle": "#667085", "disabled": "#98A2B3",
    "slate-line": "#E2E8F0", "slate-bg": "#F1F5F9", "white": "#FFFFFF",
    "danger": "#B42318", "danger-soft": "#FEE4E2", "danger-line": "#F04438",
    "success": "#027A48", "success-bright": "#12B76A", "success-soft": "#D1FADF",
    "warning-ink": "#3D2C00", "warning": "#FDB022", "warning-soft": "#FEDF89",
}
# Một bộ màu mức cảnh báo dùng chung cho bảng, chip, bản đồ cảnh báo và biểu đồ 3D:
#   bg = nền đặc (bảng, chip), light = đầu sáng của dải màu (bản đồ), fg = chữ (đạt ≥ 4,5:1 trên cả bg và light),
#   mark = điểm/đường trên biểu đồ (cùng sắc độ với bg).
SEV = {
    "CRITICAL": {"bg": "#B42318", "light": "#D92D20", "fg": "#FFFFFF", "mark": "#D92D20"},
    "HIGH": {"bg": "#F79009", "light": "#FDBA74", "fg": "#431407", "mark": "#F79009"},
    "MEDIUM": {"bg": "#FDB022", "light": "#FEDF89", "fg": "#3D2C00", "mark": "#FDB022"},
    "LOW": {"bg": "#99E1D9", "light": "#E6FFFA", "fg": "#134E48", "mark": "#2DD4BF"},
}
SEV_COLOR = {k: (v["bg"], v["fg"]) for k, v in SEV.items()}      # giữ tên cũ cho code đang dùng
HEALTH_COLOR = {"HIGH_RISK": "#B42318", "WATCH": "#B54708", "RECOVERING": "#2E6FB7", "HEALTHY": "#0F7A72"}
HEALTH_VI = LDict({"HIGH_RISK": "Rủi ro cao", "WATCH": "Cần theo dõi", "RECOVERING": "Đang phục hồi", "HEALTHY": "Lành mạnh"})
# Nhãn tiếng Việt cho mã kịch bản và tag của engine (chỉ để hiển thị; tệp xuất vẫn giữ mã gốc)
SCEN_VI = LDict({"DEBT_EXPANSION": "Mở rộng nợ vay", "DISTRESS_BASELINE": "Khó khăn tài chính",
           "FINANCIAL_RECOVERY": "Phục hồi tài chính", "INVENTORY_BUILDUP": "Tồn kho tích tụ",
           "LIQUIDITY_STRESS": "Căng thẳng thanh khoản", "MARGIN_DETERIORATION": "Biên lợi nhuận suy giảm",
           "MULTI_FACTOR_STRESS": "Rủi ro đa yếu tố", "NORMAL_STABLE": "Ổn định",
           "OPERATIONAL_IMPROVEMENT": "Cải thiện vận hành", "PROFIT_CASH_DIVERGENCE": "Lợi nhuận lệch dòng tiền",
           "RECEIVABLES_RISK": "Rủi ro phải thu", "REVENUE_GROWTH_WEAK_CASH": "Doanh thu tăng, dòng tiền yếu",
           "STRONG_PERFORMANCE": "Hoạt động tốt"})
TAG_VI = LDict({"CFO_PRESSURE": "Áp lực dòng tiền HĐKD", "CFO_WEAKNESS": "Dòng tiền HĐKD yếu", "DELEVERAGING": "Đang giảm nợ",
          "GROSS_MARGIN_DECLINE": "Biên gộp giảm", "HIGH_LEVERAGE": "Đòn bẩy cao", "INTEREST_BURDEN": "Gánh nặng lãi vay",
          "INVENTORY_RISK": "Rủi ro tồn kho", "LEVERAGE_RISK": "Rủi ro đòn bẩy", "LIQUIDITY_PRESSURE": "Áp lực thanh khoản",
          "LIQUIDITY_STRESS": "Căng thẳng thanh khoản", "LOW_LEVERAGE": "Đòn bẩy thấp", "LOW_MARGIN": "Biên lợi nhuận thấp",
          "MARGIN_DETERIORATION": "Biên lợi nhuận suy giảm", "MARGIN_IMPROVEMENT": "Biên lợi nhuận cải thiện",
          "MARGIN_RECOVERY": "Biên lợi nhuận phục hồi", "PROFITABILITY_PRESSURE": "Áp lực lợi nhuận",
          "PROFIT_CASH_DIVERGENCE": "Lợi nhuận lệch dòng tiền", "RECEIVABLES_RISK": "Rủi ro phải thu",
          "STRONG_GROWTH": "Tăng trưởng mạnh", "STRONG_LIQUIDITY": "Thanh khoản tốt",
          "WORKING_CAPITAL_IMPROVEMENT": "Vốn lưu động cải thiện", "WORKING_CAPITAL_PRESSURE": "Áp lực vốn lưu động"})


def scen_vi(code) -> str:
    return SCEN_VI.get(str(code), str(code))


def tag_vi(code) -> str:
    return TAG_VI.get(str(code), str(code))

# 18 chỉ tiêu của template: (cột, nhãn, đơn vị, số lẻ)
METRICS = [
    ("revenue_growth_pct", "Tăng trưởng doanh thu", "%", 2), ("gross_margin_pct", "Biên lợi nhuận gộp", "%", 2),
    ("operating_margin_pct", "Biên lợi nhuận hoạt động", "%", 2), ("net_margin_pct", "Biên lợi nhuận ròng", "%", 2),
    ("current_ratio_x", "Current ratio", "×", 2), ("quick_ratio_x", "Quick ratio", "×", 2),
    ("debt_to_assets_pct", "Nợ vay / Tổng tài sản", "%", 2), ("debt_to_equity_x", "Nợ vay / Vốn chủ", "×", 2),
    ("roa_pct", "ROA", "%", 2), ("roe_pct", "ROE", "%", 2), ("cfo_margin_pct", "CFO / Doanh thu", "%", 2),
    ("cfo_to_net_income_x", "CFO / LNST", "×", 2), ("free_cash_flow_vnd_mn", "Free cash flow (triệu VND)", "tr", 0),
    ("dso_days", "DSO bình quân", "ngày", 1), ("inventory_days", "Số ngày tồn kho bình quân", "ngày", 1),
    ("dpo_days", "DPO bình quân", "ngày", 1), ("interest_coverage_x", "Khả năng trả lãi (ICR)", "×", 2),
    ("working_capital_vnd_mn", "Vốn lưu động (triệu VND)", "tr", 0),
]
MLAB = {m[0]: m for m in METRICS}


def mlabel(col: str) -> str:
    """Tên chỉ tiêu theo ngôn ngữ giao diện."""
    return T(MLAB[col][1])

SIGNALS = {
    "AR_RISK": ("risk", "S1 · Phải thu", "Phải thu tăng nhanh hơn doanh thu ≥ 15 điểm % và DSO cuối kỳ ≥ 1,3× trung vị ngành (hoặc +20 ngày trong 2 năm)"),
    "INV_RISK": ("risk", "S2 · Tồn kho", "Tồn kho tăng nhanh hơn doanh thu ≥ 15 điểm % và DIO cuối kỳ ≥ 1,25× trung vị ngành (hoặc +20 ngày trong 2 năm)"),
    "CFO_WEAK": ("risk", "S3 · Dòng tiền yếu", "LNST > 0 và CFO/LNST < 0,8; hoặc CFO < 0"),
    "CFO_NEGATIVE": ("risk", "S3 · CFO âm", "CFO < 0"),
    "DEBT_EXPANSION": ("risk", "S4 · Nợ tăng nhanh", "Nợ vay tăng ≥ 25%/năm và D/A tăng ≥ 2,5 điểm"),
    "HIGH_LEVERAGE": ("risk", "S4 · Đòn bẩy cao", "Nợ vay / Tổng tài sản ≥ 35%"),
    "INTEREST_BURDEN": ("risk", "S4 · Gánh nặng lãi vay", "ICR < 4 và không cải thiện, hoặc ICR giảm ≥ 40% trong 2 năm"),
    "GM_DECLINE": ("risk", "S5 · Biên gộp giảm", "Giảm ≥ 1,5 điểm trong 1 năm hoặc ≥ 3 điểm trong 2 năm"),
    "OM_PRESSURE": ("risk", "S5 · Biên hoạt động thu hẹp", "Biên hoạt động giảm ≥ 4 điểm trong 2 năm"),
    "LOW_MARGIN": ("risk", "S5 · Biên rất thấp", "Biên hoạt động < 3% hoặc lỗ ròng"),
    "LIQUIDITY_PRESSURE": ("risk", "S6 · Áp lực thanh khoản", "Tiền yếu + nợ đáo hạn ≤ 12 tháng ≥ 40% + ICR < 4"),
    "MARGIN_IMPROVEMENT": ("pos", "S7 · Biên cải thiện", "Biên gộp tăng ≥ 1 điểm (1 năm và 2 năm)"),
    "DELEVERAGING": ("pos", "S7 · Giảm nợ", "Nợ vay giảm ≥ 2% và D/A giảm"),
    "WC_IMPROVEMENT": ("pos", "S7 · Vốn lưu động tốt lên", "DSO và DIO cuối kỳ cùng giảm; phải thu, tồn kho tăng chậm hơn doanh thu"),
    "STRONG_GROWTH": ("pos", "S7 · Tăng trưởng mạnh", "Doanh thu ≥ trung vị, biên hoạt động top 25%, CFO/LNST ≥ 1"),
    "STRONG_LIQUIDITY": ("pos", "S7 · Thanh khoản mạnh", "Current ratio top 25% và ≥ 3; CFO/LNST ≥ 1"),
    "LOW_LEVERAGE": ("pos", "S7 · Đòn bẩy thấp", "D/A thuộc 25% thấp nhất và < 15%"),
}
SCORES = [("score_cash_quality", "Chất lượng dòng tiền"), ("score_profitability", "Sinh lời"), ("score_leverage", "Đòn bẩy"),
          ("score_receivables", "Phải thu"), ("score_inventory", "Tồn kho"), ("score_liquidity", "Thanh khoản")]
FIELD_VI = LDict({
    "revenue_vnd_mn": "Doanh thu", "cost_of_goods_sold_vnd_mn": "Giá vốn", "gross_profit_vnd_mn": "Lợi nhuận gộp",
    "operating_profit_vnd_mn": "Lợi nhuận hoạt động", "interest_expense_vnd_mn": "Chi phí lãi vay",
    "net_income_vnd_mn": "Lợi nhuận sau thuế", "accounts_receivable_vnd_mn": "Phải thu khách hàng",
    "inventory_vnd_mn": "Hàng tồn kho", "accounts_payable_vnd_mn": "Phải trả người bán",
    "total_current_assets_vnd_mn": "Tài sản ngắn hạn", "total_current_liabilities_vnd_mn": "Nợ ngắn hạn",
    "total_assets_vnd_mn": "Tổng tài sản", "total_equity_vnd_mn": "Vốn chủ sở hữu", "short_term_debt_vnd_mn": "Vay ngắn hạn",
    "long_term_debt_vnd_mn": "Vay dài hạn", "cash_and_cash_equivalents_vnd_mn": "Tiền và tương đương tiền",
    "net_cash_from_operating_activities_vnd_mn": "Lưu chuyển tiền thuần từ HĐKD (CFO)",
    "capital_expenditure_vnd_mn": "Chi đầu tư TSCĐ (CAPEX)", "debt_maturing_within_12m_pct": "% nợ đáo hạn ≤ 12 tháng",
    "average_customer_credit_terms_days": "Kỳ hạn tín dụng khách hàng (ngày)",
    "inventory_policy_days_target": "Chính sách tồn kho (ngày)",
})


# ---------------- định dạng số kiểu Việt Nam ----------------
def vn(v, d: int = 0, plus: bool = False) -> str:
    if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
        return "N/A"
    s = f"{abs(float(v)):,.{d}f}"
    if not is_en():   # kiểu Việt Nam: 12.345,6; tiếng Anh giữ 12,345.6
        s = s.replace(",", "§").replace(".", ",").replace("§", ".")
    sign = "−" if v < 0 and float(s.replace(".", "").replace(",", "")) != 0 else ("+" if plus and v > 0 else "")
    return sign + s


def fmt_metric(col: str, v, net_income=None) -> str:
    if col == "cfo_to_net_income_x" and net_income is not None and net_income <= 0:
        return "N/M"
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "N/A"
    _, _, unit, d = MLAB[col]
    return {"%": vn(v, d) + "%", "×": vn(v, d) + "×", "ngày": vn(v, d)}.get(unit, vn(v, 0))


def fmt_reason(text: str) -> list[str]:
    """alert_reason của engine -> các ý hiển thị (dùng chung với hỏi đáp tự do)."""
    return A.reason_parts(text)

