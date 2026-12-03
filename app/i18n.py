"""Song ngữ Việt/Anh cho giao diện.

Chuỗi gốc trong code là tiếng Việt; T("chuỗi") trả về bản tiếng Anh trong i18n_en.EN khi người dùng chọn English.
Chuỗi có tham số viết dạng mẫu: T("Năm {y}", y=2025). Mã của engine (LOW, CRITICAL, C012, tên trường) giữ nguyên.
tests/unit/test_i18n.py kiểm tra mọi chuỗi bọc trong T() đều có bản dịch.
"""
from __future__ import annotations

import streamlit as st

from i18n_en import EN

LANGS = {"vi": "Tiếng Việt", "en": "English"}
_OVERRIDE: str | None = None   # dùng khi chạy ngoài Streamlit (test, script)


def lang() -> str:
    if _OVERRIDE:
        return _OVERRIDE
    try:
        v = st.session_state.get("lang", "vi")
    except Exception:  # noqa: BLE001 - ngoài phiên Streamlit
        return "vi"
    return v if v in LANGS else "vi"


def is_en() -> bool:
    return lang() == "en"


def T(vi: str, **kw) -> str:
    s = EN.get(vi, vi) if is_en() else vi
    return s.format(**kw) if kw else s


def frag(s, pairs) -> str:
    """Dịch theo cụm cho câu do engine ghép (ví dụ căn cứ xếp mức); chỉ chạy khi chọn English."""
    if not is_en() or not isinstance(s, str):
        return s
    for a, b in pairs:
        s = s.replace(a, b)
    return s


class LDict(dict):
    """Dict nhãn hiển thị: giá trị được dịch khi đọc, nên code đang dùng C.SCEN_VI[x] không phải sửa."""

    def __getitem__(self, k):
        return T(super().__getitem__(k))

    def get(self, k, default=None):
        return self[k] if k in self else default

    def values(self):
        return [self[k] for k in self]

    def items(self):
        return [(k, self[k]) for k in self]


def reason_col() -> str:
    """Cột nhận xét của engine theo ngôn ngữ giao diện (cả hai bản đều qua number-guard)."""
    return "alert_reason_en" if is_en() else "alert_reason"


def num_sep() -> str:
    """Ký tự thập phân và nghìn cho Plotly: Việt «12.345,6», Anh «12,345.6»."""
    return ".," if is_en() else ",."
