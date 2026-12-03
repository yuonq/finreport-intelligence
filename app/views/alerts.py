"""Màn hình Trung tâm cảnh báo (chấp nhận/bác bỏ có nhật ký)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import core as C
import ctx
from ctx import row
from i18n import T, reason_col
from ui.components import chip, co_highlight, co_select, co_table_cb, e, glass, health, hero, reasons, scen, tcap, tech
from ui.theme import SEV_STYLE


# ======================================================================================
# 3. Trung tâm cảnh báo
# ======================================================================================
def page_alerts():
    hero(T("Trung tâm cảnh báo · {y}", y=ctx.Y), T("Bằng chứng và quyết định"))
    lv = {"MEDIUM trở lên": 1, "HIGH trở lên": 2, "CRITICAL": 3, "Tất cả": 0}
    st.session_state.setdefault("amin", "MEDIUM trở lên")
    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    c1.selectbox(T("Mức tối thiểu"), list(lv), key="amin", format_func=T)   # giá trị giữ tiếng Việt (go_to dùng «Tất cả»)
    lst = ctx.FULL[(ctx.FULL.fiscal_year == ctx.Y) & (ctx.FULL.predicted_severity.map(C.SEV_N) >= lv[st.session_state["amin"]])] \
        .sort_values("priority_rank")
    dec = C.current_decisions(ctx.FP)
    c2.caption(T("{n} doanh nghiệp năm {y}", n=len(lst), y=ctx.Y))
    if lst.empty:
        st.info(T("Không có cảnh báo ở mức đã chọn."))
        return
    c_rank, c_lvl, c_co, c_sc, c_dec = T("Hạng"), T("Mức"), T("DN"), T("Điểm"), T("QĐ")
    tab = pd.DataFrame({
        c_rank: lst.priority_rank.astype(int), c_lvl: lst.predicted_severity, c_co: lst.company_id,
        c_sc: lst.risk_score.round(2),
        c_dec: [{"accepted": "✓", "rejected": "✗"}.get(getattr(dec.get((c, ctx.Y)), "decision", ""), "—")
               for c in lst.company_id]})
    ids = lst.company_id.tolist()
    want = st.session_state.get("co")
    left, right = st.columns([3, 5], gap="medium")
    with left, glass("al_list"):
        st.subheader(T("Danh sách"))
        asel = co_select(st, "al", ids, label=T("Chọn cảnh báo"))
        if want not in ids:   # doanh nghiệp đang chọn ở màn hình khác không có cảnh báo ở mức đã lọc
            st.caption(T("{cid} không có cảnh báo ở mức «{lvl}»; chọn «Tất cả» để xem.", cid=want, lvl=T(st.session_state['amin'])))
        k_sel = f"al_sel_{ctx.Y}_{st.session_state['amin']}_{asel}"
        st.dataframe(tab.style.apply(co_highlight(tab), axis=1).map(SEV_STYLE, subset=[c_lvl]).format({c_sc: "{:.2f}"}),
                     hide_index=True, width="stretch", on_select=co_table_cb(k_sel, ids), selection_mode="single-row",
                     key=k_sel, height=min(36 * len(tab) + 40, 520),
                     column_config={c_rank: st.column_config.NumberColumn(width=45),
                                    c_lvl: st.column_config.TextColumn(width=78),
                                    c_co: st.column_config.TextColumn(width=50),
                                    c_sc: st.column_config.NumberColumn(width=55, help=T("Điểm rủi ro 0–1")),
                                    c_dec: st.column_config.TextColumn(width=40, help=T("Quyết định: ✓ chấp nhận · ✗ bác bỏ"))})
        tcap(T("Chọn ở ô phía trên, hoặc bấm ô vuông đầu một dòng."))
    r = row(asel, ctx.Y)
    with right, glass("al_detail"):
        st.markdown(f'{chip(r.predicted_severity)} <b>{scen(r.predicted_primary_scenario)}</b> · '
                    f'{health(r.predicted_overall_health)} <span class="small" style="float:right">{e(asel)} · {ctx.Y} · '
                    + T("Điểm rủi ro") + f' {C.vn(r.risk_score, 2)}' + (f' · Confidence {C.vn(r.confidence, 2)}' if tech() else '') +
                    '</span>', unsafe_allow_html=True)
        st.subheader(f"{asel} · {ctx.NAME[asel]}")
        st.markdown("\n".join(f"- {e(b)}" for b in reasons(r[reason_col()])))
        tags = [x for x in str(r.alert_tags).split(";") if x and x != "nan"]
        tag_cls = "tag" if tech() else "tag vi"
        st.markdown("".join(f'<span class="{tag_cls}">{e(t if tech() else C.tag_vi(t))}</span>' for t in tags)
                    or f'<span class="small">{T("Không có tag")}</span>', unsafe_allow_html=True)
        st.write("")
        n_risk = sum(1 for k in str(r.signals_on).split(";") if C.SIGNALS.get(k, ("",))[0] == "risk")
        vpass, gpass = r.verify_status == "PASS", r.guard_status == "PASS"
        if tech():
            s1, s2, s3 = st.columns(3)
            d1 = T("18 chỉ tiêu template + chỉ tiêu phụ, tính từ 4 báo cáo của {cid} năm {y}", cid=e(asel), y=ctx.Y)
            d2 = T("Tính lại độc lập từ dữ liệu gốc; kiểm đẳng thức kế toán") + ("" if vpass else ": " + e(r.verify_detail))
            d3 = (T("{nr} tín hiệu rủi ro → {nt} tag; number-guard: {ng} số trong nhận xét ", nr=n_risk, nt=len(tags),
                    ng=int(r.guard_numbers_checked))
                  + (T("đều khớp giá trị đã tính") if gpass else T("có số không khớp – ") + e(r.guard_detail)))
            s1.markdown(f'<div class="step"><b><span class="n">1</span>CALCULATE</b><div class="small">{d1}</div></div>',
                        unsafe_allow_html=True)
            s2.markdown(f'<div class="step {"" if vpass else "fail"}"><b><span class="n">2</span>VERIFY · {T("ĐẠT") if vpass else T("LỖI")}</b>'
                        f'<div class="small">{d2}</div></div>', unsafe_allow_html=True)
            s3.markdown(f'<div class="step {"" if gpass else "fail"}"><b><span class="n">3</span>EXPLAIN · {T("ĐẠT") if gpass else T("CHẶN")}</b>'
                        f'<div class="small">{d3}</div></div>', unsafe_allow_html=True)
        else:   # bản gọn: một dòng kết quả kiểm chứng thay cho 3 khối
            ok = vpass and gpass
            st.markdown(f'<div class="step{"" if ok else " fail"}" style="padding:9px 14px;margin-bottom:12px"><b><span class="n">{"✓" if ok else "!"}</span>'
                        + (T("Đã kiểm chứng: tính lại lần hai khớp, mọi con số trong nhận xét khớp số đã tính") if ok else
                           (T("Kết quả tính lại không khớp") if not vpass else T("Có số trong nhận xét không khớp"))
                           + " · " + T("Bật «Hiện chi tiết kỹ thuật» để xem")) + '</b></div>', unsafe_allow_html=True)
        tcap(T("Đối chiếu thuyết minh (tham khảo, không dùng làm điều kiện cảnh báo): DSO cuối kỳ {dso} ngày "
               "so với kỳ hạn tín dụng {terms} ngày; số ngày tồn kho cuối kỳ {dio} ngày so với chính sách {pol} ngày.",
               dso=C.vn(r.dso_end_days, 0), terms=C.vn(r.average_customer_credit_terms_days, 0),
               dio=C.vn(r.dio_end_days, 0), pol=C.vn(r.inventory_policy_days_target, 0)))

        # Quyết định đặt TRƯỚC bảng bằng chứng (bảng dài ~30 dòng từng đẩy nút xuống cuối trang)
        st.markdown("**" + T("Quyết định của người phân tích") + "**")
        cur = dec.get((asel, ctx.Y))
        if cur is not None:
            st.caption(T("Trạng thái hiện tại: {st} lúc {at}", st=T("✓ đã chấp nhận") if cur.decision == "accepted" else T("✗ đã bác bỏ"),
                         at=cur.at)
                       + (T(" · lý do: {r}", r=cur.reason) if isinstance(cur.reason, str) and cur.reason else ""))
        with st.form(key=f"dec_{asel}_{ctx.Y}", clear_on_submit=True):
            reason = st.text_area(T("Lý do (bắt buộc khi bác bỏ)"), height=80)
            analyst = st.text_input(T("Người phân tích (tùy chọn)"))
            b1, b2 = st.columns(2)
            acc = b1.form_submit_button(T("Chấp nhận cảnh báo"), type="primary", width="stretch", icon=":material/check:")
            rej = b2.form_submit_button(T("Bác bỏ"), width="stretch", icon=":material/close:")
        if acc or rej:
            if rej and not reason.strip():
                st.error(T("Cần nhập lý do khi bác bỏ cảnh báo. Quyết định chưa được ghi."))
            else:
                C.append_log({"company_id": asel, "fiscal_year": ctx.Y, "scenario": r.predicted_primary_scenario,
                              "severity": r.predicted_severity, "decision": "accepted" if acc else "rejected",
                              "reason": reason.strip(), "analyst": analyst.strip(), "data_fingerprint": ctx.FP})
                st.toast(T("Đã ghi vào nhật ký: ") + (T("chấp nhận") if acc else T("bác bỏ")))
                st.rerun()

        et = C.evidence_table(r, ctx.D["base"])
        c_file, c_field = T("Tệp"), T("Trường")
        edf = pd.DataFrame({c_file: et.file, c_field: et.field, T("Ý nghĩa"): et.label, T("Năm"): et.year.astype(str),
                            T("Giá trị"): [C.vn(v) for v in et.value]})
        if tech():
            st.markdown(T("**Bằng chứng: {n} ô dữ liệu gốc** (công ty › tệp › trường › năm = giá trị)", n=len(et)))
            st.dataframe(edf, hide_index=True, width="stretch", height=min(36 * len(et) + 40, 420))
        else:   # bản gọn: bảng bằng chứng thu vào khối mở rộng
            with st.expander(T("Bằng chứng: {n} ô dữ liệu gốc", n=len(et)), icon=":material/dataset:"):
                st.dataframe(edf.drop(columns=[c_field, c_file]), hide_index=True, width="stretch",
                             height=min(36 * len(et) + 40, 420))

    st.write("")
    with glass("al_log"):
        st.subheader(T("Nhật ký quyết định (audit log)"))
        log = C.read_log()
        log = log[log.data_fingerprint == ctx.FP] if not log.empty else log
        if log.empty:
            st.caption(T("Chưa có quyết định nào."))
            tcap(T("Mỗi quyết định được lưu lại, kể cả khi đổi ý sau đó."))
            tcap(T("Tệp nhật ký: {f} trên máy chủ.", f=C.log_path().name))
        else:
            logv = log.drop(columns=["data_fingerprint"]).iloc[::-1]
            if not tech():
                logv = logv.assign(scenario=logv.scenario.map(C.scen_vi),
                               decision=logv.decision.map({"accepted": T("Chấp nhận"), "rejected": T("Bác bỏ")}).fillna(logv.decision)) \
                       .rename(columns={"at": T("Thời điểm"), "company_id": T("DN"), "fiscal_year": T("Năm"), "scenario": T("Kịch bản"),
                                        "severity": T("Mức"), "decision": T("Quyết định"), "reason": T("Lý do"),
                                        "analyst": T("Người phân tích")})
            st.dataframe(logv, hide_index=True, width="stretch")
            l1, l2 = st.columns(2)
            l1.download_button(T("Tải nhật ký quyết định (.csv)"), C.to_csv_bytes(log.drop(columns=["data_fingerprint"])),
                               "decision_log.csv", "text/csv", width="stretch", icon=":material/download:")
            if l2.button(T("Lưu trữ nhật ký, bắt đầu phiên mới"), width="stretch", icon=":material/archive:",
                         help=T("Đổi tên tệp nhật ký hiện tại kèm thời điểm (không xóa), để bắt đầu một phiên làm việc mới.")):
                st.toast(T("Đã lưu trữ: ") + C.archive_log())
                st.rerun()
