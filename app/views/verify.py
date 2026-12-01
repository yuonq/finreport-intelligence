"""Màn hình Kiểm chứng: đổi ngưỡng, sửa số liệu đầu vào, chạy lại và so với gốc."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import core as C
import ctx
from ctx import no_row
from ui.components import chip, co_select, e, glass, grid_opts, health, hero, reasons, scen, tcap, tech, th_label
from ui.theme import SEV_STYLE


def kpi_row(name, ae):
    o = ae["ours"]["alert_detection"]
    return {"Phiên bản": name, "Precision": o["precision"], "Recall": o["recall"], "F1": o["f1"],
            "High/Critical Recall": o["high_critical_recall"]}


def page_verify():
    hero("Kiểm chứng", "Đổi tham số, thử tình huống mới")
    if st.session_state.get("ver_fp") != ctx.FP:
        for k in ["th_res", "ed_res"]:
            st.session_state.pop(k, None)
        st.session_state["ver_fp"] = ctx.FP
    t1, t2 = st.tabs([":material/tune: Đổi ngưỡng cảnh báo", ":material/edit_note: Sửa số liệu đầu vào (tình huống ngoài kịch bản)"])

    with t1:
        def reset_th():
            for k, *_ in C.TH_ALL:
                st.session_state[f"th_{k}"] = float(C.S.TH[k])
            st.session_state.pop("th_res", None)
        for k, *_ in C.TH_ALL:
            st.session_state.setdefault(f"th_{k}", float(C.S.TH[k]))

        def th_sliders(items):
            cols = st.columns(2)
            for i, (k, lab, lo, hi, stp) in enumerate(items):
                opts = grid_opts(lo, hi, stp, [C.S.TH[k], st.session_state.get(f"th_{k}")])
                cols[i % 2].select_slider(f"{th_label(lab)} · Gốc {C.vn(C.S.TH[k], 2)}", options=opts,
                                          format_func=lambda v: C.vn(v, 2), key=f"th_{k}",
                                          help=f"Mã ngưỡng: {k}" if tech() else None)

        with st.form("th_form"):
            st.markdown(f"**{len(C.TH_EDIT)} ngưỡng chính**")
            th_sliders(C.TH_EDIT)
            n_more = len(C.TH_ALL) - len(C.TH_EDIT)
            n_chg = sum(abs(st.session_state[f"th_{k}"] - C.S.TH[k]) > 1e-9 for _, g in C.TH_MORE for k, *_ in g)
            with st.expander(f"Tất cả {len(C.TH_ALL)} ngưỡng: thêm {n_more} ngưỡng khác"
                             + (f" ({n_chg} đã đổi)" if n_chg else ""), expanded=bool(n_chg)):
                for gname, items in C.TH_MORE:
                    st.markdown(f"**{gname}**")
                    th_sliders(items)
            run = st.form_submit_button("Chạy lại engine với ngưỡng mới", type="primary", icon=":material/play_arrow:")
        st.button("Trả về ngưỡng gốc", on_click=reset_th, icon=":material/restart_alt:")
        if run:
            over = {k: st.session_state[f"th_{k}"] for k, *_ in C.TH_ALL
                    if abs(st.session_state[f"th_{k}"] - C.S.TH[k]) > 1e-9}
            with st.spinner("Đang chạy lại pipeline…"):
                st.session_state["th_res"] = (over, C.run_variant(ctx.root, over))
        if "th_res" in st.session_state:
            over, v = st.session_state["th_res"]
            if not over:
                st.info("Chưa đổi ngưỡng nào so với gốc.")
            else:
                with glass("ver_th"):
                    th_lab = {k: th_label(lab) for k, lab, *_ in C.TH_ALL}
                    st.markdown("**Ngưỡng đã đổi:** " + " · ".join(
                        (f"`{k}`" if tech() else th_lab.get(k, k)) + f" {C.vn(C.S.TH[k], 2)} → **{C.vn(x, 2)}**"
                        for k, x in over.items()))
                    dif = C.diff_outputs(ctx.OUT, v["out"])
                    m1, m2, m3 = st.columns(3)
                    n_new = int((v['out'].predicted_severity.map(C.SEV_N) >= 1).sum())
                    n_old = int((ctx.OUT.predicted_severity.map(C.SEV_N) >= 1).sum())
                    m1.metric("Số doanh nghiệp-năm đổi kết quả", f"{len(dif)}/{len(ctx.OUT)}")
                    m2.metric("Cảnh báo ≥ MEDIUM", f"{n_new}", f"{n_new - n_old:+d} so với gốc")
                    m3.metric("Thời gian chạy lại", f"{C.vn(v['ms'] / 1000, 2)} s")
                    if ctx.D["alerts"] and v["alerts"]:
                        kt = pd.DataFrame([kpi_row("Ngưỡng gốc", ctx.D["alerts"]), kpi_row("Ngưỡng mới", v["alerts"])])
                        st.markdown(f"**Độ chính xác trên {ctx.D['alerts']['labels_n']} nhãn mẫu**")
                        st.dataframe(kt.style.format({c: lambda x: C.vn(x, 2) for c in kt.columns[1:]}), hide_index=True,
                                     width="stretch")
                    if len(dif):
                        tbl = pd.DataFrame({"DN": dif.company_id, "Năm": dif.fiscal_year.astype(str),
                                            "Mức gốc": dif.predicted_severity_goc, "Mức mới": dif.predicted_severity_moi,
                                            "Kịch bản gốc": dif.predicted_primary_scenario_goc.map(lambda c: c if tech() else C.scen_vi(c)),
                                            "Kịch bản mới": dif.predicted_primary_scenario_moi.map(lambda c: c if tech() else C.scen_vi(c))})
                        st.dataframe(tbl.style.map(SEV_STYLE, subset=["Mức gốc", "Mức mới"]), hide_index=True, width="stretch")
                    else:
                        st.success("Không doanh nghiệp nào đổi mức hay kịch bản: kết quả không nhạy với thay đổi này.")
                    tcap("Ngưỡng mới chỉ áp dụng trong phiên kiểm chứng này.")
                    tcap("Mọi ngưỡng khai báo tập trung trong signals.py (bảng TH).")

    with t2:
        c1, c2 = st.columns(2)
        cid = co_select(c1, "ver")
        st.session_state.setdefault("v_year", ctx.YEARS[-1])
        y = c2.selectbox("Năm", ctx.YEARS, key="v_year")
        inv = {v: k for k, v in C.M.FILES.items()}
        rows = []
        for fl, field in C.EDIT_FIELDS:
            df = ctx.D["raw"][inv[fl]]
            hit = df[(df.company_id == cid) & (df.fiscal_year == y)][field]
            if len(hit):
                rows.append({"Tệp": fl, "Trường": field, "Ý nghĩa": C.FIELD_VI.get(field, field), "Giá trị gốc": float(hit.iloc[0]),
                             "Giá trị mới": float(hit.iloc[0])})
        if not rows:
            no_row(cid, y)
            return
        st.markdown("Sửa cột **Giá trị mới** (triệu VND; riêng % nợ đáo hạn là %), hoặc **xóa trống một ô** để giả lập "
                    "dữ liệu bị thiếu, rồi bấm chạy lại.")
        ed = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", key=f"ed_{cid}_{y}",
                            height=35 * len(rows) + 38,
                            disabled=["Tệp", "Trường", "Ý nghĩa", "Giá trị gốc"],
                            column_config={"Giá trị gốc": st.column_config.NumberColumn(format="%.0f"),
                                           # không bắt buộc: ô để trống = dữ kiện bị xóa (thiếu dữ liệu)
                                           "Giá trị mới": st.column_config.NumberColumn(format="%.0f", required=False),
                                           **({} if tech() else {"Trường": None})})
        keep = st.checkbox("Tự giữ đẳng thức cơ bản: lợi nhuận gộp = doanh thu − giá vốn; LNST trên báo cáo lưu chuyển tiền "
                           "đi theo LNST trên báo cáo kết quả kinh doanh", value=True)
        if st.button("Chạy lại engine với số liệu đã sửa", type="primary", icon=":material/play_arrow:"):
            edits, blanks = {}, []
            for _, r in ed.iterrows():
                k = (r["Tệp"], cid, int(y), r["Trường"])
                if pd.isna(r["Giá trị mới"]):
                    if pd.notna(r["Giá trị gốc"]):          # ô bị xóa trống: dữ kiện thiếu, hệ thống không tự điền
                        edits[k] = float("nan")
                        blanks.append(r["Ý nghĩa"])
                elif abs(r["Giá trị mới"] - r["Giá trị gốc"]) > 1e-9:
                    edits[k] = float(r["Giá trị mới"])
            if not edits:
                st.warning("Chưa sửa ô nào.")
                st.session_state.pop("ed_res", None)
            else:
                with st.spinner("Đang chạy lại pipeline…"):
                    res = C.run_variant(ctx.root, None, edits, keep)
                    res["blanks"] = blanks
                    st.session_state["ed_res"] = (cid, int(y), res)
        if "ed_res" in st.session_state:
            ecid, ey, v = st.session_state["ed_res"]
            with glass("ver_ed"):
                st.markdown(f"#### Kết quả cho {ecid} · {ey}")
                st.dataframe(v["applied"].assign(**{"Gốc": lambda d: d["Gốc"].map(C.vn),
                                                    "Mới": lambda d: d["Mới"].map(lambda x: "(để trống)" if pd.isna(x) else C.vn(x))}),
                             hide_index=True, width="stretch")
                if v.get("blanks"):
                    st.info("Đã xóa trống: " + ", ".join(v["blanks"]) + ". Hệ thống không tự điền số thay thế: chỉ tiêu phụ "
                            "thuộc ô này thành N/A, bước Verify báo lỗi và confidence bị hạ để người phân tích biết dòng này "
                            "thiếu dữ liệu.")
                a = ctx.FULL[(ctx.FULL.company_id == ecid) & (ctx.FULL.fiscal_year == ey)].iloc[0]
                nb = v["out"][(v["out"].company_id == ecid) & (v["out"].fiscal_year == ey)].iloc[0]
                na = v["audit"][(v["audit"].company_id == ecid) & (v["audit"].fiscal_year == ey)].iloc[0]
                g, n = st.columns(2)
                g.markdown(f"**Gốc:** {chip(a.predicted_severity)} {scen(a.predicted_primary_scenario)} · "
                           f"{health(a.predicted_overall_health)} · điểm rủi ro {C.vn(a.risk_score, 2)}", unsafe_allow_html=True)
                n.markdown(f"**Sau khi sửa:** {chip(nb.predicted_severity)} {scen(nb.predicted_primary_scenario)} · "
                           f"{health(nb.predicted_overall_health)} · điểm rủi ro {C.vn(nb.risk_score, 2)}"
                           + (f" · confidence {C.vn(nb.confidence, 2)}" if tech() else ""), unsafe_allow_html=True)
                on0 = set(str(a.signals_on).split(";")) - {"", "nan"}
                on1 = set(str(na.signals_on).split(";")) - {"", "nan"}
                if on1 - on0 or on0 - on1:
                    st.markdown("**Tín hiệu thay đổi:** " + " · ".join(
                        [f"bật {C.SIGNALS[k][1]}" for k in sorted(on1 - on0) if k in C.SIGNALS] +
                        [f"tắt {C.SIGNALS[k][1]}" for k in sorted(on0 - on1) if k in C.SIGNALS]))
                st.markdown(f"**Nhận xét mới{' (đã qua number-guard)' if tech() else ''}:**\n"
                            + "\n".join(f"- {e(b)}" for b in reasons(nb.alert_reason)))
                if tech():
                    st.caption(f"Verify: {'ĐẠT' if na.verify_status == 'PASS' else 'LỖI – ' + str(na.verify_detail)} · number-guard: "
                               f"{'ĐẠT' if na.guard_status == 'PASS' else 'CHẶN – ' + str(na.guard_detail)} "
                               f"({int(na.guard_numbers_checked)} số)")
                else:
                    st.caption("✓ Kết quả mới đã được kiểm chứng" if na.verify_status == "PASS" and na.guard_status == "PASS"
                               else "✗ Kết quả mới chưa qua kiểm chứng (bật chi tiết kỹ thuật để xem)")
                if str(na.data_quality) != "PASS":
                    st.warning("Số liệu sau khi sửa làm lệch đẳng thức kế toán: " + str(na.data_quality).replace("FAIL: ", "") +
                               ". Hệ thống vẫn tính nhưng gắn cờ chất lượng dữ liệu và hạ confidence xuống tối đa 0,5 để người phân tích xem.")
                ch = []
                ni1 = v["features"].set_index(C.KEY).loc[(ecid, ey), "net_income_vnd_mn"]
                for k, lab, _unit, _dec in C.METRICS:
                    x0, x1 = a[k], nb[k]
                    if not (pd.isna(x0) and pd.isna(x1)) and (pd.isna(x0) or pd.isna(x1) or abs(x0 - x1) > 1e-9):
                        ch.append({"Chỉ tiêu": lab, "Gốc": C.fmt_metric(k, x0, a.net_income_vnd_mn),
                                   "Sau khi sửa": C.fmt_metric(k, x1, ni1)})
                if ch:
                    st.markdown("**Chỉ tiêu thay đổi**")
                    st.dataframe(pd.DataFrame(ch), hide_index=True, width="stretch")
                dif = C.diff_outputs(ctx.OUT, v["out"])
                other = dif[~((dif.company_id == ecid) & (dif.fiscal_year == ey))]
                if len(other):
                    st.markdown("**Ảnh hưởng sang doanh nghiệp/năm khác** (do trung vị ngành hoặc xu hướng năm sau thay đổi)")
                    st.dataframe(pd.DataFrame({"DN": other.company_id, "Năm": other.fiscal_year.astype(str),
                                               "Mức gốc": other.predicted_severity_goc, "Mức mới": other.predicted_severity_moi,
                                               "Kịch bản mới": other.predicted_primary_scenario_moi.map(
                                                   lambda c: c if tech() else C.scen_vi(c))})
                                 .style.map(SEV_STYLE, subset=["Mức gốc", "Mức mới"]), hide_index=True, width="stretch")
