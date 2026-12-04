"""Finding, uploading and running a dataset: locate the datapack, check its files and schema, unpack an uploaded zip
safely, fingerprint its content, run the whole engine once (run_all) and the working-capital what-if."""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from presentation import FIELD_VI, KEY, REQUIRED, ROOT, M  # noqa: F401  (M: engine metrics module)
from finreport import kpi as KP
from finreport import pipeline as P
from finreport import qa as QA
from finreport import signals as S

# Bộ dữ liệu đi kèm app: (thư mục, nhãn hiển thị), bộ đầu tiên là mặc định. Thư mục nào không có thì không hiện.
# Dữ liệu thật đứng đầu; bộ giả lập (có đáp án mẫu để chấm KPI) mở bằng ?data=synthetic.
BUNDLED = [("datapack_real", "Niêm yết thật · 279 DN"), ("datapack", "Giả lập · 12 DN")]


def bundled_packs() -> dict[str, Path]:
    """Nhãn -> thư mục của các bộ dữ liệu đi kèm app (có đủ data/income_statement.csv)."""
    return {lab: (ROOT / d).resolve() for d, lab in BUNDLED if (ROOT / d / "data" / "income_statement.csv").exists()}


def scorecard(root: Path) -> dict | None:
    """Điểm scorecard đã tính sẵn (tools/round4.py scores) đi kèm bộ dữ liệu thật; None nếu bộ dữ liệu không có."""
    f, m = Path(root) / "reference" / "scorecard_scores.csv", Path(root) / "reference" / "scorecard_meta.json"
    if not (f.is_file() and m.is_file()):
        return None
    import json
    return {"scores": pd.read_csv(f, encoding="utf-8-sig"), "meta": json.loads(m.read_text(encoding="utf-8"))}


def is_real(root: Path) -> bool:
    """Bộ dữ liệu thật: company_info.data_is_synthetic là FALSE (bộ giả lập ghi TRUE; thiếu cột thì coi là giả lập)."""
    try:
        co = pd.read_csv(Path(root) / "data" / M.FILES["company"], encoding="utf-8-sig")
    except Exception:
        return False
    if "data_is_synthetic" not in co.columns or co.empty:
        return False
    return bool((co.data_is_synthetic.astype(str).str.upper() == "FALSE").all())


def profile(root: Path) -> tuple[str, dict]:
    """Bộ ngưỡng theo bộ dữ liệu: dữ liệu thật dùng TH_VN (luật mức tuyệt đối, so sánh trong ngành, ngưỡng hiệu chỉnh
    trên 2023-2024); còn lại dùng TH. Trả về (tên, bảng ngưỡng); S.TH được đọc lúc gọi nên chỉnh tay trên UI vẫn áp dụng."""
    return ("TH_VN", S.TH_VN) if is_real(root) else ("TH", S.TH)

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
    prof, th = profile(root)
    out, audit, validation, f, s, comp, total_ms = P.run(root, th)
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
            .merge(f[KEY + [c for c in f.columns if (c.endswith(("_peer_med", "_end_days", "_growth_pct", "_d1", "_d2"))
                                                     or c == "peer_group")
                            and c not in out.columns and c not in base.columns]], on=KEY))
    return {
        "scorecard": scorecard(root) if prof == "TH_VN" else None,
        "root": str(root), "profile": prof, "th": th, "real": prof == "TH_VN", "sub": sub, "out": out, "audit": audit, "validation": validation, "features": f,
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
