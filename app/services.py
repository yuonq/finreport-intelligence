"""Nạp dữ liệu có cache, đối tượng hỏi đáp/chatbot và cấu hình Trợ lý mở rộng (Gemini)."""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

import core as C
from finreport import chatbot as CB
from finreport import llm as LLM
from finreport import periods as PR
from i18n import T
from ui.components import e


# ======================================================================================
# Nạp dữ liệu
# ======================================================================================
@st.cache_data(show_spinner="Calculate → Verify → Explain…")   # chuỗi cố định lúc nạp module, nên dùng nhãn không phụ thuộc ngôn ngữ
def load(root_str: str, fp: str) -> dict:
    return C.run_all(Path(root_str))


@st.cache_resource(show_spinner=False)
def asker_obj(root_str: str, fp: str):
    return C.A.Asker(C.QA.QAEngine(Path(root_str)), load(root_str, fp)["out"])


@st.cache_resource(show_spinner=False)
def chatbot_obj(root_str: str, fp: str):
    """Chatbot không giữ trạng thái hội thoại (ngữ cảnh nằm trong session_state), nên dùng chung được giữa các phiên."""
    d = load(root_str, fp)
    return CB.ChatBot(asker_obj(root_str, fp), d["full"], d["th"], PR.Quarterly.load(Path(root_str)))


@st.cache_data(show_spinner=False)
def data_checks(root_str: str, fp: str):
    """Kiểm tra cấu trúc cột (so bộ dữ liệu mẫu) và độ phủ doanh nghiệp × năm của từng tệp."""
    return C.schema_problems(Path(root_str)), C.coverage_gaps(Path(root_str))


def llm_key() -> str:
    """API key cho trợ lý mở rộng: ô nhập ở thanh bên (giữ trong «gemini_key», không gắn widget nên không mất khi ẩn ô nhập),
    hoặc biến môi trường GEMINI_API_KEY. Chọn «Ghi nhớ trên máy này» thì lưu ở %LOCALAPPDATA%/FinReport (ngoài project)."""
    return (st.session_state.get("gemini_key") or os.environ.get("GEMINI_API_KEY") or "").strip()


def _llm_persist() -> None:
    if st.session_state.get("llm_remember", True) and llm_key() and not os.environ.get("GEMINI_API_KEY"):
        LLM.save_key(llm_key(), bool(st.session_state.get("llm_on")))
    elif not st.session_state.get("llm_remember", True):
        LLM.forget_key()


def _llm_key_changed() -> None:
    st.session_state["gemini_key"] = st.session_state.get("llm_key_in", "").strip()
    st.session_state.pop("llm_status", None)
    _llm_persist()


def _llm_forget() -> None:
    LLM.forget_key()
    for k in ("gemini_key", "llm_key_in", "llm_status"):
        st.session_state.pop(k, None)


def llm_status_box() -> None:
    """Kiểm tra key một lần cho mỗi key (models.get, không tốn hạn mức hỏi đáp) và hiện kết quả."""
    key = llm_key()
    if not key:
        st.caption(T("Chưa có API key: trợ lý đang dùng luật offline."))
        return
    s = st.session_state.get("llm_status")
    if not s or s.get("for") != key:
        with st.spinner(T("Đang kiểm tra kết nối Gemini…")):
            s = {**LLM.check(key), "for": key}
        st.session_state["llm_status"] = s
    if s["ok"]:
        st.markdown(f'<div class="sidecard"><span class="ok"></span><b>{T("Đã kết nối Gemini")}</b><br>'
                    f'{e(s["model"])} · {C.vn(s["ms"], 0)} ms · {T("câu hỏi gửi trợ lý sẽ qua Gemini")}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="sidecard warn"><b>{T("Chưa kết nối được Gemini")}</b><br>{e(s["msg"])}.<br>'
                    f'{T("Trợ lý vẫn trả lời bằng luật offline.")}</div>', unsafe_allow_html=True)
    st.button(T("Kiểm tra lại kết nối"), icon=":material/refresh:", key="llm_recheck",
              on_click=lambda: st.session_state.pop("llm_status", None), width="stretch")


@st.cache_resource(show_spinner=False)
def llm_obj(root_s: str, fp: str, key: str):
    from finreport import llm as LLM
    return LLM.Extended(chatbot_obj(root_s, fp), key)


def llm_history(hist) -> list[tuple[str, str]]:
    """Lịch sử rút gọn cho mô hình: câu hỏi và nội dung chữ của câu trả lời (không gồm bảng)."""
    out = []
    for m in hist[-6:]:
        if m["role"] == "user":
            out.append(("user", m["text"]))
        else:
            a = m["a"]
            out.append(("assistant", a["lines"][0] if a["intent"] == "LLM" else "\n".join([a.get("title", ""), *a.get("lines", [])[:6]])))
    return out
