"""Analyst decision log and the log of questions the assistant did not understand (CSV files on the server)."""
from __future__ import annotations

import csv
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import pandas as pd

from presentation import ROOT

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
