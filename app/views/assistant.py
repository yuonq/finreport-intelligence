"""Trợ lý hỏi đáp: nút nổi, khung chat, hiển thị câu trả lời và bộ câu hỏi mẫu."""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import core as C
import ctx
from i18n import T, is_en
from services import asker_obj, chatbot_obj, llm_history, llm_key, llm_obj
from ui.components import e, glass, tcap, tech, toggle_chat, vi_text
from ui.theme import ASSETS, SEV_STYLE


# ======================================================================================
# 4. Trợ lý hỏi đáp (nút tròn góc phải dưới, mọi màn hình)
# ======================================================================================
def pretty_answer(a) -> str:
    """Số trả lời theo kiểu Việt Nam để đọc; CSV vẫn giữ định dạng máy."""
    s = str(a)
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        d = len(s.split(".")[1]) if "." in s else 0
        return C.vn(float(s), d)
    return s.replace(";", "; ")


def render_answer(a, ms, key="qa_ans"):
    if a.get("llm_note"):
        st.caption(a["llm_note"])
    if a["intent"] == "LLM":
        st.markdown(a["lines"][0] if tech() else vi_text(a["lines"][0]))
        used = a.get("used", [])
        st.caption(T("Trợ lý mở rộng (Gemini) · Số lấy từ engine qua {n} lần tra, đã đối chiếu trước khi hiển thị", n=len(used))
                   + (f" · {e(str(a.get('model', '')))} · {C.vn(a.get('ms', ms) / 1000, 1)} s" if tech() else ""))
        if used:
            with st.expander(T("Số liệu engine đã dùng")):
                for u in used:
                    st.markdown(f"**{e(vi_text(u['title']))}**" + (f"  \n`{e(u['call'])}`" if tech() else ""))
                    if u.get("table") is not None and len(u["table"]):
                        tb = u["table"] if tech() else u["table"].map(vi_text)
                        st.dataframe(tb, hide_index=True, width="stretch", height=min(35 * len(tb) + 38, 320))
        return
    if a["intent"] in ("INTRO", "SMALLTALK", "ABOUT", "GUIDE"):
        st.markdown(f"**{e(a['title'])}**")
        st.markdown("\n\n".join(e(x) for x in a["lines"]))
        return
    if a["intent"] == "HELP":
        st.warning(a["title"])
        st.markdown("\n\n".join(e(x) for x in a["lines"]))
        return
    with glass(key):
        st.markdown(f"#### {e(vi_text(a['title']))}")
        for n in a["notes"]:
            if "sửa lỗi gõ" in n:
                st.caption(n)
        for ln in a["lines"]:
            st.markdown(e(vi_text(ln)))
        if a["table"] is not None:
            tab = a["table"] if tech() else a["table"].map(vi_text)
            if not tech() and a["intent"] == "SIGNAL_LIST":   # bản gọn: bỏ cột mã tín hiệu, giữ ý nghĩa tiếng Việt
                tab = tab.drop(columns=["Tín hiệu"], errors="ignore")
            st.dataframe(tab.style.map(SEV_STYLE), hide_index=True, width="stretch", height=min(35 * len(tab) + 38, 560))
        for n in a["notes"]:
            if "sửa lỗi gõ" not in n:
                st.caption(vi_text(n))
        if tech():
            st.markdown(f'<span class="mono">{e(a["sources"])}</span><br><span class="small">{T("loại câu")}: {e(a["intent"])} · '
                        f'confidence {C.vn(a["confidence"], 2)} · {C.vn(ms, 1)} ms</span>', unsafe_allow_html=True)


def qa_section():
    """Ở màn hình KPI: bộ câu hỏi mẫu (đối chiếu đáp án) và, khi bật chi tiết kỹ thuật, các câu trợ lý chưa nhận ra.
    Hỏi tự do dùng trợ lý nổi (nút tròn góc phải dưới)."""
    G = ctx.D["qa_graded"]
    if G is not None:
        with st.expander(T("Bộ câu hỏi trong bộ dữ liệu ({n} câu) · đối chiếu đáp án mẫu", n=len(G)), icon=":material/checklist:"):
            qa_dataset(G)
    if tech():
        unk = C.read_unknown()
        if len(unk):
            with st.expander(T("Câu trợ lý chưa nhận ra ({n}) · dùng để bổ sung luật", n=len(unk))):
                st.dataframe(unk.iloc[::-1].rename(columns={"at": T("Lúc"), "question": T("Câu hỏi")}), hide_index=True,
                             width="stretch", height=min(35 * len(unk) + 38, 300))
                st.caption(T("Tệp") + f": {C.unknown_path()}")


BOT_IMG = ASSETS / "chatbot.png"
AV_USER = ":material/person:"
AV_BOT = str(BOT_IMG) if BOT_IMG.exists() else ":material/smart_toy:"


def _chat_pending(q: str) -> None:
    st.session_state["chat_pending"] = q


@st.cache_data(show_spinner=False)
def _img_b64(path: str) -> str:
    import base64
    return base64.b64encode(Path(path).read_bytes()).decode()


def chat_fab():
    """Trợ lý nổi: nút tròn góc phải dưới (ảnh robot), bấm để mở/đóng khung trò chuyện. Có ở mọi màn hình."""
    is_open = bool(st.session_state.get("chat_open"))
    if is_en():   # nhãn nổi cạnh nút tròn đặt trong style.css (tiếng Việt); bản tiếng Anh ghi đè tại đây
        st.markdown(f'<style>.st-key-fab_off::before{{content:"{T("Hỏi trợ lý")}"}}</style>', unsafe_allow_html=True)
    if BOT_IMG.exists():
        st.markdown(f'<style>.st-key-fab_off button{{background:url("data:image/png;base64,{_img_b64(str(BOT_IMG))}") '
                    'center/cover no-repeat, var(--navy)!important;}</style>', unsafe_allow_html=True)
    with st.container(key="fab_on" if is_open else "fab_off"):
        st.button(T("Đóng trợ lý") if is_open else T("Mở trợ lý"), key="chat_fab", on_click=toggle_chat,
                  icon=":material/close:" if is_open else None,
                  help=None if is_open else T("Hỏi trợ lý số liệu (số do engine tính và kiểm chứng)"))
    if is_open:
        with st.container(key="chatpanel"):
            chat_ui()
    with st.container(key="frjs"):
        st.html(CHAT_JS, unsafe_allow_javascript=True)
        st.html(FX_JS, unsafe_allow_javascript=True)
        if not st.session_state.get("sfx", True):
            st.markdown('<div class="fr-sfx-off"></div>', unsafe_allow_html=True)   # FX_JS thấy dấu này thì không phát tiếng


# Nền 3D (mặt lưới điểm gợn sóng, canvas 2D tự vẽ, không thư viện), âm thanh (Web Audio tự tạo, không tệp) và số đếm lên ở trang chủ.
# Nền dừng khi tab bị ẩn; máy bật «giảm chuyển động» thì chỉ vẽ một khung tĩnh và không đếm số.
FX_JS = "<script>\n" + (ASSETS / "fx.js").read_text(encoding="utf-8") + "</script>"


# Kéo thả nút tròn và khung chat, đổi cỡ khung (tay nắm góc trên trái), phóng to (nút ⤢ hoặc nhấp đúp đầu khung).
# Chỉ đổi biến CSS trên <html>; vị trí và cỡ lưu localStorage của trình duyệt (lỗi/chặn lưu thì dùng mặc định).
CHAT_JS = "<script>\n" + (ASSETS / "chat.js").read_text(encoding="utf-8") + "</script>"


def chat_ui():
    """Chatbot: lịch sử hội thoại, nhớ ngữ cảnh câu trước, gợi ý câu tiếp theo. Mọi câu trả lời do engine tính (chatbot.ChatBot)."""
    bot = chatbot_obj(str(ctx.root), ctx.FP)
    hist = st.session_state.setdefault("chat_hist", [])
    if st.session_state.get("chat_fp") != ctx.FP:   # đổi bộ dữ liệu: bắt đầu hội thoại mới
        hist.clear()
        st.session_state["chat_ctx"], st.session_state["chat_fp"] = {}, ctx.FP
    top = st.columns([6, 1, 1], vertical_alignment="center", gap="small")
    img = (f'<img alt="" src="data:image/png;base64,{_img_b64(str(BOT_IMG))}">' if BOT_IMG.exists() else "")
    s = st.session_state.get("llm_status") or {}
    mode = (T("Gemini đã kết nối") if st.session_state.get("llm_on") and llm_key() and s.get("ok") else "Offline")
    status = T("Hỏi nối tiếp · {mode} · Số do engine tính", mode=mode)
    top[0].markdown(f'<div class="chathead" title="{T("Kéo để di chuyển · Nhấp đúp để phóng to/thu nhỏ")}">{img}<div>'
                    f'<b>{T("Trợ lý FinReport")}</b><span title="{e(status)}">{e(status)}</span></div></div>', unsafe_allow_html=True)
    if top[1].button(T("Cuộc trò chuyện mới"), icon=":material/restart_alt:", disabled=not hist, key="chat_reset",
                     help=T("Cuộc trò chuyện mới")):
        hist.clear()
        st.session_state["chat_ctx"] = {}
        st.rerun()
    top[2].button(T("Thu nhỏ"), icon=":material/remove:", key="chat_close", on_click=toggle_chat, help=T("Thu nhỏ khung trò chuyện"))
    if is_en():   # trợ lý hiểu và trả lời tiếng Việt; số liệu vẫn do engine tính như bản tiếng Việt
        st.caption(T("Trợ lý hiện chỉ hỏi đáp bằng tiếng Việt. Gõ câu hỏi tiếng Việt hoặc bấm một gợi ý; số liệu trong câu trả lời vẫn do engine tính và kiểm chứng."))
    msgs = st.container(height=440, border=False, key="chatmsgs")
    with msgs:
        _chat_body(bot, hist)
    q = st.chat_input(T("Hỏi về doanh nghiệp, chỉ tiêu, cảnh báo…"), key="chat_q")
    _chat_answer(bot, hist, q)


def _chat_body(bot, hist):
    if not hist:
        intro, _ = bot.respond("bạn làm được gì")
        with st.chat_message("assistant", avatar=AV_BOT):
            render_answer(intro, 0)
        sugg = [f"Tình hình tài chính {st.session_state['co']}", f"Doanh nghiệp nào rủi ro nhất năm {ctx.Y}?",
                f"{st.session_state['co']} nên làm gì để cải thiện?", "CFO/LNST là gì?"]
        if getattr(bot, "qt", None) is not None:   # có báo cáo quý: gợi ý một câu hỏi theo kỳ
            sugg.insert(1, f"Doanh thu 6 tháng đầu năm của {st.session_state['co']}")
    else:
        for i, m in enumerate(hist):
            if m["role"] == "user":
                with st.chat_message("user", avatar=AV_USER):
                    st.markdown(f'<span class="umsg"></span>{e(m["text"])}', unsafe_allow_html=True)
            else:
                with st.chat_message("assistant", avatar=AV_BOT):
                    render_answer(m["a"], m["ms"], key=f"qa_ans_{i}")
        sugg = hist[-1]["a"].get("suggest", []) if hist[-1]["role"] == "assistant" else []
    if sugg:
        st.markdown(f'<div class="small" style="margin:4px 0 2px">{T("Gợi ý câu hỏi tiếp:")}</div>', unsafe_allow_html=True)
        for j, s in enumerate(sugg):   # khung hẹp: mỗi gợi ý một dòng
            st.button(s, key=f"sug_{len(hist)}_{j}", on_click=_chat_pending, args=(s,))


def _chat_answer(bot, hist, q):
    q = q or st.session_state.pop("chat_pending", None)
    if q and q.strip():
        t0 = time.perf_counter()
        try:
            a, nctx = bot.respond(q, st.session_state.get("chat_ctx"))
        except Exception as ex:  # không để lỗi kỹ thuật lộ ra màn hình
            a, nctx = asker_obj(str(ctx.root), ctx.FP).help(f"Chưa trả lời được câu này ({type(ex).__name__}).") | {"suggest": []}, {}
        if a.get("intent") == "HELP":   # câu trợ lý luật chưa nhận ra: ghi lại để bổ sung luật sau
            C.log_unknown(q)
        if st.session_state.get("llm_on") and llm_key():
            # trợ lý mở rộng: Gemini hiểu câu hỏi, lấy số qua engine; lỗi hoặc số không khớp → giữ câu trả lời của trợ lý luật
            with st.spinner(T("Đang hỏi trợ lý mở rộng (Gemini)…")):
                try:
                    la, why = llm_obj(str(ctx.root), ctx.FP, llm_key()).respond(q, llm_history(hist))
                except Exception as ex:  # noqa: BLE001 - thiếu thư viện, lỗi không lường trước
                    la, why = None, f"lỗi {type(ex).__name__}"
            if la is not None:
                a = {**la, "suggest": a.get("suggest", [])}
            else:
                a = {**a, "llm_note": f"Trợ lý mở rộng không dùng được ({why}); câu trả lời dưới đây từ trợ lý luật offline."}
        hist.append({"role": "user", "text": q})
        hist.append({"role": "assistant", "a": a, "ms": (time.perf_counter() - t0) * 1000})
        st.session_state["chat_ctx"] = nctx   # tên riêng: không che module ctx (cần ctx.root, ctx.FP ở trên)
        st.rerun()


def qa_dataset(G):
    """Bộ câu hỏi mẫu của bộ dữ liệu, đối chiếu đáp án mẫu."""
    n_ok = int(G.correct.sum()) if "correct" in G else None
    left, right = st.columns([3, 2], gap="medium")
    with left, glass("qa_list"):
        st.subheader(T("Bộ câu hỏi trong bộ dữ liệu ({n} câu)", n=len(G)) +
                     (T(" · {k}/{n} khớp đáp án mẫu", k=n_ok, n=len(G)) if n_ok is not None else ""))
        types = ["Tất cả"] + sorted(G.question_type.dropna().unique().tolist())
        tsel = st.selectbox(T("Loại câu hỏi"), types, format_func=lambda t: T(t) if t == "Tất cả" else t)
        view = G if tsel == "Tất cả" else G[G.question_type == tsel]
        c_type, c_q, c_ans, c_ok = T("Loại"), T("Câu hỏi"), T("Trả lời"), T("Khớp đáp án")
        tbl = pd.DataFrame({"ID": view.question_id, c_type: view.question_type, c_q: view.question_text_vi,
                            c_ans: view.answer.astype(str).str.slice(0, 60)})
        if not tech():
            tbl = tbl.drop(columns=[c_type])
        if "correct" in view:
            tbl[c_ok] = view.correct.map({True: "✓", False: "✗"}).fillna("—")
        ev = st.dataframe(tbl, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                          key=f"qa_sel_{tsel}", height=min(36 * len(tbl) + 40, 460),
                          column_config={"ID": st.column_config.TextColumn(width=48),
                                         c_type: st.column_config.TextColumn(width=170),
                                         c_q: st.column_config.TextColumn(width="large"),
                                         c_ans: st.column_config.TextColumn(width="medium"),
                                         c_ok: st.column_config.TextColumn(T("Khớp"), width=48)})
    with right, glass("qa_detail"):
        if view.empty:
            st.caption(T("Không có câu hỏi thuộc loại này."))
            return
        i = ev.selection.rows[0] if ev.selection.rows else 0
        if not ev.selection.rows:
            tcap(T("Chọn một dòng trong bảng để xem chi tiết."))
        qq = view.iloc[i]
        st.markdown(f"**{e(qq.question_id)}" + (f" · {e(qq.question_type)}" if tech() else "") + "**")
        st.markdown(f"_{e(qq.question_text_vi)}_")
        st.markdown(f"#### {e(pretty_answer(qq.answer))}")
        if pretty_answer(qq.answer) != str(qq.answer):
            tcap(T("Giá trị ghi vào qa_answers: {v}", v=qq.answer))
        if "correct" in qq and qq.correct is not None and not (isinstance(qq.correct, float) and np.isnan(qq.correct)):
            (st.success if qq.correct else st.error)(T("Đáp án mẫu: {v}", v=str(qq.reference).replace(';', '; ')))
        st.markdown(f"**{T('Cách tính:')}** {e(qq.explanation)}")
        if tech():
            st.markdown(f'<span class="mono">files: {e(qq.evidence_source_files)}<br>fields: '
                        f'{e(qq.evidence_source_fields)}</span><br><span class="small">confidence '
                        f'{C.vn(qq.confidence, 2)} · {C.vn(qq.processing_time_ms, 2)} ms</span>', unsafe_allow_html=True)
