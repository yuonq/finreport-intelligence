"""Lớp nối giữa engine finreport và giao diện Streamlit.

Giao diện không giữ số liệu nhúng sẵn: mọi con số được tính lại từ bộ dữ liệu đang chọn bằng chính engine
(pipeline.run, QAEngine, kpi). Đổi bộ dữ liệu (ví dụ một bộ dữ liệu mới) thì toàn bộ màn hình tính lại.
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import shutil
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "finreport"))
import ask as A  # noqa: E402
import chatbot as CB  # noqa: E402,F401  (re-export: C.CB.ChatBot)
import kpi as KP  # noqa: E402
import metrics as M  # noqa: E402
import pipeline as P  # noqa: E402
import qa as QA  # noqa: E402
import signals as S  # noqa: E402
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


# ---------------- tìm và nạp bộ dữ liệu ----------------
def default_datapack() -> Path | None:
    # ROOT có thể nằm sát gốc ổ đĩa (ví dụ E:\): chỉ lùi lên các cấp thư mục thật sự tồn tại
    cands = [os.environ.get("FINREPORT_DATAPACK", ""), ROOT / "datapack"] + [p / "datapack" for p in list(ROOT.parents)[:2]] \
        + [Path.cwd() / "datapack"]
    for c in cands:
        if c and (Path(c) / "data" / "income_statement.csv").exists():
            return Path(c).resolve()
    return None


def missing_files(root: Path) -> list[str]:
    return [f for f in REQUIRED if not (root / "data" / f).exists()]


def schema_problems(root: Path) -> list[tuple[str, list[str]]]:
    """So tên cột từng tệp với bộ dữ liệu mẫu đi kèm app (cùng schema). Trả về [(tệp, [cột thiếu])].
    Dùng để báo rõ «tệp X thiếu cột Y» trước khi chạy engine, thay vì lỗi KeyError khó hiểu."""
    ref = default_datapack()
    if ref is None or Path(ref).resolve() == Path(root).resolve():
        return []
    out = []
    for f in REQUIRED:
        rp, p = Path(ref) / "data" / f, Path(root) / "data" / f
        if not (rp.exists() and p.exists()):
            continue
        want = list(pd.read_csv(rp, nrows=0, encoding="utf-8-sig").columns)
        have = set(pd.read_csv(p, nrows=0, encoding="utf-8-sig").columns)
        miss = [c for c in want if c not in have]
        if miss:
            out.append((f, miss))
    return out


def coverage_gaps(root: Path) -> list[dict]:
    """Doanh nghiệp/năm có trong company_info nhưng thiếu ở một tệp báo cáo. Engine chỉ phân tích được dòng có đủ
    các tệp, nên những dòng này không có kết quả; giao diện dùng danh sách này để báo rõ thay vì để chúng biến mất."""
    d = Path(root) / "data"
    try:
        cos = pd.read_csv(d / M.FILES["company"], encoding="utf-8-sig").company_id.astype(str).unique().tolist() \
            if "company" in M.FILES else []
    except Exception:
        cos = []
    frames = {}
    for f in REQUIRED:
        try:
            df = pd.read_csv(d / f, encoding="utf-8-sig")
        except Exception:
            continue
        if {"company_id", "fiscal_year"} <= set(df.columns):
            frames[f] = set(zip(df.company_id.astype(str), df.fiscal_year.astype(int)))
    if not frames:
        return []
    years = sorted({y for s in frames.values() for _, y in s})
    cos = cos or sorted({c for s in frames.values() for c, _ in s})
    gaps = []
    for c in cos:
        for f, s in frames.items():
            miss = [y for y in years if (c, y) not in s]
            if miss:
                gaps.append({"company_id": c, "file": f, "years": miss})
    return gaps


MAX_UPLOAD_FILES = 500                 # bộ dữ liệu thật chỉ khoảng 15 tệp
MAX_UPLOAD_BYTES = 200 * 1024 * 1024   # tổng dung lượng sau giải nén, chặn zip bomb


def extract_upload(data: bytes) -> Path:
    """Giải nén bộ dữ liệu dạng .zip; chấp nhận cả zip có thư mục gốc hoặc chỉ chứa 5 tệp CSV.
    Từ chối zip quá nhiều tệp hoặc quá lớn sau giải nén (ValueError) để không làm đầy ổ đĩa."""
    h = hashlib.sha1(data).hexdigest()[:12]
    dest = Path(tempfile.gettempdir()) / f"finreport_upload_{h}"
    if not dest.exists():
        tmp = dest.with_name(f"{dest.name}.{os.getpid()}.tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                members = [m for m in z.infolist() if not m.is_dir()]
                if len(members) > MAX_UPLOAD_FILES:
                    raise ValueError(f"tệp zip có {len(members)} tệp, vượt giới hạn {MAX_UPLOAD_FILES}")
                if sum(m.file_size for m in members) > MAX_UPLOAD_BYTES:
                    raise ValueError(f"tệp zip lớn hơn {MAX_UPLOAD_BYTES // 2**20} MB sau khi giải nén")
                for m in members:
                    p = Path(m.filename)
                    if p.is_absolute() or ".." in p.parts or p.name.startswith("._") or p.drive:
                        continue
                    target = tmp / p
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(m))
            try:
                tmp.rename(dest)
            except OSError:              # phiên khác vừa giải nén cùng tệp: dùng bản đã có
                shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    hit = next(iter(sorted(dest.rglob("income_statement.csv"), key=lambda x: len(x.parts))), None)
    if hit is None:
        return dest
    if hit.parent.name == "data":
        return hit.parent.parent
    root = hit.parent / "_finreport_root"          # zip phẳng: dựng lại cấu trúc data
    if not root.exists():
        (root / "data").mkdir(parents=True)
        for f in hit.parent.glob("*.csv"):
            shutil.copy(f, root / "data" / f.name)
            shutil.copy(f, root / f.name)
    return root


_FP_CACHE: dict = {}


def fingerprint(root: Path) -> str:
    """Dấu vân tay nội dung bộ dữ liệu. Streamlit gọi hàm này ở mỗi lần tương tác, nên chỉ băm lại nội dung
    khi danh sách tệp, kích thước hoặc thời điểm sửa thay đổi."""
    files = [f for f in sorted(root.rglob("*.csv")) if not ("_finreport_root" in f.parts and f.parent == root)]
    stamp = tuple((str(f), f.stat().st_size, f.stat().st_mtime_ns) for f in files)
    hit = _FP_CACHE.get(str(root))
    if hit and hit[0] == stamp:
        return hit[1]
    h = hashlib.sha1()
    for f in files:
        h.update(f.relative_to(root).as_posix().encode()); h.update(f.read_bytes())   # as_posix: cùng dấu vân tay trên Windows và Linux
    fp = h.hexdigest()[:16]
    _FP_CACHE[str(root)] = (stamp, fp)
    return fp


def locate(root: Path, pattern: str) -> Path | None:
    hits = sorted(root.rglob(pattern), key=lambda x: len(x.parts))
    return hits[0] if hits else None


def rd(p: Path | None):
    return pd.read_csv(p, encoding="utf-8-sig") if p is not None else None


def run_all(root: Path) -> dict:
    """Chạy toàn bộ engine trên bộ dữ liệu và gom kết quả cho giao diện."""
    t0 = time.perf_counter()
    out, audit, validation, f, s, comp, total_ms = P.run(root)
    raw = M.load(root / "data")
    tmpl_p = locate(root, "alerts_template*.csv")
    sub = out
    if tmpl_p is not None:
        t = rd(tmpl_p)
        if set(KEY) <= set(t.columns) and len(t):
            sub = t[KEY].merge(out, on=KEY, how="left")[t.columns]
        else:
            sub = out[[c for c in t.columns if c in out.columns]]
    # ---- Numerical QA trên tệp câu hỏi của bộ dữ liệu (nếu có)
    qa_out = qa_graded = None
    q_p = locate(root, "qa_questions*.csv")
    key_p = locate(root, "qa_answer_key*.csv")
    if q_p is not None:
        t1 = time.perf_counter()
        eng = QA.QAEngine(root)
        init_ms = (time.perf_counter() - t1) * 1000
        qs = rd(q_p)
        rows = []
        for q in qs.itertuples():
            t2 = time.perf_counter()
            try:
                ans, fl, fd, ex, cf = eng.answer(q)
            except Exception as e:  # không bỏ trống: ghi lỗi, confidence 0 -> người phân tích xem
                ans, fl, fd, ex, cf = "", q.source_files, q.source_fields, f"Không giải được câu hỏi ({e}); cần người phân tích xem.", 0.0
            rows.append({"question_id": q.question_id, "answer": ans, "evidence_source_files": fl,
                         "evidence_source_fields": fd, "explanation": ex, "confidence": cf, "model_name": QA.MODEL_NAME,
                         "processing_time_ms": round((time.perf_counter() - t2) * 1000 + init_ms / max(len(qs), 1), 2)})
        qa_out = pd.DataFrame(rows)
        qt_p = locate(root, "qa_template*.csv")
        if qt_p is not None:
            cols = list(rd(qt_p).columns)
            qa_out = qa_out[[c for c in cols if c in qa_out.columns]]
        qa_graded = qs.merge(qa_out, on="question_id", how="left")
        if key_p is not None:
            key = rd(key_p).set_index("question_id")
            qa_graded["reference"] = [key.loc[i, "normalized_answer"] if i in key.index else None for i in qa_graded.question_id]
            qa_graded["correct"] = [QA.grade(a, key.loc[i]) if i in key.index else None
                                    for i, a in zip(qa_graded.question_id, qa_graded.answer)]
    # ---- KPI (chỉ chấm khi có đáp án mẫu trong reference)
    m = M.compute(raw)
    calc_detail, calc = KP.calc_accuracy(m, rd(locate(root, "reference_metrics*.csv")), P.TEMPLATE_METRICS)
    alerts = KP.alert_eval(out, f, rd(locate(root, "scenario_labels*.csv")))
    trace_cells, trace = KP.traceability(out, raw)
    # bảng gốc gộp để tra giá trị evidence và what-if
    base = (raw["is"].merge(raw["bs"], on=KEY, suffixes=("", "_bs"))
            .merge(raw["cf"].drop(columns=[c for c in ["net_income_vnd_mn"] if c in raw["cf"].columns]), on=KEY)
            .merge(raw["notes"], on=KEY))
    full = (out.merge(audit, on=KEY).merge(base, on=KEY, suffixes=("", "_raw"))
            .merge(f[KEY + [c for c in f.columns if c.endswith(("_peer_med", "_end_days", "_growth_pct", "_d1", "_d2"))
                            and c not in out.columns and c not in base.columns]], on=KEY))
    return {
        "root": str(root), "sub": sub, "out": out, "audit": audit, "validation": validation, "features": f,
        "full": full, "raw": raw, "base": base, "companies": raw["company"], "qa_out": qa_out, "qa_graded": qa_graded,
        "calc": calc, "calc_detail": calc_detail, "alerts": alerts, "trace": trace, "trace_cells": trace_cells,
        "pipeline_ms": total_ms, "total_ms": (time.perf_counter() - t0) * 1000,
        "years": sorted(out.fiscal_year.unique().tolist()),
        "has": {k: locate(root, p) is not None for k, p in {
            "alerts_template": "alerts_template*.csv", "qa_template": "qa_template*.csv",
            "questions": "qa_questions*.csv", "answer_key": "qa_answer_key*.csv",
            "metrics_sample": "reference_metrics*.csv", "labels": "scenario_labels*.csv"}.items()},
    }


def evidence_table(out_row: pd.Series, base: pd.DataFrame) -> pd.DataFrame:
    one = pd.DataFrame([out_row])
    cells = KP.evidence_cells(one, dedupe=True)
    cells = cells.drop_duplicates(["company_id", "file", "field", "year"])
    b = base.set_index(KEY)
    vals = []
    for c in cells.itertuples():
        try:
            vals.append(b.loc[(c.company_id, c.year), c.field])
        except KeyError:
            vals.append(np.nan)
    cells["value"] = vals
    cells["label"] = cells.field.map(lambda f: FIELD_VI.get(f, f))   # hàm, không truyền dict: LDict dịch khi đọc
    return cells.sort_values(["file", "field", "year"])


# ---------------- what-if vốn lưu động (số dư cuối kỳ) ----------------
def whatif(r: pd.Series, dso_target: float, dio_target: float) -> dict:
    """Đưa DSO/DIO cuối kỳ về mục tiêu với doanh thu và giá vốn giữ nguyên.
    Phải thu cuối kỳ mới = DSO mục tiêu × Doanh thu ÷ 365; phần chênh với phải thu thực tế là tiền giải phóng
    (dương) hoặc bị giam thêm (âm) trong năm, cộng thẳng vào CFO và FCF của năm đó (tác động một lần)."""
    rev, cogs = r.revenue_vnd_mn, r.cost_of_goods_sold_vnd_mn
    ar1 = dso_target * rev / 365
    inv1 = dio_target * cogs / 365
    rel_ar = r.accounts_receivable_vnd_mn - ar1
    rel_inv = r.inventory_vnd_mn - inv1
    fcf0 = r.free_cash_flow_vnd_mn
    return {"ar0": r.accounts_receivable_vnd_mn, "ar1": ar1, "inv0": r.inventory_vnd_mn, "inv1": inv1,
            "rel_ar": rel_ar, "rel_inv": rel_inv, "fcf0": fcf0, "fcf1": fcf0 + rel_ar + rel_inv,
            "cfo0": r.net_cash_from_operating_activities_vnd_mn,
            "cfo1": r.net_cash_from_operating_activities_vnd_mn + rel_ar + rel_inv,
            # doanh thu / giá vốn bằng 0 (có thể gặp ở bộ dữ liệu ẩn): DSO/DIO không xác định thay vì lỗi chia 0
            "dso0": r.accounts_receivable_vnd_mn / rev * 365 if rev else np.nan,
            "dio0": r.inventory_vnd_mn / cogs * 365 if cogs else np.nan}


def whatif_ok(r: pd.Series) -> bool:
    """What-if chỉ có nghĩa khi doanh thu và giá vốn dương."""
    return bool(pd.notna(r.revenue_vnd_mn) and r.revenue_vnd_mn > 0 and
                pd.notna(r.cost_of_goods_sold_vnd_mn) and r.cost_of_goods_sold_vnd_mn > 0)


# ---------------- nhật ký quyết định (lưu tệp trên máy chủ) ----------------
LOG_COLS = ["at", "company_id", "fiscal_year", "scenario", "severity", "decision", "reason", "analyst", "data_fingerprint"]


_WRITABLE: dict = {}


def _writable(d: Path) -> bool:
    if str(d) in _WRITABLE:
        return _WRITABLE[str(d)]
    _WRITABLE[str(d)] = _check_writable(d)
    return _WRITABLE[str(d)]


def _check_writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / f".write_test_{os.getpid()}"
        t.write_text("ok", encoding="utf-8")
        t.unlink()
        return True
    except OSError:
        return False


def log_path() -> Path:
    """Nhật ký quyết định nằm trong outputs/ của thư mục app; nếu thư mục đó không ghi được (ổ đĩa chỉ đọc,
    thư mục hệ thống trên máy lạ) thì chuyển sang thư mục tạm của Windows/macOS để app không dừng."""
    p = Path(os.environ.get("FINREPORT_LOG", ROOT / "outputs" / "decision_log.csv"))
    if not _writable(p.parent):
        p = Path(tempfile.gettempdir()) / "FinReport_Intelligence" / "decision_log.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
    return p


def read_log() -> pd.DataFrame:
    p = log_path()
    if p.exists():
        try:
            return pd.read_csv(p, encoding="utf-8-sig", dtype={"reason": str, "analyst": str}).fillna({"reason": "", "analyst": ""})
        except Exception:
            pass
    return pd.DataFrame(columns=LOG_COLS)


import threading  # noqa: E402

_LOG_LOCK = threading.Lock()


def append_log(rec: dict) -> None:
    """Ghi thêm một quyết định. Có khóa để hai phiên trình duyệt bấm cùng lúc không ghi đè mất dòng của nhau."""
    rec = {**rec, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    with _LOG_LOCK:
        df = pd.concat([read_log(), pd.DataFrame([rec])], ignore_index=True)[LOG_COLS]
        df.to_csv(log_path(), index=False, encoding="utf-8-sig")


def unknown_path() -> Path:
    """Nhật ký câu hỏi trợ lý chưa nhận ra: cùng thư mục với nhật ký quyết định (outputs/ hoặc thư mục tạm)."""
    return log_path().with_name("cau_chua_hieu.csv")


def log_unknown(q: str) -> None:
    """Ghi câu hỏi trợ lý chưa nhận ra, để bổ sung luật sau. Lỗi ghi không được làm dừng trợ lý."""
    try:
        p = unknown_path()
        with _LOG_LOCK:
            new = not p.exists()
            with p.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["at", "question"])
                w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), q.strip()[:500]])
    except OSError:
        pass


def read_unknown() -> pd.DataFrame:
    p = unknown_path()
    try:
        return pd.read_csv(p, encoding="utf-8-sig") if p.exists() else pd.DataFrame(columns=["at", "question"])
    except Exception:
        return pd.DataFrame(columns=["at", "question"])


def archive_log() -> str:
    p = log_path()
    if not p.exists():
        return "chưa có nhật ký"
    dst = p.with_name(f"{p.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    p.rename(dst)
    return dst.name


def current_decisions(fp: str) -> dict:
    df = read_log()
    if df.empty:
        return {}
    df = df[df.data_fingerprint == fp]
    last = df.groupby(["company_id", "fiscal_year"]).tail(1)
    return {(r.company_id, int(r.fiscal_year)): r for r in last.itertuples()}


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


# ---------------- kiểm chứng: đổi ngưỡng / sửa số liệu đầu vào rồi chạy lại đúng pipeline ----------------
import threading  # noqa: E402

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
