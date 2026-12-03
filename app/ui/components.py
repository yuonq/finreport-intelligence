"""Thành phần giao diện dùng chung: thẻ, chip mức cảnh báo, biểu đồ, điều hướng, chọn doanh nghiệp."""
from __future__ import annotations

import html
import os
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core as C
import ctx
from i18n import T, is_en, num_sep
from ui.theme import ASSETS, COBALT, FONT, GRID, HEAD_FONT, INK, MUTED, P, SEV_3D, SEV_GRAD


# ======================================================================================
# Tiện ích giao diện
# ======================================================================================
def e(x) -> str:
    return html.escape(str(x))


def rgba(hex_color: str, a: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def chip(sev: str) -> str:
    bg, fg = SEV_GRAD.get(sev, (P["slate-line"], P["text-2"]))
    return f'<span class="chip" style="background:{bg};color:{fg}">{e(sev)}</span>'


def health(h: str) -> str:
    lab = h if st.session_state.get("tech") else C.HEALTH_VI.get(h, h)
    return f'<span class="hpill" style="color:{C.HEALTH_COLOR.get(h, "#333")}"><i></i>{e(lab)}</span>'


# Thuật ngữ tiếng Anh trong nhận xét của engine -> tiếng Việt (chỉ đổi chữ khi hiển thị, không đổi con số)
_REASON_VI = [("median ngành", "trung vị ngành"), ("YoY", "so với năm trước"),
              ("current ratio", "hệ số thanh toán hiện hành"), ("Current ratio", "Hệ số thanh toán hiện hành"),
              ("CFO margin", "biên dòng tiền HĐKD")]


_CODE_RE = None


def vi_text(s):
    """Đổi mã engine trong câu chữ (kịch bản, sức khỏe, tag, risk_score) sang tiếng Việt khi hiển thị ở bản gọn.
    Chỉ đổi chữ, không đổi con số; tệp xuất và nhật ký vẫn giữ mã gốc."""
    global _CODE_RE
    if not isinstance(s, str) or st.session_state.get("tech"):
        return s
    if _CODE_RE is None:
        vi = {**dict(C.TAG_VI), **dict(C.SCEN_VI), **dict(C.HEALTH_VI)}   # trợ lý trả lời tiếng Việt: luôn dùng nhãn gốc
        _CODE_RE = (re.compile(r"\b(" + "|".join(sorted(map(re.escape, vi), key=len, reverse=True)) + r")\b( \([^)]*\))?"), vi)
    rx, vi = _CODE_RE
    s = rx.sub(lambda m: vi[m.group(1)], s)
    for a, b in _REASON_VI:
        s = s.replace(a, b)
    return s.replace("risk_score", "điểm rủi ro")


def _reason_parts_en(text) -> list[str]:
    """Nhận xét tiếng Anh của engine -> các ý hiển thị (tách theo «;» ngoài ngoặc, giữ nguyên số)."""
    body = re.sub(r"^[A-Z_]+ \([A-Z]+\): ", "", str(text)).rstrip(".")
    parts, depth, cur = [], 0, ""
    for ch in body:
        depth += ch == "("
        depth -= ch == ")"
        if ch == ";" and depth == 0:
            parts.append(cur.strip())
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur.strip())
    out = [re.sub(r"(?<![\w.])-(?=\d)", "−", re.sub(r"(\d)x\b", r"\1×", p)) for p in parts]
    return [p[:1].upper() + p[1:] for p in out]


def reasons(text) -> list[str]:
    if is_en():
        return _reason_parts_en(text)
    out = C.fmt_reason(text)
    if st.session_state.get("tech"):
        return out
    for a, b in _REASON_VI:
        out = [x.replace(a, b) for x in out]
    return out


def hero(kicker: str, title: str, sub: str = "") -> None:
    st.markdown(f'<div class="hero"><div class="orb"></div><div class="hero-txt"><div class="kicker">{e(kicker)}</div>'
                f'<div class="h1">{e(title)}</div>' + (f'<p>{e(sub)}</p>' if sub else '') + '</div></div>', unsafe_allow_html=True)


def tech() -> bool:
    """Công tắc «Hiện chi tiết kỹ thuật» ở thanh bên. Tắt (mặc định): giao diện gọn cho người dùng nghiệp vụ.
    Bật: hiện Verify, number-guard, mã kịch bản, tên trường gốc… để giải thích khi cần kiểm tra sâu."""
    return bool(st.session_state.get("tech", False))


def tcap(text: str, where=st) -> None:
    """Chú thích chỉ hiện khi bật chi tiết kỹ thuật."""
    if tech():
        where.caption(text)


def scen(code) -> str:
    """Kịch bản dạng tiếng Việt; khi bật chi tiết kỹ thuật thì kèm mã gốc của engine."""
    return e(C.scen_vi(code)) + (f' <span class="mono">{e(code)}</span>' if tech() else "")


def glass(key: str):
    """Khối kính mờ: container có key -> lớp CSS st-key-glass_<key>."""
    return st.container(key=f"glass_{key}")


def stat3d(label: str, value, sub: str, color: str) -> str:
    return (f'<div class="stat3d" style="--acc:{color}"><div class="gem"></div><div class="lab">{e(label)}</div>'
            f'<div class="num">{e(value)}</div><div class="ids">{e(sub)}</div></div>')


def cap1(s: str) -> str:
    """Viết hoa chữ cái đầu (không đổi phần còn lại, để giữ nguyên mã như C012, ICR, DSO)."""
    s = str(s)
    return s[:1].upper() + s[1:] if s else s


def tile(label: str, value, note: str = "", delta: str | None = None, up: bool | None = None) -> str:
    """Ô chỉ số tự dựng: nhãn, số, so sánh (tùy chọn) và chú thích cùng nằm trong ô, nên các ô một hàng cao bằng nhau."""
    d = ""
    if delta:
        cls = "" if up is None else (" up" if up else " down")
        d = f'<div class="td{cls}">{"↑ " if up else "↓ " if up is False else ""}{e(delta)}</div>'
    n = f'<div class="tn">{e(cap1(note))}</div>' if note else ""
    return f'<div class="tile"><div class="tl">{e(label)}</div><div class="tv">{e(value)}</div>{d}{n}</div>'


def glassfig(fig: go.Figure, height: int, title: str | None = None) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=46 if title else 12, b=8),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(255,255,255,0.45)", font=FONT, separators=num_sep(),
                      legend=dict(orientation="h", y=-0.2, bgcolor="rgba(0,0,0,0)"),
                      hoverlabel=dict(bgcolor="rgba(15,23,42,0.92)", bordercolor="rgba(255,255,255,0.25)",
                                      font=dict(color="#F8FAFC", family=FONT["family"])))
    if title:
        fig.update_layout(title=dict(text=title, font=dict(size=15, color=INK, family=HEAD_FONT), x=0.01))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="rgba(15,23,42,0.18)", linecolor=GRID)
    return fig


def show(fig: go.Figure, where=st) -> None:
    where.plotly_chart(fig, width="stretch", config={"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d"]})


def go_to(page: str, **kw):
    st.session_state["page"] = page
    for k, v in kw.items():
        st.session_state[k] = v


def open_chat(q: str | None = None) -> None:
    """Mở khung trò chuyện nổi (góc phải dưới); có câu hỏi thì gửi luôn."""
    st.session_state["chat_open"] = True
    if q:
        st.session_state["chat_pending"] = q


def toggle_chat() -> None:
    st.session_state["chat_open"] = not st.session_state.get("chat_open", False)


# ---- Doanh nghiệp đang chọn: một khóa chung «co» cho mọi màn hình (Hồ sơ, Cảnh báo, What-if, Kiểm chứng).
# «co» không gắn với widget nào, nên không bị Streamlit xóa khi chuyển màn hình. Mỗi ô chọn có khóa widget riêng,
# được đặt theo «co» trước khi vẽ và ghi ngược vào «co» khi người dùng đổi.
def co_set(c: str) -> None:
    st.session_state["co"] = c


def co_select(where, key: str, options=None, label: str | None = None) -> str:
    opts = list(options) if options is not None else ctx.COS
    wk = f"pick_{key}"
    cur = st.session_state.get("co")
    if cur in opts:
        st.session_state[wk] = cur
    elif st.session_state.get(wk) not in opts:
        st.session_state[wk] = opts[0]
    where.selectbox(label or T("Doanh nghiệp"), opts, key=wk, on_change=lambda: co_set(st.session_state[wk]),
                    format_func=lambda c: f"{c} · {ctx.NAME[c]}")
    return st.session_state[wk]


def co_table_cb(key: str, ids: list):
    """Callback khi bấm ô chọn đầu dòng của bảng: ghi doanh nghiệp của dòng đó vào «co».
    Dùng callback (chỉ chạy khi người dùng bấm) để lựa chọn cũ của bảng không ghi đè lựa chọn mới ở ô chọn."""
    def cb():
        rows = st.session_state[key].selection.rows
        if rows:
            co_set(ids[rows[0]])
    return cb


def co_highlight(df: pd.DataFrame, col: str | None = None):
    """Tô đậm dòng của doanh nghiệp đang chọn trong bảng."""
    cur = st.session_state.get("co")
    col = col or T("DN")
    return lambda rw: ([f"background-color:{P['cobalt-soft']};font-weight:700"] * len(rw) if rw[col] == cur else [""] * len(rw))


def is_local() -> bool:
    """Chạy trên máy (127.0.0.1/localhost) thì cho nhập đường dẫn thư mục; khi deploy công khai thì ẩn lựa chọn đó
    để người xem không trỏ app vào thư mục tùy ý trên máy chủ (có thể mở lại bằng FINREPORT_ALLOW_PATH=1)."""
    if os.environ.get("FINREPORT_ALLOW_PATH") == "1":
        return True
    try:
        host = (st.context.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
    except Exception:
        host = ""
    return host in ("", "127.0.0.1", "localhost", "::1")


def brand_logo_html() -> str:
    """Logo thương hiệu ở thanh bên: đặt tệp app/assets/brand_logo.(svg|png|jpg|webp) để thay khối chữ «F» mặc định."""
    import base64
    mime = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    for ext, mt in mime.items():
        f = ASSETS / f"brand_logo{ext}"
        if f.exists():
            return f'<img class="brandlogo" alt="logo" src="data:{mt};base64,{base64.b64encode(f.read_bytes()).decode()}">'
    return '<div class="cube"><span>F</span></div>'


def gaps_notice():
    """Báo rõ doanh nghiệp/năm không phân tích được vì thiếu trong một tệp (thay vì để chúng biến mất khỏi kết quả)."""
    if not ctx.GAPS:
        return
    lines = [f"- **{g['company_id']}** ({e(ctx.NAME.get(g['company_id'], ''))}): "
             + T("thiếu trong `{file}` năm {years}", file=g["file"], years=", ".join(str(y) for y in g["years"])) for g in ctx.GAPS]
    st.warning(T("Một số doanh nghiệp/năm **không được phân tích** vì bộ dữ liệu thiếu dữ liệu. Hệ thống không tự điền số; "
                 "các dòng này không có trong bảng xếp hạng và tệp xuất:") + "\n\n" + "\n".join(lines))


def footer():
    st.markdown('<div class="disc">' + T("Cảnh báo chỉ là tín hiệu hỗ trợ phân tích, không phải kết luận kiểm toán, gian lận hay "
                                         "khuyến nghị đầu tư. Doanh nghiệp và số liệu là dữ liệu giả lập.")
                + (' Engine: FinReport-RuleEngine-v1.0 · QA: FinReport-QA-RuleParser-v1.0 · ' + T("Giao diện v3 Cobalt Pulse.")
                   if tech() else '') + '</div>', unsafe_allow_html=True)


def line_fig(title, years, series, threshold=None, unit="", highlight=None, cap=None):
    fig = go.Figure()
    if highlight is not None and highlight in years:
        fig.add_vrect(x0=highlight - 0.4, x1=highlight + 0.4, fillcolor="rgba(20,86,240,0.10)", line_width=0, layer="below")
    for i, (name, vals, color, dash, width) in enumerate(series):
        vals = [None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v) for v in vals]
        shown = [min(v, cap) if (cap is not None and v is not None) else v for v in vals]
        text = [f"{C.vn(v, 2)}{unit}" if (cap is not None and v is not None and v > cap) else "" for v in vals]
        fig.add_trace(go.Scatter(x=years, y=shown, name=name, mode="lines+markers+text" if any(text) else "lines+markers",
                                 text=text, textposition="top center", line=dict(color=color, dash=dash, width=width),
                                 marker=dict(size=9 if i == 0 else 7, color=color, line=dict(color=P["white"], width=2)),
                                 fill="tozeroy" if i == 0 else None, fillcolor=rgba(color, 0.08) if i == 0 else None,
                                 customdata=[C.vn(v, 2) if v is not None else "N/A" for v in vals],
                                 hovertemplate="%{x}: %{customdata}" + unit + "<extra>" + name + "</extra>",
                                 connectgaps=False))
    if threshold is not None:
        fig.add_hline(y=threshold[0], line=dict(color=P["danger-line"], dash="dot", width=1.5),
                      annotation_text=threshold[1], annotation_position="bottom right")
    glassfig(fig, 300, title)
    fig.update_xaxes(tickmode="array", tickvals=years)
    fig.update_yaxes(tickformat=",.4~f")
    return fig


def risk_space_3d(cur: pd.DataFrame) -> go.Figure:
    """Không gian rủi ro 3D: Nợ vay/TTS × CFO/Doanh thu × risk_score; kích thước theo doanh thu, màu theo mức cảnh báo."""
    fig = go.Figure()
    d = cur.dropna(subset=["debt_to_assets_pct", "cfo_margin_pct", "risk_score"])
    rmax = float(np.sqrt(d.revenue_vnd_mn.clip(lower=0)).max() or 1.0) if len(d) else 1.0
    # cột đổ bóng xuống đáy: tạo cảm giác chiều sâu, dễ đọc độ cao risk_score
    xs, ys, zs = [], [], []
    for x, y, z in zip(d.debt_to_assets_pct, d.cfo_margin_pct, d.risk_score):
        xs += [x, x, None]; ys += [y, y, None]; zs += [0, z, None]
    fig.add_trace(go.Scatter3d(x=xs, y=ys, z=zs, mode="lines", line=dict(color="rgba(20,86,240,0.28)", width=3),
                               hoverinfo="skip", showlegend=False))
    for sev in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]:
        s = d[d.predicted_severity == sev]
        if s.empty:
            continue
        size = np.clip(np.sqrt(s.revenue_vnd_mn.clip(lower=0)) / rmax * 26, 8, 26)
        fig.add_trace(go.Scatter3d(
            x=s.debt_to_assets_pct, y=s.cfo_margin_pct, z=s.risk_score, mode="markers+text", name=sev,
            text=s.company_id, textposition="top center", textfont=dict(size=11, color=INK),
            marker=dict(size=size, color=SEV_3D[sev], opacity=0.92, line=dict(color=P["white"], width=1.5)),
            customdata=np.stack([s.company_id.map(ctx.NAME), s.predicted_primary_scenario.map(C.scen_vi),
                                 [C.vn(v) for v in s.revenue_vnd_mn]], axis=-1),
            hovertemplate="<b>%{text}</b> · %{customdata[0]}<br>" + T("Nợ vay/TTS") + " %{x:.1f}% · " + T("CFO/DT") + " %{y:.1f}%<br>"
                          + T("Điểm rủi ro") + " %{z:.2f} · %{customdata[1]}<br>" + T("Doanh thu") + " %{customdata[2]} "
                          + T("tr") + "<extra>" + sev + "</extra>"))
    ax = dict(backgroundcolor="rgba(255,255,255,0.35)", gridcolor="rgba(15,23,42,0.10)", showbackground=True,
              zerolinecolor="rgba(15,23,42,0.25)", color=MUTED)
    fig.update_layout(scene=dict(xaxis=dict(title=T("Nợ vay / TTS (%)"), **ax), yaxis=dict(title=T("CFO / Doanh thu (%)"), **ax),
                                 zaxis=dict(title=T("Điểm rủi ro"), range=[0, 1], **ax),
                                 camera=dict(eye=dict(x=1.55, y=-1.55, z=0.85)), aspectmode="cube"),
                      height=520, margin=dict(l=0, r=0, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)", font=FONT,
                      legend=dict(orientation="h", y=1.02, x=0, bgcolor="rgba(0,0,0,0)", title=dict(text=T("Mức") + " ")),
                      hoverlabel=dict(bgcolor="rgba(15,23,42,0.92)", font=dict(color="#F8FAFC", family=FONT["family"])))
    return fig


# ======================================================================================
# 5. What-if
# ======================================================================================
def whatif_surface(r, w, dso_t, dio_t, hi_d, hi_i) -> go.Figure:
    """Mặt cong 3D: FCF sau điều chỉnh theo mọi cặp (DSO mục tiêu, DIO mục tiêu); xanh = tốt hơn gốc, đỏ = kém hơn."""
    dg, ig = np.linspace(0, hi_d, 36), np.linspace(0, hi_i, 36)
    DD, II = np.meshgrid(dg, ig)
    Z = (w["fcf0"] + (r.accounts_receivable_vnd_mn - DD * r.revenue_vnd_mn / 365)
         + (r.inventory_vnd_mn - II * r.cost_of_goods_sold_vnd_mn / 365))
    span = float(max(abs(Z.max() - w["fcf0"]), abs(Z.min() - w["fcf0"]), 1.0))
    fig = go.Figure(go.Surface(
        x=dg, y=ig, z=Z, cmin=w["fcf0"] - span, cmax=w["fcf0"] + span, showscale=False, opacity=0.93,
        colorscale=[[0, C.SEV["CRITICAL"]["mark"]], [0.45, "#FECDCA"], [0.5, P["slate-bg"]], [0.55, "#A6F4C5"], [1, P["success"]]],
        contours=dict(z=dict(show=True, usecolormap=True, project_z=True, width=1)),
        lighting=dict(ambient=0.65, diffuse=0.7, specular=0.25, roughness=0.6),
        hovertemplate=T("DSO %{x:.1f} ngày · DIO %{y:.1f} ngày<br>FCF %{z:,.0f} tr") + "<extra></extra>"))
    fig.add_trace(go.Scatter3d(x=[w["dso0"]], y=[w["dio0"]], z=[w["fcf0"]], mode="markers+text", text=[T("Gốc")],
                               textposition="top center", marker=dict(size=7, color=P["white"], line=dict(color=INK, width=3)),
                               hovertemplate=T("Gốc") + "<br>FCF %{z:,.0f} " + T("tr") + "<extra></extra>", showlegend=False))
    fig.add_trace(go.Scatter3d(x=[dso_t], y=[dio_t], z=[w["fcf1"]], mode="markers+text", text=[T("Mục tiêu")],
                               textposition="top center", marker=dict(size=9, color=COBALT, symbol="diamond",
                                                                      line=dict(color=P["white"], width=2)),
                               hovertemplate=T("Mục tiêu") + "<br>FCF %{z:,.0f} " + T("tr") + "<extra></extra>", showlegend=False))
    ax = dict(backgroundcolor="rgba(255,255,255,0.35)", gridcolor="rgba(15,23,42,0.10)", showbackground=True, color=MUTED)
    fig.update_layout(scene=dict(xaxis=dict(title=T("DSO mục tiêu (ngày)"), **ax), yaxis=dict(title=T("DIO mục tiêu (ngày)"), **ax),
                                 zaxis=dict(title=T("FCF (triệu VND)"), tickformat=",.0f", **ax),
                                 aspectmode="manual", aspectratio=dict(x=1.15, y=1.15, z=0.85),
                                 # nhìn vuông góc với hướng dốc (FCF giảm khi DSO, DIO tăng) để thấy rõ độ nghiêng
                                 camera=dict(eye=dict(x=1.75, y=-1.45, z=0.75))),
                      height=460, margin=dict(l=0, r=0, t=6, b=0), paper_bgcolor="rgba(0,0,0,0)", font=FONT,
                      separators=num_sep(), hoverlabel=dict(bgcolor="rgba(15,23,42,0.92)", font=dict(color="#F8FAFC")))
    return fig


# ======================================================================================
# 6. Kiểm chứng: đổi ngưỡng / sửa số liệu đầu vào
# ======================================================================================
def grid_opts(lo, hi, stp, extra=(), nd=6):
    """Danh sách giá trị cho select_slider (thay st.slider để số hiện dấu phẩy thập phân kiểu Việt Nam).
    extra: các giá trị phải có mặt (giá trị gốc, hiện tại, trung vị) để nút đặt nhanh không làm lỗi."""
    n = int(round((hi - lo) / stp))
    vals = {round(lo + i * stp, nd) for i in range(n + 1)}
    vals |= {round(float(x), nd) for x in extra if x is not None and pd.notna(x)}
    return sorted(vals)


def th_label(lab: str) -> str:
    """Tên ngưỡng ở bản gọn: bỏ mã luật «S3 ·» đầu nhãn, đổi risk_score thành điểm rủi ro."""
    lab = T(lab)
    if tech():
        return lab
    return re.sub(r"^S\d+\s*·\s*", "", lab).replace("risk_score", T("điểm rủi ro"))
