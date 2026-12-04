"""Màn hình KPI & xuất file."""
from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core as C
import ctx
from i18n import T
from ui.components import gaps_notice, glass, glassfig, hero, show, tcap, tech, th_label, tile
from ui.theme import COBALT, INK, P, TEAL
from views.assistant import qa_section


# ======================================================================================
# 7. KPI & xuất file
# ======================================================================================
def kpi_definition_table(cs, ae, tr, G, qa_ms):
    st.subheader(T("Bộ KPI: đo gì, cách tính, dữ liệu, kết quả, baseline, giới hạn") if tech() else T("Bộ KPI"))
    o = ae["ours"]["alert_detection"] if ae else None
    bl = ae["baselines"] if ae else None
    hc_bl = (f"{C.vn(min(b['high_critical_recall'] for b in bl.values()), 2)}–"
             f"{C.vn(max(b['high_critical_recall'] for b in bl.values()), 2)} " + T("(3 baseline)")) if bl else "—"
    f1_bl = (f"{C.vn(min(b['f1'] for b in bl.values()), 2)}–{C.vn(max(b['f1'] for b in bl.values()), 2)} " + T("(3 baseline)")) if bl else "—"
    n_lab = ae["labels_n"] if ae else 0
    na = T("chưa chấm")
    rows = [
        ["Calculation Accuracy", T("Độ đúng của 18 chỉ tiêu tài chính trong tệp kết quả"),
         T("Số ô có |giá trị tính − giá trị mẫu| ≤ sai số theo đơn vị (% ±0,05; lần ±0,01; ngày ±0,2; triệu VND ±0,5; bảng mẫu không kèm sai số) ÷ tổng số ô"),
         T("reference_metrics (18 company-year × 18 chỉ tiêu)"),
         f"{cs['match_template']}/{cs['cells_template']}" if cs else na, T("Mục tiêu ≥ 95%"),
         T("Chỉ 18/60 company-year có đáp án; các dòng còn lại được Verify tính lại độc lập")],
        ["Numerical QA Accuracy", T("Trả lời đúng câu hỏi số liệu tiếng Việt"),
         T("Số câu đúng trong numeric_tolerance (hoặc khớp danh sách với câu xếp hạng) ÷ tổng câu"),
         "qa_questions + qa_answer_key",
         f"{int(G.correct.sum())}/{len(G)}" if G is not None and "correct" in G else na, T("Mục tiêu ≥ 85%"),
         T("Chỉ chấm trên bộ câu công khai; câu dạng mới chưa có đáp án để chấm")],
        ["Alert Precision / Recall / F1", T("Phát hiện đúng doanh nghiệp-năm cần cảnh báo (mức ≥ MEDIUM)"),
         "P = TP ÷ (TP + FP); R = TP ÷ (TP + FN); F1 = 2PR ÷ (P + R)",
         T("scenario_labels ({n} nhãn)", n=n_lab),
         f"{C.vn(o['precision'], 2)} / {C.vn(o['recall'], 2)} / {C.vn(o['f1'], 2)}" if o else na,
         f"F1 {f1_bl}", T("Trong mẫu: ngưỡng được hiệu chỉnh trên chính bộ nhãn này")],
        ["High/Critical Recall", T("Không bỏ sót ca rủi ro cao"),
         T("Ca HIGH/CRITICAL được hệ thống xếp đúng ≥ HIGH ÷ tổng ca HIGH/CRITICAL"),
         T("Các ca HIGH/CRITICAL trong {n} nhãn mẫu", n=n_lab), f"{o['hc_hit']}/{o['hc_total']}" if o else na,
         hc_bl, T("Trong mẫu, số ca nhỏ; baseline được tính bắt được khi có cảnh báo bất kỳ (có lợi cho baseline)")],
        ["Evidence Traceability", T("Mỗi bằng chứng trỏ đúng ô dữ liệu gốc"),
         T("Số ô bằng chứng tồn tại trong bộ dữ liệu và có giá trị ÷ tổng ô bằng chứng"),
         T("evidence_fields của {n} company-year trong tệp kết quả", n=len(ctx.OUT)), f"{tr['resolvable']}/{tr['cells']}",
         T("Mục tiêu 100%"), T("Kiểm tồn tại và giá trị trong bộ dữ liệu, không kiểm chứng từ ngoài bộ dữ liệu")],
        ["Latency", T("Tốc độ xử lý"), T("Thời gian chạy toàn pipeline; thời gian trung bình mỗi câu hỏi"),
         T("{n} company-year; bộ câu hỏi của bộ dữ liệu", n=len(ctx.OUT)),
         f"{C.vn(ctx.D['pipeline_ms'] / 1000, 2)} s" + (f"; {C.vn(qa_ms, 1)} " + T("ms/câu") if qa_ms else ""),
         T("Mục tiêu < 10 s; < 3 s/câu"), T("Đo trên máy đang chạy; phụ thuộc phần cứng")],
    ]
    c_what, c_res, c_bl = T("Đo gì"), T("Kết quả"), T("Baseline / cơ sở so sánh")
    df = pd.DataFrame(rows, columns=["KPI", c_what, T("Công thức / cách xác định"), T("Tập dữ liệu dùng để đo"), c_res,
                                     c_bl, T("Giới hạn")])
    if not tech():   # bản gọn; bật chi tiết kỹ thuật để xem công thức, tập dữ liệu, giới hạn
        df = df[["KPI", c_what, c_res, c_bl]].rename(columns={c_bl: T("Mục tiêu / so sánh")})
    st.table(df.set_index("KPI"))


def robustness_panel():
    """Độ vững của ngưỡng: đọc kết quả tools/robustness_study.py (chạy trước, mất vài phút) cho bộ dữ liệu mặc định."""
    f = C.ROOT / "outputs" / "robustness.json"
    try:
        R = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except Exception:  # noqa: BLE001
        R = None
    if not R or R.get("fingerprint") != ctx.FP:   # chỉ hiện khi kết quả được tính trên đúng bộ dữ liệu đang chọn
        return
    st.write("")
    with glass("kpi_robust"):
        st.subheader(T("Kết quả có phải do khớp quá mức (overfit)?"))
        n, L, Z = R["so_nhan"], R["loo"], R["nhieu_10pct"]
        lm = L["metrics"]
        c = st.columns(3)
        c[0].metric(T("Ngoài mẫu (bỏ-một)"), T("{k}/{n} nhãn", k=L['dung'], n=n))
        c[0].caption(T("F1 {f1} · Ca rủi ro cao {h}/{ht} · Đúng mức {s}/{n}", f1=C.vn(lm['f1'], 2), h=lm['hc_hit'],
                       ht=lm['hc_total'], s=lm['severity_exact'], n=n)
                     + (T(": mỗi lần bỏ 1 nhãn, dò lại 10 ngưỡng chính trên 17 nhãn còn lại rồi chấm nhãn bị bỏ ra") if tech() else ""))
        c[1].metric(T("Nhiễu cả 34 ngưỡng ±10%"), T("{p}% giữ {n}/{n}", p=C.vn(Z['ty_le_giu_18'] * 100, 0), n=n))
        c[1].caption(T("{k} lần chạy · F1 thấp nhất {lo} · Trung vị {med}", k=Z['so_lan'], lo=C.vn(Z['f1_min'], 2),
                       med=C.vn(Z['f1_trung_vi'], 2)))
        B = pd.DataFrame(R["bien_an_toan"])
        narrow = B.nsmallest(1, "ty_le_thang_an_toan").iloc[0]
        c[2].metric(T("Biên an toàn hẹp nhất"), T("{p}% thang", p=C.vn(narrow.ty_le_thang_an_toan * 100, 0)))
        c[2].caption(f"{th_label(narrow.label)}: {C.vn(narrow.an_toan_tu, 2)} → {C.vn(narrow.an_toan_den, 2)} "
                     + T("vẫn đúng {n}/{n}", n=n))
        tb = pd.DataFrame({T("Ngưỡng"): B.label.map(th_label), T("Gốc"): B.goc.map(lambda v: C.vn(v, 2)),
                           T("Khoảng vẫn đúng {n}/{n}", n=n): [f"{C.vn(a, 2)} → {C.vn(b, 2)}" for a, b in zip(B.an_toan_tu, B.an_toan_den)],
                           T("Phần thang an toàn"): B.ty_le_thang_an_toan.map(lambda v: f"{C.vn(v * 100, 0)}%")})
        if tech():   # bản gọn: chỉ 3 ô kết quả; bảng biên an toàn từng ngưỡng hiện khi bật chi tiết kỹ thuật
            tb.insert(0, T("Mã"), B.key)
            st.dataframe(tb, hide_index=True, width="stretch")
        bl = L.get("baselines_f1") or {}
        tcap(T("Mọi số trên chấm lại trên cùng 18 nhãn mẫu; ít nhãn nên khoảng tin cậy rộng; cần một bộ dữ liệu "
               "độc lập để đo khách quan.") + (T(" Để so sánh: F1 của 3 phương án đơn giản {lo}–{hi}.", lo=C.vn(min(bl.values()), 2),
                                                 hi=C.vn(max(bl.values()), 2)) if bl else "")
             + (T(" Tạo lúc {at} bằng tools/robustness_study.py ({k} lần chạy engine).", at=R['tao_luc'], k=R['so_lan_chay_engine'])
                if tech() else ""))
        if tech():
            with st.expander(T("Từng lần kiểm định bỏ-một")):
                fd = pd.DataFrame(L["folds"])
                st.dataframe(fd.drop(columns=["nguong"]).rename(columns={
                    "company_id": T("DN"), "fiscal_year": T("Năm"), "nhan": T("Nhãn mẫu"), "du_doan_ngoai_mau": T("Dự đoán ngoài mẫu"),
                    "dung": T("Đúng"), "so_nguong_khac_goc": T("Số ngưỡng dò lại khác gốc")}), hide_index=True, width="stretch")


def real_validation_panel():
    """Bộ dữ liệu thật: hiện kết quả kiểm định so với quyết định của sàn (tools/real_validation.py, real_calibration.py).
    Số liệu đọc từ outputs/*.json; nói rõ cả chỗ engine thua quy tắc «lỗ ròng»."""
    if not ctx.D.get("real"):
        return
    try:
        V = json.loads((C.ROOT / "outputs" / "real_validation.json").read_text(encoding="utf-8"))["vn_profile"]
        K = json.loads((C.ROOT / "outputs" / "real_calibration.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return
    a, ci = V["all"], V["bootstrap_95ci"]
    t24 = K["splits"]["fit 2023 -> test 2024"]["test"]["calibrated"]
    cr, nl, bn = a["engine_critical"], a["baseline_net_loss"], t24["beyond_net_loss"]
    st.write("")
    with glass("kpi_real"):
        st.subheader(T("Kết quả trên dữ liệu thật: engine có cảnh báo trước quyết định của sàn không?"))
        c = st.columns(3)
        c[0].metric(T("Xếp hạng rủi ro (AUC)"), C.vn(a["auc_risk_score"], 2))
        c[0].caption(T("Khoảng tin cậy 95%: {lo}–{hi} · {n} doanh nghiệp-năm, {p} ca bị sàn xử lý",
                       lo=C.vn(ci["auc_risk_score"][0], 2), hi=C.vn(ci["auc_risk_score"][1], 2), n=a["rows"], p=a["positives"]))
        c[1].metric(T("Mức CRITICAL: đúng / bắt được"), f"{C.vn(cr['precision'], 2)} / {C.vn(cr['recall'], 2)}")
        c[1].caption(T("Quy tắc «lỗ ròng» đơn giản: {p} / {r}. Engine bắt được nhiều ca hơn nhưng báo nhầm nhiều hơn.",
                       p=C.vn(nl["precision"], 2), r=C.vn(nl["recall"], 2)))
        c[2].metric(T("Trong nhóm DN đang có lãi (AUC)"), C.vn(bn["auc_risk_score"], 2))
        c[2].caption(T("Năm 2024, chưa dùng để hiệu chỉnh · {p}/{n} ca. Đây là chỗ quy tắc «lỗ ròng» không nói gì.",
                       p=bn["positives"], n=bn["rows"]))
        try:   # kiểm tra ngoài mẫu đã đăng ký trước (năm tài chính 2018-2021, docs/history-test-results.md)
            H = json.loads((C.ROOT / "outputs" / "history_test.json").read_text(encoding="utf-8"))["profiles"]["TH_VN"]
        except Exception:  # noqa: BLE001
            H = None
        if H:
            hp, hc = H["primary_12m"], H["intervals_12m"]
            st.markdown(f"**{T('Kiểm tra ngoài mẫu đăng ký trước, năm tài chính 2018–2021')}**")
            h = st.columns(3)
            h[0].metric(T("AUC, mọi DN"), C.vn(hp["auc_all"], 2))
            h[0].caption(T("{lo}–{hi} · {n} DN-năm, {p} ca", lo=C.vn(hc["auc_all"][0], 2), hi=C.vn(hc["auc_all"][1], 2),
                           n=hp["rows"], p=hp["positives"]))
            h[1].metric(T("AUC, DN đang có lãi"), C.vn(hp["auc_profitable"], 2))
            h[1].caption(T("{lo}–{hi}: cận dưới trên 0,5, giả thuyết được ủng hộ", lo=C.vn(hc["auc_profitable"][0], 2),
                           hi=C.vn(hc["auc_profitable"][1], 2)))
            h[2].metric(T("F1: CRITICAL / lỗ ròng"), f"{C.vn(hp['critical']['f1'], 2)} / {C.vn(hp['net_loss']['f1'], 2)}")
            h[2].caption(T("Quy tắc lỗ ròng vẫn tốt hơn khi dùng làm báo động"))
        try:   # vòng 4: ~1.000 DN mới chưa từng dùng (docs/round4-results.md)
            E4 = json.loads((C.ROOT / "outputs" / "round4_engine.json").read_text(encoding="utf-8"))
            S4 = json.loads((C.ROOT / "outputs" / "round4_test.json").read_text(encoding="utf-8"))["primary_12m"]
        except Exception:  # noqa: BLE001
            E4 = S4 = None
        if E4 and S4:
            ep, ec = E4["primary_12m"], E4["intervals_12m"]
            st.markdown(f"**{T('Kiểm tra đăng ký trước trên DN mới (vòng 4), năm tài chính 2018–2024')}**")
            g = st.columns(3)
            g[0].metric(T("Engine, DN đang có lãi (AUC)"), C.vn(ep["auc_profitable"], 2))
            g[0].caption(T("{lo}–{hi} · {p} ca trong {n} DN-năm có lãi", lo=C.vn(ec["auc_profitable"][0], 2),
                           hi=C.vn(ec["auc_profitable"][1], 2), p=ep["profitable_positives"], n=ep["profitable_rows"]))
            g[1].metric(T("Scorecard, DN có lãi chưa bị xử lý (AUC)"), C.vn(S4["auc"]["scorecard"], 2),
                        delta=C.vn(S4["auc_diff_scorecard_minus"]["engine_round2"]["diff"], 3, plus=True) + " " + T("so với engine"))
            g[1].caption(T("{lo}–{hi} · huấn luyện trên 279 DN, kiểm tra trên DN mới",
                           lo=C.vn(S4["auc_ci"]["scorecard"][0], 2), hi=C.vn(S4["auc_ci"]["scorecard"][1], 2)))
            g[2].metric(T("Altman Z″ trên cùng các dòng (AUC)"), C.vn(S4["auc"]["altman_z2"], 2))
            g[2].caption(T("Brier scorecard {b} so với tỷ lệ nền {r}", b=C.vn(S4["brier"], 4), r=C.vn(S4["brier_base_rate"], 4)))
        tcap(T("Dùng điểm rủi ro như danh sách cần xem trước, không phải kết luận. Chi tiết và giới hạn: docs/case-study.md, docs/history-test-results.md, docs/round4-results.md. "
               "Không phải khuyến nghị đầu tư."))


def page_kpi():
    hero(T("KPI & xuất file"), T("Chấm lại trên bộ dữ liệu đang chọn"))
    gaps_notice()
    cs, ae, tr, G = ctx.D["calc"], ctx.D["alerts"], ctx.D["trace"], ctx.D["qa_graded"]
    tk = tech()
    k = st.columns(3) + st.columns(3)   # 2 hàng × 3 ô: 6 ô một hàng cắt cụt cả số ở màn hình 1366px
    # 6 ô hẹp: tên KPI chính thức (tiếng Anh) bị cắt, nên bản gọn dùng tên tiếng Việt ngắn; bảng bên dưới vẫn ghi tên chính thức
    short = {"Calculation Accuracy": T("Độ đúng chỉ tiêu"), "Numerical QA Accuracy": T("Độ đúng hỏi đáp"),
             "Alert Precision / Recall": T("Cảnh báo đúng"), "Alert P/R/F1": T("Cảnh báo đúng"),
             "High/Critical Recall": T("Ca rủi ro cao"), "Evidence Traceability": T("Truy vết"), "Latency": T("Tốc độ")}
    kl = (lambda n: n) if tk else (lambda n: short.get(n, n))
    put = lambda i, lab, val, note: k[i].markdown(tile(kl(lab), val, note), unsafe_allow_html=True)
    if cs:
        put(0, "Calculation Accuracy", f"{cs['match_template']}/{cs['cells_template']}",
            T("Ô chỉ tiêu template trong sai số theo đơn vị, so với metrics mẫu") if tk else T("Ô chỉ tiêu khớp đáp án mẫu"))
    else:
        put(0, "Calculation Accuracy", T("Chưa chấm"), T("Không có reference_metrics"))
    if G is not None and "correct" in G:
        put(1, "Numerical QA Accuracy", f"{int(G.correct.sum())}/{len(G)}",
            T("So với đáp án tham chiếu") if tk else T("Câu trả lời khớp đáp án mẫu"))
    else:
        put(1, "Numerical QA Accuracy", T("Chưa chấm"), T("Không có answer_key"))
    if ae:
        o = ae["ours"]["alert_detection"]
        put(2, "Alert Precision / Recall", f"{C.vn(o['precision'], 2)} / {C.vn(o['recall'], 2)}",
            T("F1 {f1} · {n} nhãn mẫu (in-sample)", f1=C.vn(o['f1'], 2), n=ae['labels_n']) if tk
            else T("Precision / Recall · F1 {f1} · {n} nhãn mẫu", f1=C.vn(o['f1'], 2), n=ae['labels_n']))
        put(3, "High/Critical Recall", f"{o['hc_hit']}/{o['hc_total']}",
            T("Ca HIGH/CRITICAL được xếp đúng ≥ HIGH (in-sample)") if tk else T("Ca rủi ro cao không bị bỏ sót"))
    else:
        put(2, "Alert P/R/F1", T("Chưa chấm"), T("Không có scenario_labels"))
        put(3, "High/Critical Recall", T("Chưa chấm"), "")
    put(4, "Evidence Traceability", f"{tr['resolvable']}/{tr['cells']}",
        T("Ô bằng chứng có trong bộ dữ liệu và có giá trị") if tk else T("Bằng chứng trỏ đúng ô dữ liệu gốc"))
    qa_ms = G.processing_time_ms.mean() if G is not None else None
    put(5, "Latency", f"{C.vn(ctx.D['pipeline_ms'] / 1000, 2)} s",
        (T("Toàn pipeline {n} company-year", n=len(ctx.OUT)) if tk else T("{n} báo cáo", n=len(ctx.OUT)))
        + (f" · QA {C.vn(qa_ms, 1)} " + T("ms/câu") if qa_ms else ""))
    st.write("")

    with glass("kpi_def"):
        kpi_definition_table(cs, ae, tr, G, qa_ms)
    qa_section()

    if ae:
        st.write("")
        with glass("kpi_base"):
            st.subheader(T("So với phương án đơn giản trên {n} nhãn mẫu (in-sample)", n=ae['labels_n']))
            c_opt, ours = T("Phương án"), T("Hệ thống đề xuất")
            rows = [{c_opt: T(C.KP.BASELINE_NAMES[kname]), "Precision": b["precision"], "Recall": b["recall"], "F1": b["f1"],
                     "High/Critical Recall": b["high_critical_recall"]} for kname, b in ae["baselines"].items()]
            o = ae["ours"]["alert_detection"]
            rows.append({c_opt: ours, "Precision": o["precision"], "Recall": o["recall"], "F1": o["f1"],
                         "High/Critical Recall": o["high_critical_recall"]})
            bt = pd.DataFrame(rows)
            # bảng và biểu đồ xếp chồng, mỗi cái rộng hết khung (đặt cạnh nhau thì bảng mất cột, nhãn biểu đồ bị cắt)
            ca = cb = st.container()
            if tech():   # bản gọn: chỉ biểu đồ (cùng số với bảng)
                ca.dataframe(bt.style.format({c: lambda v: C.vn(v, 2) for c in bt.columns[1:]})
                             .apply(lambda rw: [f"font-weight:700;background-color:{P['cobalt-soft']};color:{INK}" if rw[c_opt] == ours
                                                else "" for _ in rw], axis=1), hide_index=True, width="stretch")
            fig = go.Figure()
            for col, color in [("F1", COBALT), ("High/Critical Recall", TEAL)]:
                fig.add_trace(go.Bar(y=bt[c_opt], x=bt[col], name=col, orientation="h",
                                     marker=dict(color=color, cornerradius=6), text=[C.vn(v, 2) for v in bt[col]],
                                     textposition="outside"))
            glassfig(fig, 300)
            fig.update_layout(barmode="group", margin=dict(l=8, r=40, t=10, b=8))
            fig.update_xaxes(range=[0, 1.15])
            fig.update_yaxes(automargin=True)
            show(fig, cb)
            if tech():
                st.caption(T("Baseline không sinh mức nghiêm trọng nên ca HIGH/CRITICAL được tính là bắt được nếu baseline có cảnh báo bất kỳ; "
                             "với hệ thống, ca chỉ được tính khi xếp đúng mức ≥ HIGH. Ngưỡng được hiệu chỉnh trên chính bộ nhãn này, "
                             "nên đây là kết quả trong mẫu; cần một bộ dữ liệu độc lập để đo khách quan."))

        robustness_panel()
    real_validation_panel()

    st.write("")
    val = ctx.D["validation"]
    if tech():
        with st.expander(T("Kiểm tra toàn vẹn dữ liệu: {k}/{n} đạt", k=int((val.status == 'PASS').sum()), n=len(val)), icon=":material/verified:"):
            summ = val.groupby("check").status.agg(lambda s: f"{(s == 'PASS').sum()}/{len(s)}").reset_index()
            st.dataframe(summ.rename(columns={"check": T("Phép kiểm tra"), "status": T("Đạt")}), hide_index=True, width="stretch")
            bad = val[val.status != "PASS"]
            if len(bad):
                st.dataframe(bad, hide_index=True, width="stretch")
    if cs is not None and tech():
        with st.expander(T("Chi tiết Calculation Accuracy theo từng ô"), icon=":material/table_view:"):
            det = ctx.D["calc_detail"]
            det = det[det.metric.isin(C.P.TEMPLATE_METRICS)]
            st.dataframe(det, hide_index=True, width="stretch")

    st.write("")
    with glass("kpi_export"):
        st.subheader(T("Xuất file theo template"))
        d1, d2, d3 = st.columns(3)
        # tên nút ngắn cho khỏi bị cắt; kích thước tệp ghi ở dòng chú thích bên dưới
        d1.download_button(T("Kết quả phân tích"), C.to_csv_bytes(ctx.D["sub"]), "alerts_output.csv", "text/csv",
                           type="primary", width="stretch", icon=":material/download:")
        d1.caption("alerts_output.csv · " + T("{r} dòng × {c} cột", r=len(ctx.D['sub']), c=ctx.D['sub'].shape[1]))
        if ctx.D["qa_out"] is not None:
            d2.download_button(T("Câu trả lời hỏi đáp"), C.to_csv_bytes(ctx.D["qa_out"]), "qa_answers.csv", "text/csv",
                               width="stretch", icon=":material/download:")
            d2.caption("qa_answers.csv · " + T("{r} dòng × {c} cột", r=len(ctx.D['qa_out']), c=ctx.D['qa_out'].shape[1]))
        d3.download_button(T("Nhật ký kiểm chứng"), C.to_csv_bytes(ctx.D["audit"]), "audit_trail.csv",
                           "text/csv", width="stretch", icon=":material/download:")
        d3.caption("audit_trail.csv · " + T("Verify, number-guard, tín hiệu"))
        if not ctx.D["has"]["alerts_template"]:
            st.warning(T("Bộ dữ liệu không có alerts_template; tệp xuất dùng thứ tự cột mặc định của engine."))

    if not tech():   # bản gọn: bảng kết quả thô (mã gốc của template) chỉ hiện khi bật chi tiết kỹ thuật; tệp vẫn tải được ở trên
        return
    st.write("")
    with glass("kpi_tbl"):
        st.subheader(T("Bảng kết quả"))
        f1, f2 = st.columns(2)
        fc = f1.multiselect(T("Doanh nghiệp"), ctx.COS, placeholder=T("Tất cả doanh nghiệp"))
        fy = f2.multiselect(T("Năm"), ctx.YEARS, placeholder=T("Tất cả các năm"))
        v = ctx.D["sub"]
        if fc:
            v = v[v.company_id.isin(fc)]
        if fy:
            v = v[v.fiscal_year.isin(fy)]
        st.dataframe(v, hide_index=True, width="stretch", height=420)
