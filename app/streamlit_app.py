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
from i18n import LANGS, T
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

# Ngôn ngữ giao diện: ?lang=en ở lần tải đầu của phiên, sau đó theo nút chọn ở thanh bên
if "lang" not in st.session_state:
    st.session_state["lang"] = "en" if st.query_params.get("lang") == "en" else "vi"
st.session_state.setdefault("_lang_last", st.session_state["lang"])


def _keep_lang() -> None:
    """Bấm lại nút đang chọn sẽ bỏ chọn (None): giữ ngôn ngữ trước đó. Phải chạy trong callback,
    vì sau khi widget đã tạo thì không được gán st.session_state["lang"] nữa."""
    if st.session_state.get("lang") not in LANGS:
        st.session_state["lang"] = st.session_state.get("_lang_last", "vi")
    st.session_state["_lang_last"] = st.session_state["lang"]


with st.sidebar:
    _logo = brand_logo_html()
    _cls = "brand has-logo" if "brandlogo" in _logo else "brand"
    st.markdown(f'<div class="{_cls}">{_logo}<div><div class="name">FinReport Intelligence</div>'
                '<div class="sub">Calculate · Verify · Explain</div></div></div>', unsafe_allow_html=True)
    chip = st.empty()   # nhãn giả lập / dữ liệu thật: điền sau khi biết bộ dữ liệu
    st.segmented_control("Ngôn ngữ / Language", list(LANGS), key="lang", format_func=LANGS.get,
                         label_visibility="collapsed", width="stretch", on_change=_keep_lang)
    with st.expander(T("Nguồn dữ liệu"), expanded=False, icon=":material/database:"):
        dflt = C.default_datapack()
        local = is_local()
        packs = C.bundled_packs()          # nhãn -> thư mục của bộ dữ liệu đi kèm app
        pack_of = {v: k for k, v in packs.items()}
        modes = ["Bộ dữ liệu đi kèm", "Thư mục trên máy chủ", "Tải lên tệp .zip"] if local else ["Bộ dữ liệu đi kèm", "Tải lên tệp .zip"]
        if not packs:
            modes = modes[1:]
        if "src_mode" not in st.session_state:   # FINREPORT_DATAPACK trỏ ra ngoài bộ đi kèm: mở sẵn ô thư mục
            st.session_state["src_mode"] = "Thư mục trên máy chủ" if (local and dflt and dflt not in pack_of) else modes[0]
        mode = st.radio(T("Chọn bộ dữ liệu"), modes, key="src_mode", label_visibility="collapsed", format_func=T)
        root = None
        if mode == "Bộ dữ liệu đi kèm":
            if "src_pack" not in st.session_state:   # mặc định: bộ đầu tiên (dữ liệu thật); ?data=synthetic / ?data=real chọn thẳng
                by_dir = {v.name: k for k, v in packs.items()}
                want = {"synthetic": "datapack", "real": "datapack_real"}.get(st.query_params.get("data", ""))
                env = os.environ.get("FINREPORT_DATAPACK")
                st.session_state["src_pack"] = (by_dir.get(want) or (pack_of.get(dflt) if env else None)
                                                or next(iter(packs)))
            # radio thay cho ô chọn: nhãn xuống dòng được, không bị cắt trong thanh bên hẹp
            lab = st.radio(T("Bộ dữ liệu"), list(packs), key="src_pack", format_func=T)
            root = packs[lab]
            if not local:
                tcap(T("Bản triển khai công khai chỉ dùng bộ dữ liệu đi kèm app hoặc tệp .zip tải lên."))
        elif mode == "Thư mục trên máy chủ":
            path = st.text_input(T("Đường dẫn bộ dữ liệu (thư mục chứa data/)"), value=str(dflt or ""), key="src_path")
            if path:
                root = Path(path).expanduser()
        else:
            up = st.file_uploader(T("Bộ dữ liệu (.zip)"), type=["zip"], key="src_zip",
                                  help=T("Zip chứa thư mục data/ (và tùy chọn reference/, templates/), hoặc chỉ 5 tệp CSV của data.")
                                  if tech() else T("Tệp .zip chứa bộ dữ liệu (cùng cấu trúc thư mục mẫu)."))
            if up is not None:
                try:
                    root = C.extract_upload(up.getvalue())
                except Exception as ex:  # zip hỏng hoặc vượt giới hạn: báo rõ, không dừng app
                    st.error(T("Không đọc được tệp zip: {ex}", ex=ex))
ctx.root = root

if root is None or not root.exists() or C.missing_files(root):
    hero("FinReport Intelligence", T("Chưa có bộ dữ liệu"), T("Mở mục Nguồn dữ liệu ở thanh bên để chọn thư mục hoặc tải lên tệp .zip."))
    if root is not None and root.exists():
        st.error(T("Bộ dữ liệu thiếu tệp bắt buộc trong data/: ") + ", ".join(C.missing_files(root)))
    st.markdown(T("Bộ dữ liệu cần 5 tệp: ") + ", ".join(f"`{f}`" for f in C.REQUIRED) +
                T(". Tệp câu hỏi, đáp án mẫu và template trong `reference/`, `templates/` là tùy chọn."))
    st.stop()

FP = C.fingerprint(root)
ctx.FP = FP


SCHEMA, GAPS = data_checks(str(root), FP)
ctx.GAPS = GAPS
if SCHEMA:   # thiếu cột: báo rõ tệp nào thiếu cột nào, không chạy engine
    hero("FinReport Intelligence", T("Bộ dữ liệu sai cấu trúc"), T("Một số tệp thiếu cột bắt buộc nên engine không chạy được."))
    st.error(T("Bộ dữ liệu thiếu cột bắt buộc:") + "\n\n" + "\n".join(f"- `{f}`: " + T("thiếu") + " " + ", ".join(f"`{c}`" for c in cols)
                                                            for f, cols in SCHEMA))
    st.stop()
try:
    D = load(str(root), FP)
except Exception as ex:  # lỗi khác của dữ liệu: báo rõ, không dừng âm thầm
    st.error(T("Không chạy được engine trên bộ dữ liệu này: {err}", err=f"{type(ex).__name__}: {ex}"))
    st.stop()
ctx.D = D
_chip_style = ("background:linear-gradient(135deg,var(--teal),var(--success));color:#fff" if D["real"]
               else "background:linear-gradient(135deg,var(--warning-soft),var(--warning));color:var(--warning-ink)")
chip.markdown(f'<span class="chip" style="margin-top:10px;{_chip_style}">'
              + (T("DỮ LIỆU THẬT · CÔNG KHAI") if D["real"] else T("DỮ LIỆU GIẢ LẬP")) + '</span>', unsafe_allow_html=True)
PROFILE_LABEL = {"TH": "Ngưỡng mặc định (thiết kế trên dữ liệu giả lập)",
                 "TH_VN": "Ngưỡng cho DN niêm yết Việt Nam (luật mức tuyệt đối, so sánh trong ngành)"}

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

from finreport import llm as LLM  # noqa: E402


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
        st.radio(T("Màn hình"), PAGES, key="page", label_visibility="collapsed", format_func=lambda p: f"{ICONS[p]}  {T(p)}")
    st.selectbox(T("Năm tài chính"), YEARS, key="year")
    INDUSTRY = None   # lọc theo ngành: chỉ hiện khi bộ dữ liệu có nhiều ngành (bộ dữ liệu thật)
    _ind = ["Tất cả"] + INFO.industry.value_counts().index.tolist() if "industry" in INFO.columns else ["Tất cả"]
    if len(_ind) > 2:
        if st.session_state.get("industry") not in _ind:
            st.session_state["industry"] = "Tất cả"
        st.selectbox(T("Ngành"), _ind, key="industry",
                     format_func=lambda v: T(v) if v == "Tất cả" else f"{v} ({int((INFO.industry == v).sum())})")
        if st.session_state["industry"] != "Tất cả":
            INDUSTRY = st.session_state["industry"]
            COS = INFO.index[INFO.industry == INDUSTRY].tolist()
            FULL = FULL[FULL.company_id.isin(COS)]
            ctx.COS, ctx.FULL = COS, FULL
    ctx.INDUSTRY = INDUSTRY
    with st.expander(T("Cài đặt"), expanded=False, icon=":material/settings:"):
        st.toggle(T("Hiện chi tiết kỹ thuật"), key="tech",
                  help=T("Tắt: giao diện tối giản, chỉ kết quả chính. Bật: hiện đầy đủ (3 bước Verify, number-guard, mã kịch bản, "
                         "tên trường gốc, bảng 18 chỉ tiêu, truy vết công thức, bảng so sánh) để giải thích khi cần kiểm tra sâu."))
        st.session_state.setdefault("sfx", True)
        st.toggle(T("Âm thanh"), key="sfx", help=T("Tiếng nhẹ khi chuyển màn hình, chuyển tab, gửi tin cho trợ lý và khi trợ lý trả lời."))
        st.toggle(T("Trợ lý mở rộng (Gemini, cần Internet)"), key="llm_on", on_change=_llm_persist,
                  help=T("Mô hình Gemini giúp trợ lý (nút tròn góc phải dưới) hiểu câu hỏi khó; số liệu vẫn lấy từ engine và được đối chiếu "
                         "trước khi hiển thị. Tắt hoặc mất mạng thì trợ lý luật offline trả lời."))
        if st.session_state.get("llm_on"):
            if not os.environ.get("GEMINI_API_KEY"):
                if "llm_key_in" not in st.session_state:
                    st.session_state["llm_key_in"] = st.session_state.get("gemini_key", "")
                st.text_input(T("API key Gemini (Google AI Studio)"), type="password", key="llm_key_in", on_change=_llm_key_changed,
                              help=T("Dán key rồi bấm Enter. Hoặc đặt biến môi trường GEMINI_API_KEY."))
                st.checkbox(T("Ghi nhớ trên máy này"), value=True, key="llm_remember", on_change=_llm_persist,
                            help=T("Lưu key ở %LOCALAPPDATA%\\FinReport\\gemini.json trên máy này (ngoài thư mục project, "
                                   "không nằm trong repo), nên tải lại trang (F5) hay mở lại app không phải dán lại."))
                if LLM.key_file().exists():
                    st.button(T("Xóa key đã lưu trên máy"), icon=":material/delete:", key="llm_forget", on_click=_llm_forget,
                              width="stretch")
            llm_status_box()
    v_ok = int((AUD.verify_status == "PASS").sum())
    g_ok = int((AUD.guard_status == "PASS").sum())
    val = D["validation"]
    if tech():
        st.markdown(
            f'<div class="sidecard"><span class="ok"></span><b>{T("Engine sẵn sàng")}</b> · {C.vn(D["pipeline_ms"])} ms<br>'
            f'{T("Bộ dữ liệu")} <span class="mono">{e(Path(D["root"]).name)}</span><br>'
            f'{T("{n} doanh nghiệp", n=len(COS))} · {YEARS[0]}–{YEARS[-1]} · {T("triệu VND")}<br>'
            f'{T("Kiểm tra dữ liệu")} {int((val.status == "PASS").sum())}/{len(val)} · Verify {v_ok}/{len(AUD)}<br>'
            f'Number-guard {g_ok}/{len(AUD)}<br>'
            f'{T("Bộ ngưỡng")} <span class="mono">{D["profile"]}</span></div>', unsafe_allow_html=True)
    else:
        # Đẳng thức kế toán sai là lỗi; biến động bất thường so với năm trước và số đầu kỳ trình bày lại chỉ là điểm cần xem
        soft = val.check.str.startswith("Outlier") | val.check.str.startswith("CF continuity")
        n_hard = int(((val.status != "PASS") & ~soft).sum())
        n_soft = int(((val.status != "PASS") & soft).sum())
        all_ok = v_ok == len(AUD) and g_ok == len(AUD) and n_hard == 0
        notes = []
        if n_hard:
            notes.append(T("{n} dòng số liệu nguồn không khớp đẳng thức kế toán", n=n_hard))
        if n_soft:
            notes.append(T("{n} biến động bất thường cần xem", n=n_soft))
        st.markdown(
            f'<div class="sidecard"><span class="ok"></span><b>'
            f'{T("Số liệu đã được kiểm chứng") if all_ok else T("Có dòng chưa qua kiểm chứng")}</b><br>'
            + "".join(f'<span style="font-size:.85em">{e(x)}</span><br>' for x in notes) +
            f'{T("{n} doanh nghiệp", n=len(COS))} · {YEARS[0]}–{YEARS[-1]}<br>{T("Đơn vị: triệu VND")}<br>'
            f'{T(PROFILE_LABEL[D["profile"]])}</div>', unsafe_allow_html=True)
    if GAPS:
        n_co = len({g["company_id"] for g in GAPS})
        st.markdown(f'<div class="sidecard warn"><b>⚠ {T("{n} doanh nghiệp thiếu dữ liệu", n=n_co)}</b><br>'
                    f'{T("Xem chi tiết ở màn hình Tổng quan ngành.")}</div>', unsafe_allow_html=True)

st.session_state.setdefault("co", FULL[FULL.fiscal_year == YEARS[-1]].sort_values("priority_rank").company_id.iloc[0])
if st.session_state["co"] not in COS:
    st.session_state["co"] = FULL[FULL.fiscal_year == YEARS[-1]].sort_values("priority_rank").company_id.iloc[0]         if len(FULL[FULL.fiscal_year == YEARS[-1]]) else COS[0]

PAGE, Y = st.session_state["page"], st.session_state["year"]
ctx.PAGE = PAGE
ctx.Y = Y


{"Trang chủ": page_home, "Tổng quan ngành": page_overview, "Hồ sơ doanh nghiệp": page_company, "Trung tâm cảnh báo": page_alerts,
 "What-if vốn lưu động": page_whatif, "Kiểm chứng": page_verify,
 "KPI & xuất file": page_kpi}[PAGE]()
footer()
chat_fab()
