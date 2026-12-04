"""Màn hình Hồ sơ doanh nghiệp và truy vết công thức."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core as C
import ctx
from ctx import med, no_row, row
from i18n import T, frag, reason_col
from ui.components import chip, co_select, e, glass, glassfig, go_to, health, hero, line_fig, open_chat, reasons, scen, show, tcap, tech, th_label, tile
from ui.theme import AMBER, COBALT, CYAN, INK, MAIN, P, PEER, SEV_STYLE

# Căn cứ xếp mức do engine ghép bằng tiếng Việt: dịch theo cụm khi chọn English
SEV_RULE_EN = [("Không có tín hiệu rủi ro chính", "No major risk signal"), ("Lỗ ròng hoặc CFO âm", "Net loss or negative CFO"),
               ("Có tín hiệu rủi ro ở mức sớm", "Early-stage risk signal"), ("Đòn bẩy cao", "High leverage"),
               ("Tín hiệu rủi ro", "Risk signal"), ("biên HĐ giảm mạnh", "operating margin falling sharply"),
               ("nợ tăng nhanh khi", "debt growing fast while"), (" và ", " and ")]


# ======================================================================================
# 2. Hồ sơ doanh nghiệp
# ======================================================================================
def page_company():
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    cid = co_select(c2, "co")
    inf = ctx.INFO.loc[cid]
    with c1:
        size_vi = {} if tech() else {"LARGE": T("Quy mô lớn"), "MEDIUM": T("Quy mô vừa"), "SMALL": T("Quy mô nhỏ")}
        hero(T("Hồ sơ doanh nghiệp"), f"{cid} · {ctx.NAME[cid]}",
             " · ".join(size_vi.get(str(inf[k]), str(inf[k]))
                        for k in ["subindustry", "company_size_band", "headquarters"] if k in inf.index) + " · " + T("Năm {y}", y=ctx.Y))
    r = row(cid, ctx.Y)
    if r is None:
        no_row(cid, ctx.Y)
        return
    scorecard_line(cid, r)   # dữ liệu thật: tín hiệu nên tin trước (lỗ ròng, xác suất) đứng trên mức cảnh báo
    bullets = reasons(r[reason_col()])   # giữ đủ lý do ở cả hai chế độ: engine xếp theo nhóm chỉ tiêu, không theo mức quan trọng
    st.markdown(
        f'<div class="banner" style="--acc:{C.SEV_COLOR.get(r.predicted_severity, (P["cobalt"],))[0]}">{chip(r.predicted_severity)} '
        f'<b>{scen(r.predicted_primary_scenario)}</b> · {health(r.predicted_overall_health)} '
        f'<span class="small" style="float:right">'
        + T("Điểm rủi ro {s} · Hạng ưu tiên {rank}/{n}", s=C.vn(r.risk_score, 2), rank=int(r.priority_rank), n=len(ctx.COS))
        + (f' · Confidence {C.vn(r.confidence, 2)}' if tech() else '') +
        '</span><ul class="reasons">' + "".join(f"<li>{e(b)}</li>" for b in bullets) + '</ul></div>',
        unsafe_allow_html=True)
    # thanh hành động ngay dưới khối lý do (trước đây nằm lưng chừng trang)
    x1, x2, x3 = st.columns(3)
    x1.button(T("Bằng chứng & quyết định"), on_click=go_to, args=("Trung tâm cảnh báo",),   # ngắn để không bị cắt ở 1280px
              kwargs={"co": cid, "amin": "Tất cả"}, width="stretch", icon=":material/fact_check:",
              help=T("Mở Trung tâm cảnh báo: xem ô dữ liệu gốc, chấp nhận hoặc bác bỏ cảnh báo"))
    x2.button(T("Chạy what-if vốn lưu động"), on_click=go_to, args=("What-if vốn lưu động",), kwargs={"co": cid},
              type="primary", width="stretch", icon=":material/tune:")
    x3.button(T("Hỏi trợ lý về {cid}", cid=cid), on_click=open_chat, args=(f"{cid} nên làm gì để cải thiện?",),
              width="stretch", icon=":material/forum:", help=T("Mở khung trò chuyện ở góc phải dưới"))

    ni = r.net_income_vnd_mn
    cfo_ni = r.cfo_to_net_income_x
    TK = tech()
    t = st.columns(3) + st.columns(3)   # 2 hàng × 3 ô: 6 ô trên một hàng cắt cụt số ở màn hình 1366px
    # Bản gọn: mỗi ô một dòng so sánh ngắn; bật chi tiết kỹ thuật: thêm thành phần công thức và ngưỡng cảnh báo
    g = r.revenue_growth_pct
    t[0].markdown(tile(T("Doanh thu (triệu VND)"), C.vn(r.revenue_vnd_mn),
                       T("Tăng trưởng {y}: N/A (không có số {py})", y=ctx.Y, py=ctx.Y - 1) if pd.isna(g) else "",
                       None if pd.isna(g) else T("{g}% so với {py}", g=C.vn(g, 1, True), py=ctx.Y - 1),
                       None if pd.isna(g) else bool(g >= 0)), unsafe_allow_html=True)
    peer_cfo = ctx.FULL[(ctx.FULL.fiscal_year == ctx.Y) & (ctx.FULL.net_income_vnd_mn > 0)].cfo_to_net_income_x.median()
    if ni <= 0:
        t[1].markdown(tile(T("CFO / LNST"), "N/M", T("LNST ≤ 0 nên tỷ số không có nghĩa")), unsafe_allow_html=True)
    else:
        note = ((T("LNST rất nhỏ nên tỷ số phình lớn · ") if cfo_ni > 5 else "")
                + T("Trung vị ngành (DN có lãi) {v}×", v=C.vn(peer_cfo, 2))
                + (" · " + T("Ngưỡng cảnh báo {v}×", v=C.vn(0.8, 1)) if TK else ""))
        t[1].markdown(tile(T("CFO / LNST"), C.vn(cfo_ni, 2) + "×", note), unsafe_allow_html=True)
    t[2].markdown(tile(T("DSO cuối kỳ"), T("{v} ngày", v=C.vn(r.dso_end_days, 1)),
                       T("Trung vị ngành {v} ngày", v=C.vn(r.dso_end_days_peer_med, 1))
                       + (" · " + T("DSO bình quân {v}", v="N/A" if pd.isna(r.dso_days) else C.vn(r.dso_days, 1)) if TK else "")),
                  unsafe_allow_html=True)
    t[3].markdown(tile("Free cash flow (" + T("triệu VND") + ")", C.vn(r.free_cash_flow_vnd_mn),
                       f"CFO {C.vn(r.net_cash_from_operating_activities_vnd_mn)} + CAPEX {C.vn(r.capital_expenditure_vnd_mn)}"
                       if TK else ""),
                  unsafe_allow_html=True)
    t[4].markdown(tile(T("Biên lợi nhuận gộp"), C.vn(r.gross_margin_pct, 1) + "%",
                       T("Trung vị ngành {v}%", v=C.vn(med('gross_margin_pct', ctx.Y), 1))), unsafe_allow_html=True)
    t[5].markdown(tile(T("Nợ vay / Tổng tài sản"), C.vn(r.debt_to_assets_pct, 1) + "%",
                       T("Trung vị ngành {v}%", v=C.vn(med('debt_to_assets_pct', ctx.Y), 1))
                       + (f" · ICR {C.vn(r.interest_coverage_x, 2)}× · " + T("Ngưỡng cảnh báo {v}%", v=35) if TK else "")),
                  unsafe_allow_html=True)
    st.write("")

    S = ctx.FULL[ctx.FULL.company_id == cid].sort_values("fiscal_year")
    yrs = S.fiscal_year.tolist()
    # chia phần chi tiết thành tab để trang không phải cuộn 4–5 màn hình
    # Bản gọn: 2 tab (xu hướng, tín hiệu). Bật chi tiết kỹ thuật: thêm bảng 18 chỉ tiêu và truy vết công thức
    tabs = st.tabs([":material/show_chart: " + T("Biểu đồ xu hướng"), ":material/sensors: " + T("Tín hiệu & điểm rủi ro")]
                   + ([":material/table_chart: " + T("Bảng 18 chỉ tiêu"), ":material/account_tree: " + T("Truy vết công thức")] if TK else []))
    with tabs[0], glass("co_charts"):
        g1, g2 = st.columns(2)
        show(line_fig(T("Số ngày thu tiền khách hàng (DSO cuối kỳ)"), yrs,
                      [(cid, S.dso_end_days, MAIN, "solid", 3),
                       (T("Trung vị ngành"), S.dso_end_days_peer_med, PEER, "dash", 2)], highlight=ctx.Y), g1)
        cfo_vals = [v if n > 0 else None for v, n in zip(S.cfo_to_net_income_x, S.net_income_vnd_mn)]
        peer_cfo = [ctx.FULL[(ctx.FULL.fiscal_year == y) & (ctx.FULL.net_income_vnd_mn > 0)].cfo_to_net_income_x.median() for y in yrs]
        show(line_fig(T("Dòng tiền HĐKD / Lợi nhuận sau thuế (lần)"), yrs,
                      [(cid, cfo_vals, MAIN, "solid", 3), (T("Trung vị ngành (DN có lãi)"), peer_cfo, PEER, "dash", 2)],
                      threshold=(0.8, T("Ngưỡng cảnh báo {v}", v=C.vn(0.8, 1))), unit="×", highlight=ctx.Y, cap=5), g2)
        if any(v is not None and v > 5 for v in cfo_vals):
            tcap(T("Giá trị trên 5× được vẽ ở mức 5 và ghi số thật bên cạnh (LNST rất nhỏ so với CFO)."), g2)
        miss = [str(yy) for yy, v in zip(yrs, cfo_vals) if v is None]
        if miss:   # luôn hiện: người dùng cần biết vì sao thiếu điểm
            g2.caption(T("Không vẽ năm {years}: lợi nhuận ≤ 0 nên tỷ số không có ý nghĩa (N/M).", years=", ".join(miss)))
        g3, g4 = st.columns(2)
        show(line_fig(T("Biên lợi nhuận gộp (%)"), yrs,
                      [(cid, S.gross_margin_pct, MAIN, "solid", 3),
                       (T("Trung vị ngành"), [med("gross_margin_pct", y) for y in yrs], PEER, "dash", 2)],
                      unit="%", highlight=ctx.Y), g3)
        bar = go.Figure()
        for name, col, color in [(T("Doanh thu"), "revenue_growth_pct", COBALT), (T("Phải thu"), "accounts_receivable_growth_pct", AMBER),
                                 (T("Tồn kho"), "inventory_growth_pct", CYAN)]:
            vals = S[col].tolist()
            bar.add_trace(go.Bar(x=yrs, y=vals, name=name, marker=dict(color=color, line=dict(color="rgba(255,255,255,.9)", width=1),
                                                                       cornerradius=6),
                                 text=[C.vn(v, 1) if pd.notna(v) else "" for v in vals], textposition="outside",
                                 hovertemplate="%{x}: %{y:.1f}%<extra>" + name + "</extra>"))
        glassfig(bar, 300, T("Tăng trưởng doanh thu, phải thu, tồn kho (%)"))
        bar.update_layout(barmode="group", bargap=0.25)
        bar.update_xaxes(tickmode="array", tickvals=yrs)
        show(bar, g4)

    a, b = tabs[1].columns([3, 2], gap="medium")
    on = set(str(r.signals_on).split(";")) - {"", "nan"}
    with a, glass("co_sig"):
        nr = sum(1 for k in on if C.SIGNALS.get(k, ("",))[0] == "risk")
        npos = sum(1 for k in on if C.SIGNALS.get(k, ("",))[0] == "pos")
        st.subheader(T("Tín hiệu năm {y}: {nr} rủi ro, {npos} tích cực", y=ctx.Y, nr=nr, npos=npos))
        if not TK:   # bản gọn: chỉ các tín hiệu đang bật, dạng thẻ màu; bật chi tiết kỹ thuật để xem đủ 17 tín hiệu và điều kiện
            pills = "".join(
                f'<span class="tag vi" style="background:{P["danger-soft"] if m[0] == "risk" else P["success-soft"]};'
                f'border-color:transparent;color:{INK}">{"▲" if m[0] == "risk" else "✓"} {e(th_label(m[1]))}</span>'
                for k, m in C.SIGNALS.items() if k in on)
            st.markdown(pills or f'<span class="small">{T("Không có tín hiệu nào bật.")}</span>', unsafe_allow_html=True)
            st.caption(T("▲ Rủi ro · ✓ Tích cực · {k}/{n} tín hiệu đang bật", k=len(on), n=len(C.SIGNALS)))
        else:
            c_st, c_grp, c_sig, c_cond = T("Trạng thái"), T("Nhóm"), T("Tín hiệu"), T("Điều kiện")
            on_lab, risk_lab = T("BẬT"), T("Rủi ro")
            sig = pd.DataFrame([{c_st: (on_lab if k in on else T("Tắt")), c_grp: risk_lab if m[0] == "risk" else T("Tích cực"),
                                 c_sig: th_label(m[1]), c_cond: T(m[2])} for k, m in C.SIGNALS.items()])
            sig = sig.sort_values(c_st, key=lambda s: s != on_lab)

            def sstyle(rw):
                if rw[c_st] == on_lab:
                    c = P["danger-soft"] if rw[c_grp] == risk_lab else P["success-soft"]
                    return [f"background-color:{c};color:{INK};font-weight:600"] * len(rw)
                return [f"color:{P['disabled']}"] * len(rw)
            st.dataframe(sig.style.apply(sstyle, axis=1), hide_index=True, width="stretch", height=36 * len(sig) + 40,
                         column_config={c_st: st.column_config.TextColumn("", width=45),
                                        c_grp: st.column_config.TextColumn(width=65),
                                        c_sig: st.column_config.TextColumn(width=185),
                                        c_cond: st.column_config.TextColumn(width="large")})
    with b, glass("co_score"):
        st.subheader(T("Mức cảnh báo theo năm"))
        c_y, c_lvl, c_h, c_sc = T("Năm"), T("Mức"), T("Sức khỏe"), T("Điểm")
        tl = S[["fiscal_year", "predicted_severity", "predicted_overall_health", "risk_score"]].rename(
            columns={"fiscal_year": c_y, "predicted_severity": c_lvl, "predicted_overall_health": c_h, "risk_score": c_sc})
        if not tech():
            tl[c_h] = tl[c_h].map(lambda h: C.HEALTH_VI.get(h, h))
        st.dataframe(tl.style.map(SEV_STYLE, subset=[c_lvl]).format({c_sc: "{:.2f}"}),
                     hide_index=True, width="stretch",
                     column_config={c_y: st.column_config.NumberColumn(width=48, format="%d"),
                                    c_lvl: st.column_config.TextColumn(width=78),
                                    c_sc: st.column_config.NumberColumn(width=45)})
        st.subheader(T("Điểm rủi ro theo thành phần"))
        sc = go.Figure(go.Bar(x=[r[k] for k, _ in C.SCORES], y=[T(label) for _, label in C.SCORES], orientation="h",
                              marker=dict(color=[C.SEV["CRITICAL"]["mark"] if r[k] > 0.6 else AMBER if r[k] > 0.3 else COBALT for k, _ in C.SCORES],
                                          cornerradius=8, line=dict(color="rgba(255,255,255,.9)", width=1)),
                              text=[C.vn(r[k], 2) for k, _ in C.SCORES], textposition="outside"))
        glassfig(sc, 250)
        sc.update_layout(margin=dict(l=8, r=30, t=10, b=8), showlegend=False)
        sc.update_xaxes(range=[0, 1.22], tickvals=[0, 0.25, 0.5, 0.75, 1])
        sc.update_yaxes(autorange="reversed")
        show(sc)
        st.caption(T("Căn cứ xếp mức: {rule}", rule=frag(r.severity_rule, SEV_RULE_EN)))

    if not TK:
        return
    with tabs[2], glass("co_tbl"):
        st.subheader(T("Bảng 18 chỉ tiêu theo năm"))
        tb = {T("Chỉ tiêu"): [C.mlabel(m[0]) for m in C.METRICS]}
        for y in yrs:
            rr = S[S.fiscal_year == y].iloc[0]
            tb[str(y)] = [C.fmt_metric(k, rr[k], rr.net_income_vnd_mn) for k, *_ in C.METRICS]
        tb[T("Trung vị {y}", y=ctx.Y)] = [C.fmt_metric(k, med(k, ctx.Y)) for k, *_ in C.METRICS]
        tbd = pd.DataFrame(tb)
        st.dataframe(tbd.style.set_properties(subset=[str(ctx.Y)], **{"background-color": P["cobalt-soft"], "color": INK,
                                                                  "font-weight": "600"}),
                     hide_index=True, width="stretch", height=36 * len(tbd) + 40)
        st.caption(T("N/A: năm {y} thiếu số năm trước nên không tính, hệ thống không tự điền số. "
                     "N/M: không có ý nghĩa vì lợi nhuận ≤ 0.", y=yrs[0]))
    with tabs[3], glass("co_trace"):
        trace_metric(cid, r)


def scorecard_line(cid, r):
    """Dữ liệu thật: tín hiệu chính đứng trước mức cảnh báo. Lỗ ròng (tín hiệu mạnh nhất trong các kiểm tra), hoặc
    xác suất của scorecard vòng 4 với DN đang có lãi (docs/round4-results.md)."""
    sc = ctx.D.get("scorecard")
    if not sc:
        return
    sr = ctx.sc_row(cid, ctx.Y)   # None for company-years added after the frozen scorecard was scored
    meta = sc["meta"]
    ev = meta.get("engine_new_companies", {})
    pct = lambda x, d=0: C.vn(x * 100, d) + " %"  # noqa: E731
    box = '<div class="banner" style="--acc:var(--teal);margin-bottom:.5rem"><b>{t}</b><br><span class="small">{s}</span></div>'
    if r.net_income_vnd_mn < 0:
        sub = T("Trong kiểm tra trên khoảng 1.000 DN mới, DN lỗ ròng bị sàn xử lý trong 12 tháng ở {p} số trường hợp. "
                "Mức cảnh báo bên dưới là tín hiệu phụ.", p=pct(ev["net_loss_precision"])) if ev else ""
        st.markdown(box.format(t=T("Lỗ ròng năm {y}: tín hiệu rủi ro mạnh nhất", y=ctx.Y), s=sub), unsafe_allow_html=True)
        return
    if sr is None:
        return
    if int(sr.in_population) != 1:
        st.markdown(box.format(t=T("Đang bị sàn xử lý"), s=T("Ngoài phạm vi scorecard. Xem lý do ở mức cảnh báo bên dưới.")),
                    unsafe_allow_html=True)
        return
    lab = meta.get("labels_vi", {})
    fac = [x.split(":") for x in str(sr.top_factors).split(" | ") if ":" in x] if isinstance(sr.top_factors, str) else []
    why = ", ".join(f"{T(lab.get(k, k))} ({v})" for k, v in fac)
    sub = (T("Tỷ lệ nền {b}", b=pct(meta["base_rate_train"], 1))
           + (" · " + T("yếu tố đẩy lên: {why}", why=e(why)) if why else "")
           + (" · " + T("kiểm tra trên khoảng 1.000 DN chưa dùng để xây dựng: AUC {a} (docs/round4-results.md)",
                        a=C.vn(meta["test_new_companies"]["auc"], 2)) if "test_new_companies" in meta else "")
           + " · " + T("Mức cảnh báo bên dưới là tín hiệu phụ."))
    st.markdown(box.format(t=T("Scorecard: xác suất bị sàn xử lý trong 12 tháng <b>{p}</b>", p=pct(sr.probability_12m, 1)),
                           s=sub), unsafe_allow_html=True)


def trace_metric(cid, r):
    st.subheader(T("Truy vết một chỉ tiêu: đầu vào → công thức → kết quả"))
    c1, c2 = st.columns([2, 3], gap="large")
    with c1:
        mk = st.selectbox(T("Chỉ tiêu"), [m[0] for m in C.METRICS], format_func=C.mlabel, key="trace_metric")
        formula, fields, need_prev = C.M.FORMULAS[mk]
        st.markdown(f"**{T('Công thức')}{T(' (theo từ điển dữ liệu)') if tech() else ''}:** `{formula}`")
        val = r[mk]
        st.metric(f"{C.mlabel(mk)} · {cid} · {ctx.Y}", C.fmt_metric(mk, val, r.net_income_vnd_mn))
        det = ctx.D["calc_detail"]
        if det is not None:
            hit = det[(det.company_id == cid) & (det.fiscal_year == ctx.Y) & (det.metric == mk)]
            if len(hit):
                h = hit.iloc[0]
                ok = abs(h.computed - h.reference) <= C.KP.tol_by_unit(mk)
                if tech():
                    (st.success if ok else st.error)(T("Metrics mẫu: {ref} · lệch {diff} (sai số cho phép ±{tol})",
                                                       ref=C.vn(h.reference, 2), diff=C.vn(h.computed - h.reference, 3),
                                                       tol=C.vn(C.KP.tol_by_unit(mk), 2)))
                else:
                    (st.success if ok else st.error)((T("Khớp đáp án mẫu ({ref})") if ok else T("Lệch đáp án mẫu ({ref})"))
                                                     .format(ref=C.vn(h.reference, 2)))
            else:
                tcap(T("Dòng này không có trong metrics mẫu; độ đúng được bảo đảm bằng Verify tính lại độc lập."))
        dq_ok = str(r.get('data_quality', 'PASS')) == 'PASS'
        if tech():
            v_txt = T("ĐẠT") if r.verify_status == 'PASS' else T("LỖI") + " – " + str(r.verify_detail)
            st.caption(T("Verify dòng {cid} {y}: {v} · chất lượng dữ liệu: {dq}", cid=cid, y=ctx.Y, v=v_txt,
                         dq=T("ĐẠT") if dq_ok else r.data_quality))
        else:
            st.caption(T("✓ Đã kiểm chứng bằng cách tính lại độc lập") if r.verify_status == "PASS" and dq_ok
                       else T("✗ Dòng này chưa qua kiểm chứng (bật chi tiết kỹ thuật để xem)"))
    with c2:
        rows = []
        b = ctx.D["base"].set_index(C.KEY)
        c_file, c_field, c_mean, c_y, c_val = T("Tệp"), T("Trường"), T("Ý nghĩa"), T("Năm"), T("Giá trị (triệu VND)")
        for fd in fields:
            fl, field = fd.split(":")
            for yy in ([ctx.Y - 1, ctx.Y] if need_prev else [ctx.Y]):
                v = b.loc[(cid, yy), field] if (cid, yy) in b.index else np.nan
                rows.append({c_file: fl, c_field: field, c_mean: C.FIELD_VI.get(field, field), c_y: str(yy),
                             c_val: T("không có trong bộ dữ liệu") if pd.isna(v) else C.vn(v)})
        st.markdown(f"**{T('Ô dữ liệu gốc dùng để tính')}**")
        tdf = pd.DataFrame(rows)
        st.dataframe(tdf if tech() else tdf.drop(columns=[c_field]), hide_index=True, width="stretch")
        if need_prev:
            tcap(T("Chỉ tiêu dùng số dư bình quân hoặc tăng trưởng nên cần cả năm trước; thiếu năm trước thì để trống (N/A)."))
