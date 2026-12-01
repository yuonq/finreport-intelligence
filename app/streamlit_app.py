"""FinReport Intelligence – giao diện Streamlit v3 «Cobalt Pulse».

Chạy:  streamlit run app/streamlit_app.py
Bộ dữ liệu: thư mục chứa data/ (và tùy chọn reference/, templates/). Ứng dụng tự tìm ./datapack,
../datapack hoặc biến môi trường FINREPORT_DATAPACK; cũng có thể tải lên tệp .zip của bộ dữ liệu mới.

Giao diện v3: nền gradient cobalt–teal, khối kính mờ (glassmorphism), thẻ chỉ số nghiêng 3D khi rê chuột, không gian rủi ro 3D
và mặt cong what-if 3D. Toàn bộ là CSS + Plotly có sẵn; font Be Vietnam Pro và Bricolage Grotesque đóng gói trong app/static/fonts
(khai báo ở .streamlit/config.toml), không tải gì từ Internet, chạy offline.
Mọi con số vẫn do engine tính lại trên bộ dữ liệu đang chọn; giao diện không giữ số liệu nhúng sẵn.
"""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

import core as C
import ctx
from services import _llm_forget, _llm_key_changed, _llm_persist, data_checks, llm_status_box, load
from ui.components import brand_logo_html, e, footer, hero, is_local, tcap, tech
from ui.theme import ASSETS, CSS
from views.alerts import page_alerts
from views.assistant import chat_fab
from views.company import page_company
from views.home import page_home
from views.kpi import page_kpi
from views.overview import page_overview
from views.verify import page_verify
from views.whatif import page_whatif

st.set_page_config(page_title="FinReport Intelligence", page_icon=str(ASSETS / "logo.png"), layout="wide",
                   initial_sidebar_state="expanded")

PAGES = ["Trang chủ", "Tổng quan ngành", "Hồ sơ doanh nghiệp", "Trung tâm cảnh báo", "What-if vốn lưu động",
         "Kiểm chứng", "KPI & xuất file"]
ICONS = {"Trang chủ": ":material/home:", "Tổng quan ngành": ":material/space_dashboard:", "Hồ sơ doanh nghiệp": ":material/domain:",
         "Trung tâm cảnh báo": ":material/notifications_active:",
         "What-if vốn lưu động": ":material/tune:", "Kiểm chứng": ":material/fact_check:",
         "KPI & xuất file": ":material/insights:"}
st.markdown(CSS, unsafe_allow_html=True)


with st.sidebar:
    _logo = brand_logo_html()
    _cls = "brand has-logo" if "brandlogo" in _logo else "brand"
    st.markdown(f'<div class="{_cls}">{_logo}<div><div class="name">FinReport Intelligence</div>'
                '<div class="sub">Calculate · Verify · Explain</div></div></div>', unsafe_allow_html=True)
    st.markdown('<span class="chip" style="margin-top:10px;background:linear-gradient(135deg,var(--warning-soft),var(--warning));color:var(--warning-ink)">DỮ LIỆU GIẢ LẬP</span>',
                unsafe_allow_html=True)
    st.write("")
    with st.expander("Nguồn dữ liệu", expanded=False, icon=":material/database:"):
        dflt = C.default_datapack()
        local = is_local()
        modes = ["Thư mục trên máy chủ", "Tải lên tệp .zip"] if local else ["Bộ dữ liệu mặc định", "Tải lên tệp .zip"]
        mode = st.radio("Chọn bộ dữ liệu", modes, key="src_mode", label_visibility="collapsed")
        root = None
        if mode == "Thư mục trên máy chủ":
            path = st.text_input("Đường dẫn bộ dữ liệu (thư mục chứa data/)", value=str(dflt or ""), key="src_path")
            if path:
                root = Path(path).expanduser()
        elif mode == "Bộ dữ liệu mặc định":
            root = dflt
            tcap("Bản triển khai công khai chỉ dùng bộ dữ liệu đi kèm app hoặc tệp .zip tải lên.")
        else:
            up = st.file_uploader("Bộ dữ liệu (.zip)", type=["zip"], key="src_zip",
                                  help=("Zip chứa thư mục data/ (và tùy chọn reference/, templates/), "
                                        "hoặc chỉ 5 tệp CSV của data.") if tech() else "Tệp .zip chứa bộ dữ liệu (cùng cấu trúc thư mục mẫu).")
            if up is not None:
                try:
                    root = C.extract_upload(up.getvalue())
                except Exception as ex:  # zip hỏng hoặc vượt giới hạn: báo rõ, không dừng app
                    st.error(f"Không đọc được tệp zip: {ex}")
ctx.root = root

if root is None or not root.exists() or C.missing_files(root):
    hero("FinReport Intelligence", "Chưa có bộ dữ liệu", "Mở mục Nguồn dữ liệu ở thanh bên để chọn thư mục hoặc tải lên tệp .zip.")
    if root is not None and root.exists():
        st.error("Bộ dữ liệu thiếu tệp bắt buộc trong data/: " + ", ".join(C.missing_files(root)))
    st.markdown("Bộ dữ liệu cần 5 tệp: " + ", ".join(f"`{f}`" for f in C.REQUIRED) +
                ". Tệp câu hỏi, đáp án mẫu và template trong `reference/`, `templates/` là tùy chọn.")
    st.stop()

FP = C.fingerprint(root)
ctx.FP = FP


SCHEMA, GAPS = data_checks(str(root), FP)
ctx.GAPS = GAPS
if SCHEMA:   # thiếu cột: báo rõ tệp nào thiếu cột nào, không chạy engine
    hero("FinReport Intelligence", "Bộ dữ liệu sai cấu trúc", "Một số tệp thiếu cột bắt buộc nên engine không chạy được.")
    st.error("Bộ dữ liệu thiếu cột bắt buộc:\n\n" + "\n".join(f"- `{f}`: thiếu " + ", ".join(f"`{c}`" for c in cols)
                                                            for f, cols in SCHEMA))
    st.stop()
try:
    D = load(str(root), FP)
except Exception as ex:  # lỗi khác của dữ liệu: báo rõ, không dừng âm thầm
    st.error(f"Không chạy được engine trên bộ dữ liệu này: {type(ex).__name__}: {ex}")
    st.stop()
ctx.D = D

FULL, OUT, AUD = D["full"], D["out"], D["audit"]
ctx.FULL = FULL
ctx.OUT = OUT
YEARS = D["years"]
ctx.YEARS = YEARS
COS = D["companies"].company_id.tolist()
ctx.COS = COS
NAME = dict(zip(D["companies"].company_id, D["companies"].company_name))
ctx.NAME = NAME
INFO = D["companies"].set_index("company_id")
ctx.INFO = INFO


# Liên kết trực tiếp tới một màn hình, ví dụ http://127.0.0.1:8501/?page=alerts (chỉ áp dụng ở lần tải đầu của phiên)
PAGE_SLUGS = dict(zip(["home", "overview", "company", "alerts", "whatif", "verify", "kpi"], PAGES, strict=True))
if "url_page_applied" not in st.session_state:
    st.session_state["url_page_applied"] = True
    if st.query_params.get("page") in PAGE_SLUGS:
        st.session_state["page"] = PAGE_SLUGS[st.query_params["page"]]
st.session_state.setdefault("page", PAGES[0])
if st.session_state["page"] not in PAGES:
    st.session_state["page"] = PAGES[0]
st.session_state.setdefault("year", YEARS[-1])
if st.session_state["year"] not in YEARS:
    st.session_state["year"] = YEARS[-1]
st.session_state.setdefault("co", FULL[FULL.fiscal_year == YEARS[-1]].sort_values("priority_rank").company_id.iloc[0])
if st.session_state["co"] not in COS:
    st.session_state["co"] = COS[0]

import llm as LLM  # noqa: E402 - finreport/ đã có trong sys.path qua core


if "llm_loaded" not in st.session_state:   # phiên mới (kể cả F5): nạp key và trạng thái công tắc đã lưu trên máy
    st.session_state["llm_loaded"] = True
    _saved = LLM.load_saved()
    if _saved.get("key"):
        st.session_state["gemini_key"] = _saved["key"]
        st.session_state["llm_on"] = _saved["on"]


with st.sidebar:
    if st.session_state.get("page") not in PAGES:   # phiên cũ còn giữ màn hình đã bỏ (Hỏi đáp số liệu)
        st.session_state["page"] = PAGES[0]
    with st.container(key="nav"):
        st.radio("Màn hình", PAGES, key="page", label_visibility="collapsed", format_func=lambda p: f"{ICONS[p]}  {p}")
    st.selectbox("Năm tài chính", YEARS, key="year")
    with st.expander("Cài đặt", expanded=False, icon=":material/settings:"):
        st.toggle("Hiện chi tiết kỹ thuật", key="tech",
                  help="Tắt: giao diện tối giản, chỉ kết quả chính. Bật: hiện đầy đủ (3 bước Verify, number-guard, mã kịch bản, "
                       "tên trường gốc, bảng 18 chỉ tiêu, truy vết công thức, bảng so sánh) để giải thích khi cần kiểm tra sâu.")
        st.session_state.setdefault("sfx", True)
        st.toggle("Âm thanh", key="sfx", help="Tiếng nhẹ khi chuyển màn hình, chuyển tab, gửi tin cho trợ lý và khi trợ lý trả lời.")
        st.toggle("Trợ lý mở rộng (Gemini, cần Internet)", key="llm_on", on_change=_llm_persist,
                  help="Mô hình Gemini giúp trợ lý (nút tròn góc phải dưới) hiểu câu hỏi khó; số liệu vẫn lấy từ engine và được đối chiếu "
                       "trước khi hiển thị. Tắt hoặc mất mạng thì trợ lý luật offline trả lời.")
        if st.session_state.get("llm_on"):
            if not os.environ.get("GEMINI_API_KEY"):
                if "llm_key_in" not in st.session_state:
                    st.session_state["llm_key_in"] = st.session_state.get("gemini_key", "")
                st.text_input("API key Gemini (Google AI Studio)", type="password", key="llm_key_in", on_change=_llm_key_changed,
                              help="Dán key rồi bấm Enter. Hoặc đặt biến môi trường GEMINI_API_KEY.")
                st.checkbox("Ghi nhớ trên máy này", value=True, key="llm_remember", on_change=_llm_persist,
                            help="Lưu key ở %LOCALAPPDATA%\\FinReport\\gemini.json trên máy này (ngoài thư mục project, "
                                 "không nằm trong repo), nên tải lại trang (F5) hay mở lại app không phải dán lại.")
                if LLM.key_file().exists():
                    st.button("Xóa key đã lưu trên máy", icon=":material/delete:", key="llm_forget", on_click=_llm_forget,
                              width="stretch")
            llm_status_box()
    v_ok = int((AUD.verify_status == "PASS").sum())
    g_ok = int((AUD.guard_status == "PASS").sum())
    val = D["validation"]
    if tech():
        st.markdown(
            f'<div class="sidecard"><span class="ok"></span><b>Engine sẵn sàng</b> · {C.vn(D["pipeline_ms"])} ms<br>'
            f'Bộ dữ liệu <span class="mono">{e(Path(D["root"]).name)}</span><br>'
            f'{len(COS)} doanh nghiệp · {YEARS[0]}–{YEARS[-1]} · triệu VND<br>'
            f'Kiểm tra dữ liệu {int((val.status == "PASS").sum())}/{len(val)} · Verify {v_ok}/{len(AUD)}<br>'
            f'Number-guard {g_ok}/{len(AUD)}</div>', unsafe_allow_html=True)
    else:
        all_ok = v_ok == len(AUD) and g_ok == len(AUD) and bool((val.status == "PASS").all())
        st.markdown(
            f'<div class="sidecard"><span class="ok"></span><b>'
            f'{"Số liệu đã được kiểm chứng" if all_ok else "Có dòng chưa qua kiểm chứng"}</b><br>'
            f'{len(COS)} doanh nghiệp · {YEARS[0]}–{YEARS[-1]}<br>Đơn vị: triệu VND</div>', unsafe_allow_html=True)
    if GAPS:
        n_co = len({g["company_id"] for g in GAPS})
        st.markdown(f'<div class="sidecard warn"><b>⚠ {n_co} doanh nghiệp thiếu dữ liệu</b><br>'
                    'Xem chi tiết ở màn hình Tổng quan ngành.</div>', unsafe_allow_html=True)

PAGE, Y = st.session_state["page"], st.session_state["year"]
ctx.PAGE = PAGE
ctx.Y = Y


{"Trang chủ": page_home, "Tổng quan ngành": page_overview, "Hồ sơ doanh nghiệp": page_company, "Trung tâm cảnh báo": page_alerts,
 "What-if vốn lưu động": page_whatif, "Kiểm chứng": page_verify,
 "KPI & xuất file": page_kpi}[PAGE]()
footer()
chat_fab()
