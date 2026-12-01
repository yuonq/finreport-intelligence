"""Number-guard: chốt chặn cuối của bước Verify, chạy trên từng alert_reason trước khi xuất.

Một nhận xét chỉ được xuất khi:
  1. Mọi con số trong câu khớp (sau làm tròn hiển thị) với giá trị đã tính của ĐÚNG chỉ tiêu được
     nhắc tới ngay trước nó và ĐÚNG vai trò (mức năm nay / Δ1–2 năm / kỳ trước / trung vị ngành).
  2. Không có giá trị rỗng ("nan", "None", "inf").
  3. CFO/LNST ghi N/M khi LNST ≤ 0 (không in tỷ số vô nghĩa).
  4. Tên kịch bản và mức trong nhận xét trùng với predicted_primary_scenario / predicted_severity.
Số không gắn được nhãn nào bị từ chối (không có "bằng chứng mặc định").
"""
from __future__ import annotations

import re

import pandas as pd

# nhãn trong câu (dài trước, ngắn sau) → các cột hợp lệ cho số đứng sau nhãn đó
_FAM = {
    "GM": ["gross_margin_pct", "gross_margin_pct_d1", "gross_margin_pct_d2", "gross_margin_pct_peer_med"],
    "OM": ["operating_margin_pct", "operating_margin_pct_d1", "operating_margin_pct_d2", "operating_margin_pct_peer_med"],
    "NM": ["net_margin_pct", "net_margin_pct_d1", "net_margin_pct_d2"],
    "CFO_NI": ["cfo_to_net_income_x"],
    "CFO_M": ["cfo_margin_pct"],
    "CFO": ["cfo_vnd_mn"],
    "AR_G": ["accounts_receivable_growth_pct"],
    "REV_G": ["revenue_growth_pct", "revenue_growth_pct_peer_med"],
    "DSO": ["dso_end_days", "dso_end_days_d1", "dso_end_days_d2", "dso_end_days_peer_med"],
    "DIO": ["dio_end_days", "dio_end_days_d1", "dio_end_days_d2", "dio_end_days_peer_med"],
    "INV_G": ["inventory_growth_pct"],
    "DEBT_G": ["total_debt_growth_pct"],
    "DA": ["debt_to_assets_pct", "debt_to_assets_pct_d1", "debt_to_assets_pct_d2", "debt_to_assets_pct_peer_med"],
    "ICR": ["interest_coverage_x", "interest_coverage_x_d1", "interest_coverage_x_d2", "interest_coverage_x_peer_med"],
    "MAT": ["debt_maturing_12m_pct"],
    "CR": ["current_ratio_x", "current_ratio_x_d1", "current_ratio_x_d2", "current_ratio_x_peer_med"],
}
_LABELS = [  # thứ tự quan trọng: nhãn dài đứng trước
    (r"biên LN hoạt động|biên HĐ", "OM"), (r"biên gộp", "GM"), (r"biên ròng", "NM"),
    (r"CFO/LNST", "CFO_NI"), (r"CFO margin", "CFO_M"), (r"CFO", "CFO"),
    (r"phải thu tăng", "AR_G"), (r"tăng trưởng DT|doanh thu", "REV_G"),
    (r"DSO", "DSO"), (r"số ngày tồn kho|DIO", "DIO"), (r"tồn kho tăng", "INV_G"),
    (r"nợ vay", "DEBT_G"), (r"D/A", "DA"), (r"ICR", "ICR"),
    (r"nợ đáo hạn", "MAT"), (r"current ratio", "CR"),
]
_LABEL_RE = re.compile("|".join(f"(?P<g{i}>{p})" for i, (p, _) in enumerate(_LABELS)), re.I)
NUM_RE = re.compile(r"(?<![\w./])[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d.])|(?<![\w./,])[+-]?\d+(?:\.\d+)?(?![\d.,])")
_EXEMPT = [re.compile(r"^(19|20)\d\d$")]                      # năm (kỳ dữ liệu)
_EXEMPT_CTX = [re.compile(r"≤\s*$")]                          # "≤12 tháng" là hằng số định nghĩa
_BAD_TOKENS = re.compile(r"(?<![A-Za-z])(nan|none|inf)(?![a-wyz])", re.I)


def _allowed(r: pd.Series, fam: str, role: str | None = None) -> list[float]:
    """Giá trị hợp lệ cho một số thuộc họ chỉ tiêu `fam` ở vai trò `role`
    (level = mức năm nay, delta1/delta2 = thay đổi so với 1/2 năm trước, peer = trung vị ngành, prior = mức 2 năm trước)."""
    base = _FAM[fam][0]
    cols = {"level": [base], "delta1": [base + "_d1"], "delta2": [base + "_d2"], "peer": [base + "_peer_med"], "prior": []}
    want = [role] if role else list(cols)
    vals = []
    for rl in want:
        for c in cols[rl]:
            if c in _FAM[fam] and c in r.index and pd.notna(r[c]):
                vals.append(float(r[c]))
        if rl == "prior":   # kỳ trước = mức hiện tại − Δ (ví dụ "ICR 0.67x (từ 3.90x)")
            if base + "_d2" in _FAM[fam] and pd.notna(r.get(base)) and pd.notna(r.get(base + "_d2")):
                vals.append(float(r[base]) - float(r[base + "_d2"]))
    return vals


def _role(text: str, start: int, end: int, s: str, win_from: int) -> str:
    """Vai trò của số suy từ ngữ cảnh: 'ngành' → peer; 'từ' → prior (mức 2 năm trước);
    '±x điểm %' → delta2 (so với 2 năm trước); '(±n)' → delta1 (so với năm trước); còn lại → level."""
    win = text[win_from:start]
    after = text[end:end + 8]
    if "ngành" in win:
        return "peer"
    if re.search(r"\btừ\s*$", win):
        return "prior"
    if after.startswith(" điểm %"):
        return "delta2"
    if win.rstrip().endswith("(") and s[0] in "+-" and after.startswith(")"):
        return "delta1"
    return "level"


def tokens(text: str):
    """Các số cần kiểm tra: (start, end, chuỗi, họ chỉ tiêu đứng trước, vai trò)."""
    out = []
    labels = [(m.start(), m.end(), _LABELS[int(m.lastgroup[1:])][1]) for m in _LABEL_RE.finditer(text)]
    prev_end = 0
    for m in NUM_RE.finditer(text):
        s = m.group(0)
        if any(p.match(s) for p in _EXEMPT) or any(p.search(text[max(0, m.start() - 3):m.start()]) for p in _EXEMPT_CTX):
            continue
        prev = [(a, b, f) for a, b, f in labels if a < m.start()]
        fam = prev[-1][2] if prev else None
        win_from = max(prev_end, prev[-1][1]) if prev else prev_end
        out.append((m.start(), m.end(), s, fam, _role(text, m.start(), m.end(), s, win_from)))
        prev_end = m.end()
    return out


def _matches(s: str, vals: list[float]) -> bool:
    x = float(s.replace(",", ""))
    dec = len(s.split(".")[1]) if "." in s else 0
    tol = 0.5 * 10 ** (-dec) + 1e-9
    return any(abs(x - v) <= tol + 1e-9 * abs(v) for v in vals)


def check(reason: str, r: pd.Series, scenario: str, severity: str) -> list[str]:
    """Trả về danh sách vi phạm (rỗng = cho phép xuất)."""
    issues = []
    if not isinstance(reason, str) or not reason.strip():
        return ["nhận xét rỗng"]
    if _BAD_TOKENS.search(reason):
        issues.append("có giá trị rỗng (nan/None/inf)")
    if not reason.startswith(f"{scenario} ({severity}):"):
        issues.append(f"nhãn trong câu khác kết quả ({scenario} {severity})")
    if pd.notna(r.get("net_income_vnd_mn")) and r["net_income_vnd_mn"] <= 0 and re.search(r"CFO/LNST\s+[+-]?\d", reason):
        issues.append("in CFO/LNST dạng số khi LNST ≤ 0 (phải ghi N/M)")
    for _, _, s, fam, role in tokens(reason):
        if fam is None:
            issues.append(f"số {s} không gắn được với chỉ tiêu nào")
        elif not _matches(s, _allowed(r, fam, role)):
            issues.append(f"số {s} không khớp giá trị đã tính ({fam}, {role})")
    return issues


def check_frame(sub: pd.DataFrame, feats: pd.DataFrame) -> pd.DataFrame:
    """Chạy guard cho cả file kết quả (dùng để kiểm tra lại file đã xuất)."""
    f = feats.set_index(["company_id", "fiscal_year"])
    rows = []
    for _, x in sub.iterrows():
        r = f.loc[(x.company_id, int(x.fiscal_year))]
        iss = check(x.alert_reason, r, x.predicted_primary_scenario, x.predicted_severity)
        rows.append({"company_id": x.company_id, "fiscal_year": x.fiscal_year,
                     "numbers_checked": len(tokens(x.alert_reason)),
                     "guard_status": "PASS" if not iss else "BLOCK", "guard_detail": "; ".join(iss)})
    return pd.DataFrame(rows)
