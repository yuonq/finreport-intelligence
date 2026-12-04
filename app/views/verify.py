"""Màn hình Kiểm chứng: đổi ngưỡng, sửa số liệu đầu vào, chạy lại và so với gốc."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import core as C
import ctx
from ctx import no_row
from i18n import T, reason_col
from ui.components import chip, co_select, e, glass, grid_opts, health, hero, reasons, scen, tcap, tech, th_label
from ui.theme import SEV_STYLE


def kpi_row(name, ae):
    o = ae["ours"]["alert_detection"]
    return {T("Phiên bản"): name, "Precision": o["precision"], "Recall": o["recall"], "F1": o["f1"],
            "High/Critical Recall": o["high_critical_recall"]}


def page_verify():
    hero(T("Kiểm chứng"), T("Đổi tham số, thử tình huống mới"))
    if st.session_state.get("ver_fp") != ctx.FP:
        for k in ["th_res", "ed_res"]:
            st.session_state.pop(k, None)
        st.session_state["ver_fp"] = ctx.FP
        for k, *_ in C.TH_ALL:   # bộ dữ liệu khác có thể dùng bộ ngưỡng khác (TH / TH_VN): đặt lại thanh trượt
            st.session_state.pop(f"th_{k}", None)
    BASE = ctx.D["th"]   # bộ ngưỡng đang dùng cho bộ dữ liệu này
    t1, t2 = st.tabs([":material/tune: " + T("Đổi ngưỡng cảnh báo"),
                      ":material/edit_note: " + T("Sửa số liệu đầu vào (tình huống ngoài kịch bản)")])

    with t1:
        def reset_th():
            for k, *_ in C.TH_ALL:
                st.session_state[f"th_{k}"] = float(BASE[k])
            st.session_state.pop("th_res", None)
        for k, *_ in C.TH_ALL:
            st.session_state.setdefault(f"th_{k}", float(BASE[k]))

        def th_sliders(items):
            cols = st.columns(2)
            for i, (k, lab, lo, hi, stp) in enumerate(items):
                opts = grid_opts(lo, hi, stp, [BASE[k], st.session_state.get(f"th_{k}")])
                cols[i % 2].select_slider(f"{th_label(lab)} · {T('Gốc')} {C.vn(BASE[k], 2)}", options=opts,
                                          format_func=lambda v: C.vn(v, 2), key=f"th_{k}",
                                          help=T("Mã ngưỡng: {k}", k=k) if tech() else None)

        with st.form("th_form"):
            st.markdown(T("**{n} ngưỡng chính**", n=len(C.TH_EDIT)))
            th_sliders(C.TH_EDIT)
            n_more = len(C.TH_ALL) - len(C.TH_EDIT)
            n_chg = sum(abs(st.session_state[f"th_{k}"] - BASE[k]) > 1e-9 for _, g in C.TH_MORE for k, *_ in g)
            with st.expander(T("Tất cả {n} ngưỡng: thêm {m} ngưỡng khác", n=len(C.TH_ALL), m=n_more)
                             + (T(" ({n} đã đổi)", n=n_chg) if n_chg else ""), expanded=bool(n_chg)):
                for gname, items in C.TH_MORE:
                    st.markdown(f"**{T(gname)}**")
                    th_sliders(items)
            run = st.form_submit_button(T("Chạy lại engine với ngưỡng mới"), type="primary", icon=":material/play_arrow:")
        st.button(T("Trả về ngưỡng gốc"), on_click=reset_th, icon=":material/restart_alt:")
        if run:
            over = {k: st.session_state[f"th_{k}"] for k, *_ in C.TH_ALL
                    if abs(st.session_state[f"th_{k}"] - BASE[k]) > 1e-9}
            with st.spinner(T("Đang chạy lại pipeline…")):
                st.session_state["th_res"] = (over, C.run_variant(ctx.root, over))
        if "th_res" in st.session_state:
            over, v = st.session_state["th_res"]
            if not over:
                st.info(T("Chưa đổi ngưỡng nào so với gốc."))
            else:
                with glass("ver_th"):
                    th_lab = {k: th_label(lab) for k, lab, *_ in C.TH_ALL}
                    st.markdown("**" + T("Ngưỡng đã đổi:") + "** " + " · ".join(
                        (f"`{k}`" if tech() else th_lab.get(k, k)) + f" {C.vn(BASE[k], 2)} → **{C.vn(x, 2)}**"
                        for k, x in over.items()))
                    dif = C.diff_outputs(ctx.OUT, v["out"])
                    m1, m2, m3 = st.columns(3)
                    n_new = int((v['out'].predicted_severity.map(C.SEV_N) >= 1).sum())
                    n_old = int((ctx.OUT.predicted_severity.map(C.SEV_N) >= 1).sum())
                    m1.metric(T("Số doanh nghiệp-năm đổi kết quả"), f"{len(dif)}/{len(ctx.OUT)}")
                    m2.metric(T("Cảnh báo ≥ MEDIUM"), f"{n_new}", T("{d} so với gốc", d=f"{n_new - n_old:+d}"))
                    m3.metric(T("Thời gian chạy lại"), f"{C.vn(v['ms'] / 1000, 2)} s")
                    if ctx.D["alerts"] and v["alerts"]:
                        kt = pd.DataFrame([kpi_row(T("Ngưỡng gốc"), ctx.D["alerts"]), kpi_row(T("Ngưỡng mới"), v["alerts"])])
                        st.markdown(T("**Độ chính xác trên {n} nhãn mẫu**", n=ctx.D['alerts']['labels_n']))
                        st.dataframe(kt.style.format({c: lambda x: C.vn(x, 2) for c in kt.columns[1:]}), hide_index=True,
                                     width="stretch")
                    if len(dif):
                        c_old, c_new = T("Mức gốc"), T("Mức mới")
                        tbl = pd.DataFrame({T("DN"): dif.company_id, T("Năm"): dif.fiscal_year.astype(str),
                                            c_old: dif.predicted_severity_goc, c_new: dif.predicted_severity_moi,
                                            T("Kịch bản gốc"): dif.predicted_primary_scenario_goc.map(lambda c: c if tech() else C.scen_vi(c)),
                                            T("Kịch bản mới"): dif.predicted_primary_scenario_moi.map(lambda c: c if tech() else C.scen_vi(c))})
                        st.dataframe(tbl.style.map(SEV_STYLE, subset=[c_old, c_new]), hide_index=True, width="stretch")
                    else:
                        st.success(T("Không doanh nghiệp nào đổi mức hay kịch bản: kết quả không nhạy với thay đổi này."))
                    tcap(T("Ngưỡng mới chỉ áp dụng trong phiên kiểm chứng này."))
                    tcap(T("Mọi ngưỡng khai báo tập trung trong signals.py (bảng TH)."))

    with t2:
        c1, c2 = st.columns(2)
        cid = co_select(c1, "ver")
        st.session_state.setdefault("v_year", ctx.YEARS[-1])
        y = c2.selectbox(T("Năm"), ctx.YEARS, key="v_year")
        c_file, c_field, c_mean, c_old, c_new = T("Tệp"), T("Trường"), T("Ý nghĩa"), T("Giá trị gốc"), T("Giá trị mới")
        inv = {v: k for k, v in C.M.FILES.items()}
        rows = []
        for fl, field in C.EDIT_FIELDS:
            df = ctx.D["raw"][inv[fl]]
            hit = df[(df.company_id == cid) & (df.fiscal_year == y)][field]
            if len(hit):
                rows.append({c_file: fl, c_field: field, c_mean: C.FIELD_VI.get(field, field), c_old: float(hit.iloc[0]),
                             c_new: float(hit.iloc[0])})
        if not rows:
            no_row(cid, y)
            return
        st.markdown(T("Sửa cột **Giá trị mới** (triệu VND; riêng % nợ đáo hạn là %), hoặc **xóa trống một ô** để giả lập "
                      "dữ liệu bị thiếu, rồi bấm chạy lại."))
        ed = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", key=f"ed_{cid}_{y}",
                            height=35 * len(rows) + 38,
                            disabled=[c_file, c_field, c_mean, c_old],
                            column_config={c_old: st.column_config.NumberColumn(format="%.0f"),
                                           # không bắt buộc: ô để trống = dữ kiện bị xóa (thiếu dữ liệu)
                                           c_new: st.column_config.NumberColumn(format="%.0f", required=False),
                                           **({} if tech() else {c_field: None})})
        keep = st.checkbox(T("Tự giữ đẳng thức cơ bản: lợi nhuận gộp = doanh thu − giá vốn; LNST trên báo cáo lưu chuyển tiền "
                             "đi theo LNST trên báo cáo kết quả kinh doanh"), value=True)
        if st.button(T("Chạy lại engine với số liệu đã sửa"), type="primary", icon=":material/play_arrow:"):
            edits, blanks = {}, []
            for _, r in ed.iterrows():
                k = (r[c_file], cid, int(y), r[c_field])
                if pd.isna(r[c_new]):
                    if pd.notna(r[c_old]):          # ô bị xóa trống: dữ kiện thiếu, hệ thống không tự điền
                        edits[k] = float("nan")
                        blanks.append(r[c_mean])
                elif abs(r[c_new] - r[c_old]) > 1e-9:
                    edits[k] = float(r[c_new])
            if not edits:
                st.warning(T("Chưa sửa ô nào."))
                st.session_state.pop("ed_res", None)
            else:
                with st.spinner(T("Đang chạy lại pipeline…")):
                    res = C.run_variant(ctx.root, None, edits, keep)
                    res["blanks"] = blanks
                    st.session_state["ed_res"] = (cid, int(y), res)
        if "ed_res" in st.session_state:
            ecid, ey, v = st.session_state["ed_res"]
            with glass("ver_ed"):
                st.markdown("#### " + T("Kết quả cho {cid} · {y}", cid=ecid, y=ey))
                ap = v["applied"].assign(**{"Gốc": lambda d: d["Gốc"].map(C.vn),
                                            "Mới": lambda d: d["Mới"].map(lambda x: T("(để trống)") if pd.isna(x) else C.vn(x))})
                if "Ghi chú" in ap:
                    ap["Ghi chú"] = ap["Ghi chú"].map(lambda x: T(x) if isinstance(x, str) else x)
                st.dataframe(ap.rename(columns=T), hide_index=True, width="stretch")   # core đặt tên cột tiếng Việt
                if v.get("blanks"):
                    st.info(T("Đã xóa trống: ") + ", ".join(v["blanks"]) + ". " + T("Hệ thống không tự điền số thay thế: chỉ tiêu phụ "
                            "thuộc ô này thành N/A, bước Verify báo lỗi và confidence bị hạ để người phân tích biết dòng này "
                            "thiếu dữ liệu."))
                a = ctx.FULL[(ctx.FULL.company_id == ecid) & (ctx.FULL.fiscal_year == ey)].iloc[0]
                nb = v["out"][(v["out"].company_id == ecid) & (v["out"].fiscal_year == ey)].iloc[0]
                na = v["audit"][(v["audit"].company_id == ecid) & (v["audit"].fiscal_year == ey)].iloc[0]
                g, n = st.columns(2)
                g.markdown(f"**{T('Gốc:')}** {chip(a.predicted_severity)} {scen(a.predicted_primary_scenario)} · "
                           f"{health(a.predicted_overall_health)} · {T('điểm rủi ro')} {C.vn(a.risk_score, 2)}", unsafe_allow_html=True)
                n.markdown(f"**{T('Sau khi sửa:')}** {chip(nb.predicted_severity)} {scen(nb.predicted_primary_scenario)} · "
                           f"{health(nb.predicted_overall_health)} · {T('điểm rủi ro')} {C.vn(nb.risk_score, 2)}"
                           + (f" · confidence {C.vn(nb.confidence, 2)}" if tech() else ""), unsafe_allow_html=True)
                on0 = set(str(a.signals_on).split(";")) - {"", "nan"}
                on1 = set(str(na.signals_on).split(";")) - {"", "nan"}
                if on1 - on0 or on0 - on1:
                    st.markdown("**" + T("Tín hiệu thay đổi:") + "** " + " · ".join(
                        [T("bật {s}", s=T(C.SIGNALS[k][1])) for k in sorted(on1 - on0) if k in C.SIGNALS] +
                        [T("tắt {s}", s=T(C.SIGNALS[k][1])) for k in sorted(on0 - on1) if k in C.SIGNALS]))
                st.markdown("**" + T("Nhận xét mới") + (T(" (đã qua number-guard)") if tech() else "") + ":**\n"
                            + "\n".join(f"- {e(b)}" for b in reasons(nb[reason_col()])))
                if tech():
                    st.caption(f"Verify: {T('ĐẠT') if na.verify_status == 'PASS' else T('LỖI') + ' – ' + str(na.verify_detail)} · number-guard: "
                               f"{T('ĐẠT') if na.guard_status == 'PASS' else T('CHẶN') + ' – ' + str(na.guard_detail)} "
                               + T("({n} số)", n=int(na.guard_numbers_checked)))
                else:
                    st.caption(T("✓ Kết quả mới đã được kiểm chứng") if na.verify_status == "PASS" and na.guard_status == "PASS"
                               else T("✗ Kết quả mới chưa qua kiểm chứng (bật chi tiết kỹ thuật để xem)"))
                if str(na.data_quality) != "PASS":
                    st.warning(T("Số liệu sau khi sửa làm lệch đẳng thức kế toán: ") + str(na.data_quality).replace("FAIL: ", "") + ". " +
                               T("Hệ thống vẫn tính nhưng gắn cờ chất lượng dữ liệu và hạ confidence xuống tối đa 0,5 để người phân tích xem."))
                ch = []
                ni1 = v["features"].set_index(C.KEY).loc[(ecid, ey), "net_income_vnd_mn"]
                for k, lab, _unit, _dec in C.METRICS:
                    x0, x1 = a[k], nb[k]
                    if not (pd.isna(x0) and pd.isna(x1)) and (pd.isna(x0) or pd.isna(x1) or abs(x0 - x1) > 1e-9):
                        ch.append({T("Chỉ tiêu"): T(lab), T("Gốc"): C.fmt_metric(k, x0, a.net_income_vnd_mn),
                                   T("Sau khi sửa"): C.fmt_metric(k, x1, ni1)})
                if ch:
                    st.markdown("**" + T("Chỉ tiêu thay đổi") + "**")
                    st.dataframe(pd.DataFrame(ch), hide_index=True, width="stretch")
                dif = C.diff_outputs(ctx.OUT, v["out"])
                other = dif[~((dif.company_id == ecid) & (dif.fiscal_year == ey))]
                if len(other):
                    st.markdown(T("**Ảnh hưởng sang doanh nghiệp/năm khác** (do trung vị ngành hoặc xu hướng năm sau thay đổi)"))
                    c_old, c_new = T("Mức gốc"), T("Mức mới")
                    st.dataframe(pd.DataFrame({T("DN"): other.company_id, T("Năm"): other.fiscal_year.astype(str),
                                               c_old: other.predicted_severity_goc, c_new: other.predicted_severity_moi,
                                               T("Kịch bản mới"): other.predicted_primary_scenario_moi.map(
                                                   lambda c: c if tech() else C.scen_vi(c))})
                                 .style.map(SEV_STYLE, subset=[c_old, c_new]), hide_index=True, width="stretch")
