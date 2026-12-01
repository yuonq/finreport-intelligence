"""Màn hình Tổng quan ngành."""
from __future__ import annotations

import streamlit as st

import core as C
import ctx
from ui.components import chip, co_highlight, co_select, co_table_cb, e, gaps_notice, glass, go_to, health, hero, risk_space_3d, show, stat3d, tcap, tech
from ui.theme import COBALT, HEALTHS, P, SEV_GRAD, SEV_STYLE


# ======================================================================================
# 1. Tổng quan ngành
# ======================================================================================
def page_overview():
    cur = ctx.FULL[ctx.FULL.fiscal_year == ctx.Y].sort_values("priority_rank")
    hero(f"Tổng quan ngành · {ctx.Y}", "Sức khỏe tài chính ngành",
         f"{len(ctx.COS)} doanh nghiệp · {ctx.YEARS[0]}–{ctx.YEARS[-1]}")
    gaps_notice()
    cols = st.columns(5)
    for col, h in zip(cols, HEALTHS):
        ids = cur[cur.predicted_overall_health == h].company_id.tolist()
        col.markdown(stat3d(f"{h} · {C.HEALTH_VI[h]}" if tech() else C.HEALTH_VI[h], len(ids), " · ".join(ids) or "—",
                            C.HEALTH_COLOR[h]), unsafe_allow_html=True)
    n_alert = int((cur.predicted_severity.map(C.SEV_N) >= 1).sum())
    cols[4].markdown(stat3d("Cảnh báo ≥ MEDIUM" if tech() else "Có cảnh báo", f"{n_alert}/{len(cur)}",
                            f"CRITICAL {int((cur.predicted_severity == 'CRITICAL').sum())} · "
                            f"HIGH {int((cur.predicted_severity == 'HIGH').sum())}", COBALT), unsafe_allow_html=True)
    st.write("")

    left, right = st.columns([3, 2], gap="medium")
    with left, glass("ov_heat"):
        st.subheader("Bản đồ mức cảnh báo")
        hm = ctx.FULL.pivot(index="company_id", columns="fiscal_year", values="predicted_severity").reindex(cur.company_id)
        hlth = cur.set_index("company_id").predicted_overall_health
        th = "".join(f'<th class="{"cur" if y == ctx.Y else ""}">{y}</th>' for y in hm.columns)
        body = ""
        for cid, rr in hm.iterrows():
            cells = ""
            for y, v in rr.items():
                bg, fg = SEV_GRAD.get(v, (P["slate-line"], P["text-2"]))
                cells += (f'<td class="cell{" cur" if y == ctx.Y else ""}" style="background:{bg};color:{fg}">'
                          f'{e(v) if isinstance(v, str) else "—"}</td>')
            body += (f'<tr><td class="name" title="{e(ctx.NAME[cid])}"><b>{e(cid)}</b> '
                     f'<span class="small">{e(ctx.NAME[cid].replace(" JSC", ""))}</span></td>'
                     f'{cells}' + (f'<td class="h">{health(hlth.get(cid, ""))}</td>' if tech() else '') + '</tr>')
        # bản gọn bỏ cột Sức khỏe cho vừa khung: thông tin này đã có ở 4 thẻ phía trên
        st.markdown(f'<div class="hmwrap"><table class="hm"><thead><tr><th class="l">Doanh nghiệp</th>{th}'
                    + (f'<th class="l">Sức khỏe {ctx.Y}</th>' if tech() else '') +
                    f'</tr></thead><tbody>{body}</tbody></table></div>', unsafe_allow_html=True)
        st.markdown(" ".join(chip(s) for s in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]) +
                    f'<span class="small"> · xếp theo thứ tự ưu tiên năm {ctx.Y}</span>', unsafe_allow_html=True)
    with right, glass("ov_prio"):
        st.subheader(f"Ưu tiên xem xét {ctx.Y}")
        pr = cur[["priority_rank", "predicted_severity", "company_id", "predicted_primary_scenario", "risk_score"]].rename(
            columns={"priority_rank": "Hạng", "predicted_severity": "Mức", "company_id": "DN",
                     "predicted_primary_scenario": "Kịch bản"})
        if not tech():   # bản gọn: kịch bản tiếng Việt, bỏ cột điểm cho vừa khung (điểm vẫn có ở Trung tâm cảnh báo)
            pr["Kịch bản"] = pr["Kịch bản"].map(C.scen_vi)
            pr = pr.drop(columns=["risk_score", "Hạng"])   # bảng đã xếp theo hạng ưu tiên
        # Luôn có ô chọn + 2 nút (không phụ thuộc ô vuông đầu dòng, vốn khó thấy với người mới)
        ids = pr.DN.tolist()
        c = co_select(st, "ov", ids, label="Chọn doanh nghiệp để xem tiếp")
        b1, b2 = st.columns(2)
        b1.button(f"Mở hồ sơ {c}", on_click=go_to, args=("Hồ sơ doanh nghiệp",), kwargs={"co": c},
                  width="stretch", icon=":material/domain:")
        b2.button(f"Xem cảnh báo {c}", on_click=go_to, args=("Trung tâm cảnh báo",),
                  kwargs={"co": c, "amin": "Tất cả"}, type="primary", width="stretch",
                  icon=":material/notifications_active:")
        k_sel = f"ov_sel_{ctx.Y}_{c}"   # khóa đổi theo doanh nghiệp để bảng không giữ dấu chọn cũ
        st.dataframe(pr.style.apply(co_highlight(pr), axis=1).map(SEV_STYLE, subset=["Mức"]), hide_index=True,
                     width="stretch", on_select=co_table_cb(k_sel, ids), selection_mode="single-row", key=k_sel,
                     height=36 * len(pr) + 40,
                     column_config={"Hạng": st.column_config.NumberColumn(width=45),
                                    "Mức": st.column_config.TextColumn(width=78),
                                    "DN": st.column_config.TextColumn(width=50),
                                    "Kịch bản": st.column_config.TextColumn(width="large" if tech() else "medium"),
                                    "risk_score": st.column_config.ProgressColumn("Điểm rủi ro", min_value=0.0, max_value=1.0,
                                                                                  format="%.2f", width=90)})
        tcap("Chọn ở ô phía trên, hoặc bấm ô vuông đầu một dòng trong bảng.")

    st.write("")
    with glass("ov_3d"):
        st.subheader(f"Không gian rủi ro 3D · {ctx.Y}")
        if tech():
            st.caption("Mỗi khối cầu là một doanh nghiệp: trục ngang là đòn bẩy (Nợ vay/TTS) và chất lượng dòng tiền "
                       "(CFO/Doanh thu), trục đứng là risk_score của engine; cầu càng lớn doanh thu càng cao. "
                       "Kéo để xoay, cuộn để phóng to, rê chuột để xem số.")
        else:
            st.caption("Càng lên cao càng rủi ro · Cầu càng lớn doanh thu càng lớn · Kéo để xoay.")
        show(risk_space_3d(cur))
