"""Màn hình Trang chủ."""
from __future__ import annotations

import streamlit as st

import core as C
import ctx
from i18n import T, lang
from ui.components import e, go_to, open_chat


# ======================================================================================
# 0. Trang chủ: giới thiệu sản phẩm (motion bằng CSS/SVG; số liệu lấy từ engine trên bộ dữ liệu đang chọn)
# ======================================================================================
def _count(val: float, dec: int = 0, suf: str = "") -> str:
    """Số đếm lên (FX_JS chạy hiệu ứng); chữ trong thẻ đã là giá trị cuối, nên không có JS vẫn hiện đúng."""
    return (f'<span class="fr-count" data-to="{val}" data-dec="{dec}" data-suf="{e(suf)}" data-lang="{lang()}">'
            f'{C.vn(val, dec)}{e(suf)}</span>')


_FLOW_SVG = """<svg viewBox="0 0 520 340" role="img" aria-label="Calculate, Verify, Explain">
<defs>
 <linearGradient id="frg" x1="0" x2="1"><stop offset="0" style="stop-color:var(--cobalt)"/><stop offset=".55" style="stop-color:var(--teal)"/>
  <stop offset="1" style="stop-color:var(--gold)"/></linearGradient>
 <radialGradient id="frn1" cx=".35" cy=".3"><stop offset="0" stop-color="#8DB7FF"/><stop offset=".6" style="stop-color:var(--cobalt)"/>
  <stop offset="1" style="stop-color:var(--navy)"/></radialGradient>
 <radialGradient id="frn2" cx=".35" cy=".3"><stop offset="0" stop-color="#7FE3D6"/><stop offset=".6" style="stop-color:var(--teal)"/>
  <stop offset="1" style="stop-color:var(--teal-text)"/></radialGradient>
 <radialGradient id="frn3" cx=".35" cy=".3"><stop offset="0" stop-color="#FFE3A3"/><stop offset=".6" style="stop-color:var(--gold)"/>
  <stop offset="1" style="stop-color:var(--amber)"/></radialGradient>
 <filter id="frs" x="-50%" y="-50%" width="200%" height="200%"><feDropShadow dx="0" dy="10" stdDeviation="9" style="flood-color:var(--navy)" flood-opacity=".28"/></filter>
</defs>
<path id="frp" class="rail" d="M80,236 C150,236 178,96 260,96 S372,236 440,236"/>
<path class="pulse" d="M80,236 C150,236 178,96 260,96 S372,236 440,236"/>
<circle r="5" style="fill:var(--cobalt)"><animateMotion dur="3s" repeatCount="indefinite" rotate="auto"><mpath href="#frp"/></animateMotion></circle>
<circle r="4" style="fill:var(--teal)"><animateMotion dur="3s" begin="1s" repeatCount="indefinite"><mpath href="#frp"/></animateMotion></circle>
<circle r="3.5" style="fill:var(--gold)"><animateMotion dur="3s" begin="2s" repeatCount="indefinite"><mpath href="#frp"/></animateMotion></circle>
<g filter="url(#frs)">
 <circle class="halo n1" cx="80" cy="236" r="40" fill="none" style="stroke:var(--cobalt)" stroke-width="2"/>
 <circle class="node n1" cx="80" cy="236" r="38" fill="url(#frn1)"/>
 <circle class="halo n2" cx="260" cy="96" r="40" fill="none" style="stroke:var(--teal)" stroke-width="2"/>
 <circle class="node n2" cx="260" cy="96" r="38" fill="url(#frn2)"/>
 <circle class="halo n3" cx="440" cy="236" r="40" fill="none" style="stroke:var(--gold)" stroke-width="2"/>
 <circle class="node n3" cx="440" cy="236" r="38" fill="url(#frn3)"/>
</g>
<path class="tick n1" d="M66,237 l9,9 l18,-19"/>
<path class="tick n2" d="M246,97 l9,9 l18,-19"/>
<path class="tick n3" d="M426,237 l9,9 l18,-19"/>
<text class="lbl" x="80" y="302" text-anchor="middle">CALCULATE</text>
<text class="cap" x="80" y="322" text-anchor="middle">{cap1}</text>
<text class="lbl" x="260" y="30" text-anchor="middle">VERIFY</text>
<text class="cap" x="260" y="50" text-anchor="middle">{cap2}</text>
<text class="lbl" x="440" y="302" text-anchor="middle">EXPLAIN</text>
<text class="cap" x="440" y="322" text-anchor="middle">{cap3}</text>
</svg>"""

_ICO = {"alert": '<svg viewBox="0 0 24 24"><path d="M12 3 2 20h20L12 3z"/><path d="M12 10v4"/><path d="M12 17.5v.01"/></svg>',
        "check": '<svg viewBox="0 0 24 24"><path d="M12 2 4 5v6c0 5 3.4 9.3 8 11 4.6-1.7 8-6 8-11V5l-8-3z"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>',
        "tune": '<svg viewBox="0 0 24 24"><path d="M4 7h10"/><path d="M18 7h2"/><circle cx="16" cy="7" r="2"/><path d="M4 17h4"/>'
                '<path d="M12 17h8"/><circle cx="10" cy="17" r="2"/></svg>'}


_SICO = {"org": '<svg viewBox="0 0 24 24"><path d="M3 21h18"/><path d="M5 21V7l7-4 7 4v14"/><path d="M9 21v-6h6v6"/></svg>',
         "doc": '<svg viewBox="0 0 24 24"><path d="M14 3H6v18h12V7l-4-4z"/><path d="M14 3v4h4"/><path d="M9 13h6M9 17h4"/></svg>',
         "calc": '<svg viewBox="0 0 24 24"><path d="m5 12 4 4 10-10"/></svg>',
         "link": '<svg viewBox="0 0 24 24"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/>'
                 '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>',
         "bolt": '<svg viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7l1-8z"/></svg>'}


def page_home():
    cs, tr = ctx.D["calc"], ctx.D["trace"]
    top = ctx.FULL[ctx.FULL.fiscal_year == ctx.YEARS[-1]].sort_values("priority_rank").iloc[0]
    title = "".join(
        '<span class="w">' + "".join(f'<span class="ch" style="animation-delay:{(wi * 10 + i) * 0.035 + 0.25:.3f}s,'
                                     f'{1.8 + i * 0.05:.2f}s">{e(c)}</span>' for i, c in enumerate(w)) + '</span> '
        for wi, w in enumerate(["FinReport", "Intelligence"]))
    # nhãn ngắn, một dòng (ô hẹp); số lấy từ engine trên bộ dữ liệu đang mở
    stats = [("org", _count(len(ctx.COS)), T("Doanh nghiệp được phân tích")),
             ("doc", _count(len(ctx.OUT)), T("Báo cáo phân tích")),
             (("calc", _count(cs["match_template"], 0, f"/{cs['cells_template']}"), T("Chỉ tiêu khớp mẫu")) if cs
              else ("calc", _count(len(C.SIGNALS)), T("Tín hiệu"))),
             ("link", _count(tr["resolvable"], 0, f"/{tr['cells']}"), T("Bằng chứng truy vết")),
             ("bolt", _count(round(ctx.D["pipeline_ms"] / 1000, 2), 2, " s"), T("Thời gian chạy"))]
    feats = [("alert", T("Cảnh báo sớm, có lý do"),
              T("{n} tín hiệu, 4 mức cảnh báo và thứ tự ưu tiên. Mỗi cảnh báo kèm lý do bằng con số so với trung vị ngành.",
                n=len(C.SIGNALS))),
             ("check", T("Kiểm chứng được từng con số"),
              T("Chỉ tiêu được tính lại độc lập để đối chiếu; số trong nhận xét phải khớp số đã tính; bằng chứng trỏ về ô dữ liệu gốc.")),
             ("tune", T("Thử tình huống ngay trên màn hình"),
              T("What-if vốn lưu động, đổi ngưỡng cảnh báo, sửa hoặc xóa số liệu rồi chạy lại engine và so với kết quả gốc."))]
    flow = (_FLOW_SVG.replace("{cap1}", e(T("Tính chỉ tiêu từ 4 báo cáo"))).replace("{cap2}", e(T("Tính lại độc lập để đối chiếu")))
            .replace("{cap3}", e(T("Giải thích, số phải khớp"))))
    st.markdown(
        '<div class="home fr-page-home"><div class="home-hero"><div>'
        '<div class="home-kicker"><i></i>Calculate · Verify · Explain</div>'
        f'<div class="home-title">{title}</div>'
        '<div class="home-sub">' + T("Phân tích và cảnh báo sức khỏe tài chính doanh nghiệp theo quy trình "
                                     "<b>Calculate → Verify → Explain</b>: số do engine tính từ báo cáo tài chính, được tính lại để đối chiếu, "
                                     "rồi mới giải thích bằng tiếng Việt.") + '</div>'
        '<div class="home-badges">'
        f'<span>{T("Engine chạy offline")}</span><span>{T("{n} tín hiệu · 4 mức cảnh báo", n=len(C.SIGNALS))}</span>'
        f'<span>{T("Mỗi cảnh báo trỏ về ô dữ liệu gốc")}</span><span>{T("Dữ liệu giả lập")}</span></div>'
        f'</div><div class="flow">{flow}</div></div>'
        '<div class="home-stats">' + "".join(f'<div class="hstat" title="{e(k)}"><div class="i">{_SICO[i]}</div>'
                                             f'<div class="v">{v}</div><div class="k">{e(k)}</div></div>'
                                             for i, v, k in stats) + '</div>'
        '<div class="home-feats">' + "".join(f'<div class="feat"><div class="ico">{_ICO[i]}</div><h4>{e(h)}</h4><p>{e(p)}</p></div>'
                                             for i, h, p in feats) + '</div></div>', unsafe_allow_html=True)
    with st.container(key="home_cta"):
        b1, b2, b3 = st.columns(3)
        b1.button(T("Vào Tổng quan ngành"), on_click=go_to, args=("Tổng quan ngành",), type="primary", width="stretch",
                  icon=":material/arrow_forward:")
        b2.button(T("Xem hồ sơ {cid} (ưu tiên số 1)", cid=top.company_id), on_click=go_to, args=("Hồ sơ doanh nghiệp",),
                  kwargs={"co": top.company_id}, width="stretch", icon=":material/domain:")
        b3.button(T("Hỏi trợ lý"), on_click=open_chat, width="stretch", icon=":material/forum:")
