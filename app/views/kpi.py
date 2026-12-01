"""Màn hình KPI & xuất file."""
from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core as C
import ctx
from ui.components import gaps_notice, glass, glassfig, hero, show, tcap, tech, th_label, tile
from ui.theme import COBALT, INK, P, TEAL
from views.assistant import qa_section


# ======================================================================================
# 7. KPI & xuất file
# ======================================================================================
def kpi_definition_table(cs, ae, tr, G, qa_ms):
    st.subheader("Bộ KPI: đo gì, cách tính, dữ liệu, kết quả, baseline, giới hạn" if tech() else "Bộ KPI")
    o = ae["ours"]["alert_detection"] if ae else None
    bl = ae["baselines"] if ae else None
    hc_bl = (f"{C.vn(min(b['high_critical_recall'] for b in bl.values()), 2)}–"
             f"{C.vn(max(b['high_critical_recall'] for b in bl.values()), 2)} (3 baseline)") if bl else "—"
    f1_bl = (f"{C.vn(min(b['f1'] for b in bl.values()), 2)}–{C.vn(max(b['f1'] for b in bl.values()), 2)} (3 baseline)") if bl else "—"
    n_lab = ae["labels_n"] if ae else 0
    rows = [
        ["Calculation Accuracy", "Độ đúng của 18 chỉ tiêu tài chính trong tệp kết quả",
         "Số ô có |giá trị tính − giá trị mẫu| ≤ sai số theo đơn vị (% ±0,05; lần ±0,01; ngày ±0,2; triệu VND ±0,5; bảng mẫu không kèm sai số) ÷ tổng số ô",
         "reference_metrics (18 company-year × 18 chỉ tiêu)",
         f"{cs['match_template']}/{cs['cells_template']}" if cs else "chưa chấm", "Mục tiêu ≥ 95%",
         "Chỉ 18/60 company-year có đáp án; các dòng còn lại được Verify tính lại độc lập"],
        ["Numerical QA Accuracy", "Trả lời đúng câu hỏi số liệu tiếng Việt",
         "Số câu đúng trong numeric_tolerance (hoặc khớp danh sách với câu xếp hạng) ÷ tổng câu",
         "qa_questions + qa_answer_key",
         f"{int(G.correct.sum())}/{len(G)}" if G is not None and "correct" in G else "chưa chấm", "Mục tiêu ≥ 85%",
         "Chỉ chấm trên bộ câu công khai; câu dạng mới chưa có đáp án để chấm"],
        ["Alert Precision / Recall / F1", "Phát hiện đúng doanh nghiệp-năm cần cảnh báo (mức ≥ MEDIUM)",
         "P = TP ÷ (TP + FP); R = TP ÷ (TP + FN); F1 = 2PR ÷ (P + R)",
         f"scenario_labels ({n_lab} nhãn)",
         f"{C.vn(o['precision'], 2)} / {C.vn(o['recall'], 2)} / {C.vn(o['f1'], 2)}" if o else "chưa chấm",
         f"F1 {f1_bl}", "Trong mẫu: ngưỡng được hiệu chỉnh trên chính bộ nhãn này"],
        ["High/Critical Recall", "Không bỏ sót ca rủi ro cao",
         "Ca HIGH/CRITICAL được hệ thống xếp đúng ≥ HIGH ÷ tổng ca HIGH/CRITICAL",
         f"Các ca HIGH/CRITICAL trong {n_lab} nhãn mẫu", f"{o['hc_hit']}/{o['hc_total']}" if o else "chưa chấm",
         hc_bl, "Trong mẫu, số ca nhỏ; baseline được tính bắt được khi có cảnh báo bất kỳ (có lợi cho baseline)"],
        ["Evidence Traceability", "Mỗi bằng chứng trỏ đúng ô dữ liệu gốc",
         "Số ô bằng chứng tồn tại trong bộ dữ liệu và có giá trị ÷ tổng ô bằng chứng",
         f"evidence_fields của {len(ctx.OUT)} company-year trong tệp kết quả", f"{tr['resolvable']}/{tr['cells']}", "Mục tiêu 100%",
         "Kiểm tồn tại và giá trị trong bộ dữ liệu, không kiểm chứng từ ngoài bộ dữ liệu"],
        ["Latency", "Tốc độ xử lý", "Thời gian chạy toàn pipeline; thời gian trung bình mỗi câu hỏi",
         f"{len(ctx.OUT)} company-year; bộ câu hỏi của bộ dữ liệu",
         f"{C.vn(ctx.D['pipeline_ms'] / 1000, 2)} s" + (f"; {C.vn(qa_ms, 1)} ms/câu" if qa_ms else ""),
         "Mục tiêu < 10 s; < 3 s/câu", "Đo trên máy đang chạy; phụ thuộc phần cứng"],
    ]
    df = pd.DataFrame(rows, columns=["KPI", "Đo gì", "Công thức / cách xác định", "Tập dữ liệu dùng để đo", "Kết quả",
                                     "Baseline / cơ sở so sánh", "Giới hạn"])
    if not tech():   # bản gọn; bật chi tiết kỹ thuật để xem công thức, tập dữ liệu, giới hạn
        df = df[["KPI", "Đo gì", "Kết quả", "Baseline / cơ sở so sánh"]].rename(
            columns={"Baseline / cơ sở so sánh": "Mục tiêu / so sánh"})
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
        st.subheader("Kết quả có phải do khớp quá mức (overfit)?")
        n, L, Z = R["so_nhan"], R["loo"], R["nhieu_10pct"]
        lm = L["metrics"]
        c = st.columns(3)
        c[0].metric("Ngoài mẫu (bỏ-một)", f"{L['dung']}/{n} nhãn")
        c[0].caption(f"F1 {C.vn(lm['f1'], 2)} · Ca rủi ro cao {lm['hc_hit']}/{lm['hc_total']} · Đúng mức {lm['severity_exact']}/{n}"
                     + (": mỗi lần bỏ 1 nhãn, dò lại 10 ngưỡng chính trên 17 nhãn còn lại rồi chấm nhãn bị bỏ ra" if tech() else ""))
        c[1].metric("Nhiễu cả 34 ngưỡng ±10%", f"{C.vn(Z['ty_le_giu_18'] * 100, 0)}% giữ {n}/{n}")
        c[1].caption(f"{Z['so_lan']} lần chạy · F1 thấp nhất {C.vn(Z['f1_min'], 2)} · Trung vị {C.vn(Z['f1_trung_vi'], 2)}")
        B = pd.DataFrame(R["bien_an_toan"])
        narrow = B.nsmallest(1, "ty_le_thang_an_toan").iloc[0]
        c[2].metric("Biên an toàn hẹp nhất", f"{C.vn(narrow.ty_le_thang_an_toan * 100, 0)}% thang")
        c[2].caption(f"{th_label(narrow.label)}: {C.vn(narrow.an_toan_tu, 2)} → {C.vn(narrow.an_toan_den, 2)} vẫn đúng {n}/{n}")
        tb = pd.DataFrame({"Ngưỡng": B.label.map(th_label), "Gốc": B.goc.map(lambda v: C.vn(v, 2)),
                           f"Khoảng vẫn đúng {n}/{n}": [f"{C.vn(a, 2)} → {C.vn(b, 2)}" for a, b in zip(B.an_toan_tu, B.an_toan_den)],
                           "Phần thang an toàn": B.ty_le_thang_an_toan.map(lambda v: f"{C.vn(v * 100, 0)}%")})
        if tech():   # bản gọn: chỉ 3 ô kết quả; bảng biên an toàn từng ngưỡng hiện khi bật chi tiết kỹ thuật
            tb.insert(0, "Mã", B.key)
            st.dataframe(tb, hide_index=True, width="stretch")
        bl = L.get("baselines_f1") or {}
        tcap("Mọi số trên chấm lại trên cùng 18 nhãn mẫu; ít nhãn nên khoảng tin cậy rộng; cần một bộ dữ liệu "
                   "độc lập để đo khách quan." + (f" Để so sánh: F1 của 3 phương án đơn giản {C.vn(min(bl.values()), 2)}–"
                                                 f"{C.vn(max(bl.values()), 2)}." if bl else "")
                   + (f" Tạo lúc {R['tao_luc']} bằng tools/robustness_study.py ({R['so_lan_chay_engine']} lần chạy engine)." if tech() else ""))
        if tech():
            with st.expander("Từng lần kiểm định bỏ-một"):
                fd = pd.DataFrame(L["folds"])
                st.dataframe(fd.drop(columns=["nguong"]).rename(columns={
                    "company_id": "DN", "fiscal_year": "Năm", "nhan": "Nhãn mẫu", "du_doan_ngoai_mau": "Dự đoán ngoài mẫu",
                    "dung": "Đúng", "so_nguong_khac_goc": "Số ngưỡng dò lại khác gốc"}), hide_index=True, width="stretch")


def page_kpi():
    hero("KPI & xuất file", "Chấm lại trên bộ dữ liệu đang chọn")
    gaps_notice()
    cs, ae, tr, G = ctx.D["calc"], ctx.D["alerts"], ctx.D["trace"], ctx.D["qa_graded"]
    T = tech()
    k = st.columns(3) + st.columns(3)   # 2 hàng × 3 ô: 6 ô một hàng cắt cụt cả số ở màn hình 1366px
    # 6 ô hẹp: tên KPI chính thức (tiếng Anh) bị cắt, nên bản gọn dùng tên tiếng Việt ngắn; bảng bên dưới vẫn ghi tên chính thức
    short = {"Calculation Accuracy": "Độ đúng chỉ tiêu", "Numerical QA Accuracy": "Độ đúng hỏi đáp",
             "Alert Precision / Recall": "Cảnh báo đúng", "Alert P/R/F1": "Cảnh báo đúng",
             "High/Critical Recall": "Ca rủi ro cao", "Evidence Traceability": "Truy vết", "Latency": "Tốc độ"}
    kl = (lambda n: n) if T else (lambda n: short.get(n, n))
    put = lambda i, lab, val, note: k[i].markdown(tile(kl(lab), val, note), unsafe_allow_html=True)
    if cs:
        put(0, "Calculation Accuracy", f"{cs['match_template']}/{cs['cells_template']}",
            "Ô chỉ tiêu template trong sai số theo đơn vị, so với metrics mẫu" if T else "Ô chỉ tiêu khớp đáp án mẫu")
    else:
        put(0, "Calculation Accuracy", "Chưa chấm", "Không có reference_metrics")
    if G is not None and "correct" in G:
        put(1, "Numerical QA Accuracy", f"{int(G.correct.sum())}/{len(G)}",
            "So với đáp án tham chiếu" if T else "Câu trả lời khớp đáp án mẫu")
    else:
        put(1, "Numerical QA Accuracy", "Chưa chấm", "Không có answer_key")
    if ae:
        o = ae["ours"]["alert_detection"]
        put(2, "Alert Precision / Recall", f"{C.vn(o['precision'], 2)} / {C.vn(o['recall'], 2)}",
            f"F1 {C.vn(o['f1'], 2)} · {ae['labels_n']} nhãn mẫu (in-sample)" if T
            else f"Precision / Recall · F1 {C.vn(o['f1'], 2)} · {ae['labels_n']} nhãn mẫu")
        put(3, "High/Critical Recall", f"{o['hc_hit']}/{o['hc_total']}",
            "Ca HIGH/CRITICAL được xếp đúng ≥ HIGH (in-sample)" if T else "Ca rủi ro cao không bị bỏ sót")
    else:
        put(2, "Alert P/R/F1", "Chưa chấm", "Không có scenario_labels")
        put(3, "High/Critical Recall", "Chưa chấm", "")
    put(4, "Evidence Traceability", f"{tr['resolvable']}/{tr['cells']}",
        "Ô bằng chứng có trong bộ dữ liệu và có giá trị" if T else "Bằng chứng trỏ đúng ô dữ liệu gốc")
    qa_ms = G.processing_time_ms.mean() if G is not None else None
    put(5, "Latency", f"{C.vn(ctx.D['pipeline_ms'] / 1000, 2)} s",
        (f"Toàn pipeline {len(ctx.OUT)} company-year" if T else f"{len(ctx.OUT)} báo cáo")
        + (f" · QA {C.vn(qa_ms, 1)} ms/câu" if qa_ms else ""))
    st.write("")

    with glass("kpi_def"):
        kpi_definition_table(cs, ae, tr, G, qa_ms)
    qa_section()

    if ae:
        st.write("")
        with glass("kpi_base"):
            st.subheader(f"So với phương án đơn giản trên {ae['labels_n']} nhãn mẫu (in-sample)")
            rows = [{"Phương án": C.KP.BASELINE_NAMES[kname], "Precision": b["precision"], "Recall": b["recall"], "F1": b["f1"],
                     "High/Critical Recall": b["high_critical_recall"]} for kname, b in ae["baselines"].items()]
            o = ae["ours"]["alert_detection"]
            rows.append({"Phương án": "Hệ thống đề xuất", "Precision": o["precision"], "Recall": o["recall"], "F1": o["f1"],
                         "High/Critical Recall": o["high_critical_recall"]})
            bt = pd.DataFrame(rows)
            # bảng và biểu đồ xếp chồng, mỗi cái rộng hết khung (đặt cạnh nhau thì bảng mất cột, nhãn biểu đồ bị cắt)
            ca = cb = st.container()
            if tech():   # bản gọn: chỉ biểu đồ (cùng số với bảng)
                ca.dataframe(bt.style.format({c: lambda v: C.vn(v, 2) for c in bt.columns[1:]})
                             .apply(lambda rw: [f"font-weight:700;background-color:{P['cobalt-soft']};color:{INK}" if rw["Phương án"] == "Hệ thống đề xuất"
                                                else "" for _ in rw], axis=1), hide_index=True, width="stretch")
            fig = go.Figure()
            for col, color in [("F1", COBALT), ("High/Critical Recall", TEAL)]:
                fig.add_trace(go.Bar(y=bt["Phương án"], x=bt[col], name=col, orientation="h",
                                     marker=dict(color=color, cornerradius=6), text=[C.vn(v, 2) for v in bt[col]],
                                     textposition="outside"))
            glassfig(fig, 300)
            fig.update_layout(barmode="group", margin=dict(l=8, r=40, t=10, b=8))
            fig.update_xaxes(range=[0, 1.15])
            fig.update_yaxes(automargin=True)
            show(fig, cb)
            if tech():
                st.caption("Baseline không sinh mức nghiêm trọng nên ca HIGH/CRITICAL được tính là bắt được nếu baseline có cảnh báo bất kỳ; "
                           "với hệ thống, ca chỉ được tính khi xếp đúng mức ≥ HIGH. Ngưỡng được hiệu chỉnh trên chính bộ nhãn này, "
                           "nên đây là kết quả trong mẫu; cần một bộ dữ liệu độc lập để đo khách quan.")

        robustness_panel()

    st.write("")
    val = ctx.D["validation"]
    if tech():
        with st.expander(f"Kiểm tra toàn vẹn dữ liệu: {int((val.status == 'PASS').sum())}/{len(val)} đạt", icon=":material/verified:"):
            summ = val.groupby("check").status.agg(lambda s: f"{(s == 'PASS').sum()}/{len(s)}").reset_index()
            st.dataframe(summ.rename(columns={"check": "Phép kiểm tra", "status": "Đạt"}), hide_index=True, width="stretch")
            bad = val[val.status != "PASS"]
            if len(bad):
                st.dataframe(bad, hide_index=True, width="stretch")
    if cs is not None and tech():
        with st.expander("Chi tiết Calculation Accuracy theo từng ô", icon=":material/table_view:"):
            det = ctx.D["calc_detail"]
            det = det[det.metric.isin(C.P.TEMPLATE_METRICS)]
            st.dataframe(det, hide_index=True, width="stretch")

    st.write("")
    with glass("kpi_export"):
        st.subheader("Xuất file theo template")
        d1, d2, d3 = st.columns(3)
        # tên nút ngắn cho khỏi bị cắt; kích thước tệp ghi ở dòng chú thích bên dưới
        d1.download_button("Kết quả phân tích", C.to_csv_bytes(ctx.D["sub"]), "alerts_output.csv", "text/csv",
                           type="primary", width="stretch", icon=":material/download:")
        d1.caption(f"alerts_output.csv · {len(ctx.D['sub'])} dòng × {ctx.D['sub'].shape[1]} cột")
        if ctx.D["qa_out"] is not None:
            d2.download_button("Câu trả lời hỏi đáp", C.to_csv_bytes(ctx.D["qa_out"]), "qa_answers.csv", "text/csv",
                               width="stretch", icon=":material/download:")
            d2.caption(f"qa_answers.csv · {len(ctx.D['qa_out'])} dòng × {ctx.D['qa_out'].shape[1]} cột")
        d3.download_button("Nhật ký kiểm chứng", C.to_csv_bytes(ctx.D["audit"]), "audit_trail.csv",
                           "text/csv", width="stretch", icon=":material/download:")
        d3.caption("audit_trail.csv · Verify, number-guard, tín hiệu")
        if not ctx.D["has"]["alerts_template"]:
            st.warning("Bộ dữ liệu không có alerts_template; tệp xuất dùng thứ tự cột mặc định của engine.")

    if not tech():   # bản gọn: bảng kết quả thô (mã gốc của template) chỉ hiện khi bật chi tiết kỹ thuật; tệp vẫn tải được ở trên
        return
    st.write("")
    with glass("kpi_tbl"):
        st.subheader("Bảng kết quả")
        f1, f2 = st.columns(2)
        fc = f1.multiselect("Doanh nghiệp", ctx.COS, placeholder="Tất cả doanh nghiệp")
        fy = f2.multiselect("Năm", ctx.YEARS, placeholder="Tất cả các năm")
        v = ctx.D["sub"]
        if fc:
            v = v[v.company_id.isin(fc)]
        if fy:
            v = v[v.fiscal_year.isin(fy)]
        st.dataframe(v, hide_index=True, width="stretch", height=420)
