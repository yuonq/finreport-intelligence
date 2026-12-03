"""Màn hình What-if vốn lưu động."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core as C
import ctx
from ctx import no_row, row
from i18n import T
from ui.components import co_select, glass, glassfig, grid_opts, hero, show, tech, whatif_surface
from ui.theme import COBALT, P


def page_whatif():
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    with c2:
        cid = co_select(st, "wi")
        st.caption(T("Năm {y}", y=ctx.Y))
    with c1:
        hero(T("What-if vốn lưu động"), T("Giải phóng tiền từ phải thu và tồn kho"))
    r = row(cid, ctx.Y)
    if r is None:
        no_row(cid, ctx.Y)
        return
    if not C.whatif_ok(r):
        st.warning(T("{cid} năm {y} có doanh thu hoặc giá vốn không dương nên DSO/DIO không xác định; what-if không áp dụng.", cid=cid, y=ctx.Y))
        return
    base = C.whatif(r, r.dso_end_days, r.dio_end_days)
    dso0, dio0 = base["dso0"], base["dio0"]
    mdso, mdio = r.dso_end_days_peer_med, r.dio_end_days_peer_med
    mdso = dso0 if pd.isna(mdso) else mdso
    mdio = dio0 if pd.isna(mdio) else mdio
    kd, ki = f"wdso_{cid}_{ctx.Y}", f"wdio_{cid}_{ctx.Y}"
    st.session_state.setdefault(kd, float(round(min(dso0, mdso), 1)))
    st.session_state.setdefault(ki, float(round(min(dio0, mdio), 1)))
    hi_d = float(max(np.ceil(max(dso0, mdso) * 1.5 / 10) * 10, 10.0))
    hi_i = float(max(np.ceil(max(dio0, mdio) * 1.5 / 10) * 10, 10.0))

    def set_to(d, i):
        st.session_state[kd], st.session_state[ki] = float(round(d, 1)), float(round(i, 1))

    left, right = st.columns([2, 3], gap="medium")
    with left, glass("wi_param"):
        st.subheader(T("Tham số") + f" · {cid} · {ctx.Y}")
        # select_slider thay st.slider: hiện số kiểu Việt Nam (56,0 thay vì 56.0); giữ các giá trị gốc và trung vị trong danh sách
        st.select_slider(T("Số ngày thu tiền khách hàng mục tiêu (DSO) · Hiện tại {cur}, trung vị ngành {med}", cur=C.vn(dso0, 1), med=C.vn(mdso, 1)),
                         options=grid_opts(0.0, hi_d, 0.5, [round(dso0, 1), round(mdso, 1), st.session_state[kd]], nd=1),
                         key=kd, format_func=lambda v: C.vn(v, 1))
        st.select_slider(T("Số ngày tồn kho cuối kỳ mục tiêu · Hiện tại {cur}, trung vị ngành {med}", cur=C.vn(dio0, 1), med=C.vn(mdio, 1)),
                         options=grid_opts(0.0, hi_i, 0.5, [round(dio0, 1), round(mdio, 1), st.session_state[ki]], nd=1),
                         key=ki, format_func=lambda v: C.vn(v, 1))
        b1, b2 = st.columns([3, 2])   # nút dài hơn được cột rộng hơn để không bị cắt chữ
        b1.button(T("Về trung vị ngành"), on_click=set_to, args=(mdso, mdio), width="stretch", icon=":material/align_vertical_center:",
                  help=T("Đặt cả hai mục tiêu bằng trung vị ngành"))
        b2.button(T("Hiện tại"), on_click=set_to, args=(dso0, dio0), width="stretch", icon=":material/restart_alt:",
                  help=T("Trả hai thanh trượt về số hiện tại của doanh nghiệp"))
        if tech():
            st.markdown(
                '<div class="small" style="margin-bottom:10px">'
                + T("Doanh thu {rev} · Giá vốn {cogs} (giữ nguyên)", rev=C.vn(r.revenue_vnd_mn), cogs=C.vn(r.cost_of_goods_sold_vnd_mn))
                + "<br>" + T("Phải thu cuối kỳ {ar} · Tồn kho cuối kỳ {inv}", ar=C.vn(r.accounts_receivable_vnd_mn), inv=C.vn(r.inventory_vnd_mn))
                + "<br>" + T("FCF gốc") + f" {C.vn(r.free_cash_flow_vnd_mn)} = CFO {C.vn(r.net_cash_from_operating_activities_vnd_mn)} "
                f'+ CAPEX {C.vn(r.capital_expenditure_vnd_mn)}</div>', unsafe_allow_html=True)
    dso_t, dio_t = st.session_state[kd], st.session_state[ki]
    w = C.whatif(r, dso_t, dio_t)
    with right, glass("wi_res"):
        st.subheader(T("Kết quả (triệu VND)"))
        m = st.columns(3)
        m[0].metric(T("Từ phải thu"), C.vn(w["rel_ar"], 0, True), help=T("Tiền giải phóng khi giảm phải thu về mục tiêu"))
        m[1].metric(T("Từ tồn kho"), C.vn(w["rel_inv"], 0, True), help=T("Tiền giải phóng khi giảm tồn kho về mục tiêu"))
        m[2].metric(T("FCF mới"), C.vn(w["fcf1"]), C.vn(w["fcf1"] - w["fcf0"], 0, True),
                    help=T("Dòng tiền tự do sau điều chỉnh; số nhỏ bên dưới là chênh lệch so với hiện tại"))
        wf = go.Figure(go.Waterfall(
            x=[T("FCF gốc"), T("Phải thu"), T("Tồn kho"), "FCF what-if"], measure=["absolute", "relative", "relative", "total"],
            y=[w["fcf0"], w["rel_ar"], w["rel_inv"], 0], text=[C.vn(v) for v in [w["fcf0"], w["rel_ar"], w["rel_inv"], w["fcf1"]]],
            textposition="outside", connector=dict(line=dict(color=P["disabled"], dash="dot")),
            increasing=dict(marker=dict(color=P["success-bright"])), decreasing=dict(marker=dict(color=P["danger-line"])),
            totals=dict(marker=dict(color=COBALT))))
        glassfig(wf, 300)
        wf.update_yaxes(tickformat=",.0f")
        show(wf)
    st.write("")
    a, b = st.columns([3, 2], gap="medium")
    with a, glass("wi_3d"):
        st.subheader(T("Mặt cong FCF 3D"))
        if tech():
            st.caption(T("Mỗi điểm trên mặt là FCF của năm nếu đạt cặp (DSO, DIO) mục tiêu đó. Xanh: tốt hơn gốc; đỏ: vốn bị giam thêm. "
                         "Điểm trắng là hiện trạng, hình thoi xanh là mục tiêu đang chọn. Kéo để xoay."))
        else:
            st.caption(T("Xanh: có thêm tiền · Đỏ: tiền bị giam thêm · Điểm trắng: hiện tại · Hình thoi: mục tiêu · Kéo để xoay."))
        show(whatif_surface(r, w, dso_t, dio_t, hi_d, hi_i))
    with b, glass("wi_calc"):
        st.subheader(T("Cách tính"))
        calc = st.container() if tech() else st.expander(T("Xem từng bước tính"), icon=":material/calculate:")
        calc.code(
            T("Phải thu mục tiêu") + f" = {C.vn(dso_t, 1)} × {C.vn(r.revenue_vnd_mn)} ÷ 365 = {C.vn(w['ar1'])}\n"
            + T("Giải phóng phải thu") + f" = {C.vn(w['ar0'])} − {C.vn(w['ar1'])} = {C.vn(w['rel_ar'], 0, True)}\n"
            + T("Tồn kho mục tiêu") + f" = {C.vn(dio_t, 1)} × {C.vn(r.cost_of_goods_sold_vnd_mn)} ÷ 365 = {C.vn(w['inv1'])}\n"
            + T("Giải phóng tồn kho") + f" = {C.vn(w['inv0'])} − {C.vn(w['inv1'])} = {C.vn(w['rel_inv'], 0, True)}\n"
            + f"CFO = {C.vn(w['cfo0'])} → {C.vn(w['cfo1'])}\nFCF = {C.vn(w['fcf0'])} → {C.vn(w['fcf1'])}", language=None,
            wrap_lines=True)
        if tech():
            st.caption(T("Giả định: doanh thu, giá vốn, CAPEX không đổi; chỉ số dư phải thu và tồn kho cuối kỳ thay đổi. Đây là tác động "
                         "một lần lên dòng tiền của năm, không phải FCF lặp lại hằng năm. Số âm nghĩa là vốn bị giam thêm. "
                         "Kết quả giả lập chỉ hỗ trợ phân tích, không phải khuyến nghị."))
        else:
            st.caption(T("Giả định: doanh thu, giá vốn, đầu tư giữ nguyên · Tác động một lần trong năm."))
