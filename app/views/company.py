"""Màn hình Hồ sơ doanh nghiệp và truy vết công thức."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core as C
import ctx
from ctx import med, no_row, row
from ui.components import chip, co_select, e, glass, glassfig, go_to, health, hero, line_fig, open_chat, reasons, scen, show, tcap, tech, th_label, tile
from ui.theme import AMBER, COBALT, CYAN, INK, MAIN, P, PEER, SEV_STYLE


# ======================================================================================
# 2. Hồ sơ doanh nghiệp
# ======================================================================================
def page_company():
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    cid = co_select(c2, "co")
    inf = ctx.INFO.loc[cid]
    with c1:
        size_vi = {} if tech() else {"LARGE": "Quy mô lớn", "MEDIUM": "Quy mô vừa", "SMALL": "Quy mô nhỏ"}
        hero("Hồ sơ doanh nghiệp", f"{cid} · {ctx.NAME[cid]}",
             " · ".join(size_vi.get(str(inf[k]), str(inf[k]))
                        for k in ["subindustry", "company_size_band", "headquarters"] if k in inf.index) + f" · Năm {ctx.Y}")
    r = row(cid, ctx.Y)
    if r is None:
        no_row(cid, ctx.Y)
        return
    bullets = reasons(r.alert_reason)   # giữ đủ lý do ở cả hai chế độ: engine xếp theo nhóm chỉ tiêu, không theo mức quan trọng
    st.markdown(
        f'<div class="banner" style="--acc:{C.SEV_COLOR.get(r.predicted_severity, (P["cobalt"],))[0]}">{chip(r.predicted_severity)} '
        f'<b>{scen(r.predicted_primary_scenario)}</b> · {health(r.predicted_overall_health)} '
        f'<span class="small" style="float:right">Điểm rủi ro {C.vn(r.risk_score, 2)} · Hạng ưu tiên {int(r.priority_rank)}/{len(ctx.COS)}'
        + (f' · Confidence {C.vn(r.confidence, 2)}' if tech() else '') +
        '</span><ul class="reasons">' + "".join(f"<li>{e(b)}</li>" for b in bullets) + '</ul></div>',
        unsafe_allow_html=True)
    # thanh hành động ngay dưới khối lý do (trước đây nằm lưng chừng trang)
    x1, x2, x3 = st.columns(3)
    x1.button("Bằng chứng & quyết định", on_click=go_to, args=("Trung tâm cảnh báo",),   # ngắn để không bị cắt ở 1280px
              kwargs={"co": cid, "amin": "Tất cả"}, width="stretch", icon=":material/fact_check:",
              help="Mở Trung tâm cảnh báo: xem ô dữ liệu gốc, chấp nhận hoặc bác bỏ cảnh báo")
    x2.button("Chạy what-if vốn lưu động", on_click=go_to, args=("What-if vốn lưu động",), kwargs={"co": cid},
              type="primary", width="stretch", icon=":material/tune:")
    x3.button(f"Hỏi trợ lý về {cid}", on_click=open_chat, args=(f"{cid} nên làm gì để cải thiện?",),
              width="stretch", icon=":material/forum:", help="Mở khung trò chuyện ở góc phải dưới")

    ni = r.net_income_vnd_mn
    cfo_ni = r.cfo_to_net_income_x
    T = tech()
    t = st.columns(3) + st.columns(3)   # 2 hàng × 3 ô: 6 ô trên một hàng cắt cụt số ở màn hình 1366px
    # Bản gọn: mỗi ô một dòng so sánh ngắn; bật chi tiết kỹ thuật: thêm thành phần công thức và ngưỡng cảnh báo
    g = r.revenue_growth_pct
    t[0].markdown(tile("Doanh thu (triệu VND)", C.vn(r.revenue_vnd_mn),
                       f"Tăng trưởng {ctx.Y}: N/A (không có số {ctx.Y - 1})" if pd.isna(g) else "",
                       None if pd.isna(g) else f"{C.vn(g, 1, True)}% so với {ctx.Y - 1}",
                       None if pd.isna(g) else bool(g >= 0)), unsafe_allow_html=True)
    peer_cfo = ctx.FULL[(ctx.FULL.fiscal_year == ctx.Y) & (ctx.FULL.net_income_vnd_mn > 0)].cfo_to_net_income_x.median()
    if ni <= 0:
        t[1].markdown(tile("CFO / LNST", "N/M", "LNST ≤ 0 nên tỷ số không có nghĩa"), unsafe_allow_html=True)
    else:
        note = (("LNST rất nhỏ nên tỷ số phình lớn · " if cfo_ni > 5 else "")
                + f"Trung vị ngành (DN có lãi) {C.vn(peer_cfo, 2)}×" + (" · Ngưỡng cảnh báo 0,8×" if T else ""))
        t[1].markdown(tile("CFO / LNST", C.vn(cfo_ni, 2) + "×", note), unsafe_allow_html=True)
    t[2].markdown(tile("DSO cuối kỳ", C.vn(r.dso_end_days, 1) + " ngày",
                       f"Trung vị ngành {C.vn(r.dso_end_days_peer_med, 1)} ngày"
                       + (f" · DSO bình quân {'N/A' if pd.isna(r.dso_days) else C.vn(r.dso_days, 1)}" if T else "")),
                  unsafe_allow_html=True)
    t[3].markdown(tile("Free cash flow (triệu VND)", C.vn(r.free_cash_flow_vnd_mn),
                       f"CFO {C.vn(r.net_cash_from_operating_activities_vnd_mn)} + CAPEX {C.vn(r.capital_expenditure_vnd_mn)}"
                       if T else ""),
                  unsafe_allow_html=True)
    t[4].markdown(tile("Biên lợi nhuận gộp", C.vn(r.gross_margin_pct, 1) + "%",
                       f"Trung vị ngành {C.vn(med('gross_margin_pct', ctx.Y), 1)}%"), unsafe_allow_html=True)
    t[5].markdown(tile("Nợ vay / Tổng tài sản", C.vn(r.debt_to_assets_pct, 1) + "%",
                       f"Trung vị ngành {C.vn(med('debt_to_assets_pct', ctx.Y), 1)}%"
                       + (f" · ICR {C.vn(r.interest_coverage_x, 2)}× · Ngưỡng cảnh báo 35%" if T else "")),
                  unsafe_allow_html=True)
    st.write("")

    S = ctx.FULL[ctx.FULL.company_id == cid].sort_values("fiscal_year")
    yrs = S.fiscal_year.tolist()
    # chia phần chi tiết thành tab để trang không phải cuộn 4–5 màn hình
    # Bản gọn: 2 tab (xu hướng, tín hiệu). Bật chi tiết kỹ thuật: thêm bảng 18 chỉ tiêu và truy vết công thức
    tabs = st.tabs([":material/show_chart: Biểu đồ xu hướng", ":material/sensors: Tín hiệu & điểm rủi ro"]
                   + ([":material/table_chart: Bảng 18 chỉ tiêu", ":material/account_tree: Truy vết công thức"] if T else []))
    with tabs[0], glass("co_charts"):
        g1, g2 = st.columns(2)
        show(line_fig("Số ngày thu tiền khách hàng (DSO cuối kỳ)", yrs,
                      [(cid, S.dso_end_days, MAIN, "solid", 3),
                       ("Trung vị ngành", S.dso_end_days_peer_med, PEER, "dash", 2)], highlight=ctx.Y), g1)
        cfo_vals = [v if n > 0 else None for v, n in zip(S.cfo_to_net_income_x, S.net_income_vnd_mn)]
        peer_cfo = [ctx.FULL[(ctx.FULL.fiscal_year == y) & (ctx.FULL.net_income_vnd_mn > 0)].cfo_to_net_income_x.median() for y in yrs]
        show(line_fig("Dòng tiền HĐKD / Lợi nhuận sau thuế (lần)", yrs,
                      [(cid, cfo_vals, MAIN, "solid", 3), ("Trung vị ngành (DN có lãi)", peer_cfo, PEER, "dash", 2)],
                      threshold=(0.8, "Ngưỡng cảnh báo 0,8"), unit="×", highlight=ctx.Y, cap=5), g2)
        if any(v is not None and v > 5 for v in cfo_vals):
            tcap("Giá trị trên 5× được vẽ ở mức 5 và ghi số thật bên cạnh (LNST rất nhỏ so với CFO).", g2)
        miss = [str(yy) for yy, v in zip(yrs, cfo_vals) if v is None]
        if miss:   # luôn hiện: người dùng cần biết vì sao thiếu điểm
            g2.caption(f"Không vẽ năm {', '.join(miss)}: lợi nhuận ≤ 0 nên tỷ số không có ý nghĩa (N/M).")
        g3, g4 = st.columns(2)
        show(line_fig("Biên lợi nhuận gộp (%)", yrs,
                      [(cid, S.gross_margin_pct, MAIN, "solid", 3),
                       ("Trung vị ngành", [med("gross_margin_pct", y) for y in yrs], PEER, "dash", 2)],
                      unit="%", highlight=ctx.Y), g3)
        bar = go.Figure()
        for name, col, color in [("Doanh thu", "revenue_growth_pct", COBALT), ("Phải thu", "accounts_receivable_growth_pct", AMBER),
                                 ("Tồn kho", "inventory_growth_pct", CYAN)]:
            vals = S[col].tolist()
            bar.add_trace(go.Bar(x=yrs, y=vals, name=name, marker=dict(color=color, line=dict(color="rgba(255,255,255,.9)", width=1),
                                                                       cornerradius=6),
                                 text=[C.vn(v, 1) if pd.notna(v) else "" for v in vals], textposition="outside",
                                 hovertemplate="%{x}: %{y:.1f}%<extra>" + name + "</extra>"))
        glassfig(bar, 300, "Tăng trưởng doanh thu, phải thu, tồn kho (%)")
        bar.update_layout(barmode="group", bargap=0.25)
        bar.update_xaxes(tickmode="array", tickvals=yrs)
        show(bar, g4)

    a, b = tabs[1].columns([3, 2], gap="medium")
    on = set(str(r.signals_on).split(";")) - {"", "nan"}
    with a, glass("co_sig"):
        nr = sum(1 for k in on if C.SIGNALS.get(k, ("",))[0] == "risk")
        npos = sum(1 for k in on if C.SIGNALS.get(k, ("",))[0] == "pos")
        st.subheader(f"Tín hiệu năm {ctx.Y}: {nr} rủi ro, {npos} tích cực")
        if not T:   # bản gọn: chỉ các tín hiệu đang bật, dạng thẻ màu; bật chi tiết kỹ thuật để xem đủ 17 tín hiệu và điều kiện
            pills = "".join(
                f'<span class="tag vi" style="background:{P["danger-soft"] if m[0] == "risk" else P["success-soft"]};'
                f'border-color:transparent;color:{INK}">{"▲" if m[0] == "risk" else "✓"} {e(th_label(m[1]))}</span>'
                for k, m in C.SIGNALS.items() if k in on)
            st.markdown(pills or '<span class="small">Không có tín hiệu nào bật.</span>', unsafe_allow_html=True)
            st.caption(f"▲ Rủi ro · ✓ Tích cực · {len(on)}/{len(C.SIGNALS)} tín hiệu đang bật")
        else:
            sig = pd.DataFrame([{"Trạng thái": ("BẬT" if k in on else "Tắt"), "Nhóm": "Rủi ro" if m[0] == "risk" else "Tích cực",
                                 "Tín hiệu": th_label(m[1]), "Điều kiện": m[2]} for k, m in C.SIGNALS.items()])
            sig = sig.sort_values("Trạng thái")

            def sstyle(rw):
                if rw["Trạng thái"] == "BẬT":
                    c = P["danger-soft"] if rw["Nhóm"] == "Rủi ro" else P["success-soft"]
                    return [f"background-color:{c};color:{INK};font-weight:600"] * len(rw)
                return [f"color:{P['disabled']}"] * len(rw)
            st.dataframe(sig.style.apply(sstyle, axis=1), hide_index=True, width="stretch", height=36 * len(sig) + 40,
                         column_config={"Trạng thái": st.column_config.TextColumn("", width=45),
                                        "Nhóm": st.column_config.TextColumn(width=65),
                                        "Tín hiệu": st.column_config.TextColumn(width=185),
                                        "Điều kiện": st.column_config.TextColumn(width="large")})
    with b, glass("co_score"):
        st.subheader("Mức cảnh báo theo năm")
        tl = S[["fiscal_year", "predicted_severity", "predicted_overall_health", "risk_score"]].rename(
            columns={"fiscal_year": "Năm", "predicted_severity": "Mức", "predicted_overall_health": "Sức khỏe",
                     "risk_score": "Điểm"})
        if not tech():
            tl["Sức khỏe"] = tl["Sức khỏe"].map(lambda h: C.HEALTH_VI.get(h, h))
        st.dataframe(tl.style.map(SEV_STYLE, subset=["Mức"]).format({"Điểm": "{:.2f}"}),
                     hide_index=True, width="stretch",
                     column_config={"Năm": st.column_config.NumberColumn(width=48, format="%d"),
                                    "Mức": st.column_config.TextColumn(width=78),
                                    "Điểm": st.column_config.NumberColumn(width=45)})
        st.subheader("Điểm rủi ro theo thành phần")
        sc = go.Figure(go.Bar(x=[r[k] for k, _ in C.SCORES], y=[label for _, label in C.SCORES], orientation="h",
                              marker=dict(color=[C.SEV["CRITICAL"]["mark"] if r[k] > 0.6 else AMBER if r[k] > 0.3 else COBALT for k, _ in C.SCORES],
                                          cornerradius=8, line=dict(color="rgba(255,255,255,.9)", width=1)),
                              text=[C.vn(r[k], 2) for k, _ in C.SCORES], textposition="outside"))
        glassfig(sc, 250)
        sc.update_layout(margin=dict(l=8, r=30, t=10, b=8), showlegend=False)
        sc.update_xaxes(range=[0, 1.22], tickvals=[0, 0.25, 0.5, 0.75, 1])
        sc.update_yaxes(autorange="reversed")
        show(sc)
        st.caption(f"Căn cứ xếp mức: {r.severity_rule}")

    if not T:
        return
    with tabs[2], glass("co_tbl"):
        st.subheader("Bảng 18 chỉ tiêu theo năm")
        tb = {"Chỉ tiêu": [m[1] for m in C.METRICS]}
        for y in yrs:
            rr = S[S.fiscal_year == y].iloc[0]
            tb[str(y)] = [C.fmt_metric(k, rr[k], rr.net_income_vnd_mn) for k, *_ in C.METRICS]
        tb[f"Trung vị {ctx.Y}"] = [C.fmt_metric(k, med(k, ctx.Y)) for k, *_ in C.METRICS]
        tbd = pd.DataFrame(tb)
        st.dataframe(tbd.style.set_properties(subset=[str(ctx.Y)], **{"background-color": P["cobalt-soft"], "color": INK,
                                                                  "font-weight": "600"}),
                     hide_index=True, width="stretch", height=36 * len(tbd) + 40)
        st.caption(f"N/A: năm {yrs[0]} thiếu số năm trước nên không tính, hệ thống không tự điền số. "
                   "N/M: không có ý nghĩa vì lợi nhuận ≤ 0.")
    with tabs[3], glass("co_trace"):
        trace_metric(cid, r)


def trace_metric(cid, r):
    st.subheader("Truy vết một chỉ tiêu: đầu vào → công thức → kết quả")
    c1, c2 = st.columns([2, 3], gap="large")
    with c1:
        mk = st.selectbox("Chỉ tiêu", [m[0] for m in C.METRICS], format_func=lambda k: C.MLAB[k][1], key="trace_metric")
        formula, fields, need_prev = C.M.FORMULAS[mk]
        st.markdown(f"**Công thức{' (theo từ điển dữ liệu)' if tech() else ''}:** `{formula}`")
        val = r[mk]
        st.metric(f"{C.MLAB[mk][1]} · {cid} · {ctx.Y}", C.fmt_metric(mk, val, r.net_income_vnd_mn))
        det = ctx.D["calc_detail"]
        if det is not None:
            hit = det[(det.company_id == cid) & (det.fiscal_year == ctx.Y) & (det.metric == mk)]
            if len(hit):
                h = hit.iloc[0]
                ok = abs(h.computed - h.reference) <= C.KP.tol_by_unit(mk)
                if tech():
                    (st.success if ok else st.error)(f"Metrics mẫu: {C.vn(h.reference, 2)} · lệch {C.vn(h.computed - h.reference, 3)} "
                                                     f"(sai số cho phép ±{C.vn(C.KP.tol_by_unit(mk), 2)})")
                else:
                    (st.success if ok else st.error)(f"{'Khớp' if ok else 'Lệch'} đáp án mẫu ({C.vn(h.reference, 2)})")
            else:
                tcap("Dòng này không có trong metrics mẫu; độ đúng được bảo đảm bằng Verify tính lại độc lập.")
        dq_ok = str(r.get('data_quality', 'PASS')) == 'PASS'
        if tech():
            st.caption(f"Verify dòng {cid} {ctx.Y}: {'ĐẠT' if r.verify_status == 'PASS' else 'LỖI – ' + str(r.verify_detail)} · "
                       f"chất lượng dữ liệu: {'ĐẠT' if dq_ok else r.data_quality}")
        else:
            st.caption("✓ Đã kiểm chứng bằng cách tính lại độc lập" if r.verify_status == "PASS" and dq_ok
                       else "✗ Dòng này chưa qua kiểm chứng (bật chi tiết kỹ thuật để xem)")
    with c2:
        rows = []
        b = ctx.D["base"].set_index(C.KEY)
        for fd in fields:
            fl, field = fd.split(":")
            for yy in ([ctx.Y - 1, ctx.Y] if need_prev else [ctx.Y]):
                v = b.loc[(cid, yy), field] if (cid, yy) in b.index else np.nan
                rows.append({"Tệp": fl, "Trường": field, "Ý nghĩa": C.FIELD_VI.get(field, field), "Năm": str(yy),
                             "Giá trị (triệu VND)": "không có trong bộ dữ liệu" if pd.isna(v) else C.vn(v)})
        st.markdown("**Ô dữ liệu gốc dùng để tính**")
        tdf = pd.DataFrame(rows)
        st.dataframe(tdf if tech() else tdf.drop(columns=["Trường"]), hide_index=True, width="stretch")
        if need_prev:
            tcap("Chỉ tiêu dùng số dư bình quân hoặc tăng trưởng nên cần cả năm trước; thiếu năm trước thì để trống (N/A).")
