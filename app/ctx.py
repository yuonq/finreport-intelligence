"""Ngữ cảnh của lượt chạy hiện tại (Bộ dữ liệu, bảng kết quả, năm/trang đang chọn).

streamlit_app.py gán các giá trị này sau khi nạp dữ liệu; các màn hình đọc qua `ctx.<tên>`.
"""
from __future__ import annotations

import streamlit as st


COS = None
D = None
FP = None
FULL = None
GAPS = None
INDUSTRY = None
INFO = None
NAME = None
OUT = None
PAGE = None
Y = None
YEARS = None
root = None


def row(cid, y):
    r = FULL[(FULL.company_id == cid) & (FULL.fiscal_year == y)]
    return r.iloc[0] if len(r) else None


def sc_row(cid, y):
    """Dòng scorecard (xác suất 12 tháng, điểm từng yếu tố) của DN-năm; None nếu bộ dữ liệu không kèm scorecard."""
    sc = (D or {}).get("scorecard")
    if not sc:
        return None
    t = sc["scores"]
    r = t[(t.company_id == cid) & (t.fiscal_year == y)]
    return r.iloc[0] if len(r) else None


def med(col, y):
    return FULL[FULL.fiscal_year == y][col].median()


def no_row(cid, y) -> None:
    from i18n import T
    why = [g["file"] for g in (globals().get("GAPS") or []) if g["company_id"] == cid and y in g["years"]]
    st.warning(T("Không có kết quả cho {cid} · {y}", cid=cid, y=y)
               + (T(": bộ dữ liệu thiếu dữ liệu trong {files}, hệ thống không tự điền số.", files=", ".join(why)) if why else ".")
               + " " + T("Chọn doanh nghiệp hoặc năm khác."))
