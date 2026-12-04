"""Màn hình Tổng quan ngành."""
from __future__ import annotations

import streamlit as st

import core as C
import ctx
from i18n import T
from ui.components import chip, co_highlight, co_select, co_table_cb, e, gaps_notice, glass, go_to, health, hero, risk_space_3d, show, stat3d, tcap, tech
from ui.theme import COBALT, HEALTHS, P, SEV_GRAD, SEV_STYLE


MAX_IDS = 12    # mã doanh nghiệp liệt kê trên mỗi thẻ sức khỏe
MAX_HEAT = 25   # số dòng tối đa của bản đồ mức cảnh báo


# ======================================================================================
# 1. Tổng quan ngành
# ======================================================================================
def real_guide(cur):
    """Dữ liệu thật: nói rõ nên tin tín hiệu nào trước, theo các kiểm tra ngoài mẫu (docs/round4-results.md)."""
    sc = ctx.D.get("scorecard")
    ev = (sc or {}).get("meta", {}).get("engine_new_companies")
    if not (ctx.D.get("real") and ev and "net_income_vnd_mn" in cur.columns):
        return
    pct = lambda x: C.vn(x * 100, 0) + " %"  # noqa: E731
    n_loss = int((cur.net_income_vnd_mn < 0).sum())
    st.markdown(
        '<div class="banner" style="--acc:var(--teal)"><b>' + T("Đọc kết quả trên dữ liệu thật theo thứ tự này") + '</b>'
        '<ol class="reasons">'
        f'<li>{T("<b>Lỗ ròng</b> là tín hiệu mạnh nhất: {n} DN năm {y}. Trong kiểm tra trên khoảng 1.000 DN mới, quy tắc này đúng {p} số lần.", n=n_loss, y=ctx.Y, p=pct(ev["net_loss_precision"]))}</li>'
        f'<li>{T("Với <b>DN đang có lãi</b>, dùng danh sách <b>Nên xem trước</b> bên phải, xếp theo xác suất bị sàn xử lý trong 12 tháng.")}</li>'
        f'<li>{T("<b>Mức cảnh báo</b> (CRITICAL, HIGH…) là tín hiệu phụ: CRITICAL bắt {r} số ca nhưng gắn cho {f} số DN và chỉ đúng {p} số lần.", r=pct(ev["critical_recall"]), f=pct(ev["critical_flagged_share"]), p=pct(ev["critical_precision"]))}</li>'
        '</ol></div>', unsafe_allow_html=True)


def page_overview():
    cur = ctx.FULL[ctx.FULL.fiscal_year == ctx.Y].sort_values("priority_rank")
    hero(T("Tổng quan ngành · {y}", y=ctx.Y), T("Sức khỏe tài chính ngành"),
         T("{n} doanh nghiệp", n=len(ctx.COS)) + f" · {ctx.YEARS[0]}–{ctx.YEARS[-1]}")
    gaps_notice()
    real_guide(cur)
    cols = st.columns(5)
    for col, h in zip(cols, HEALTHS):
        ids = cur[cur.predicted_overall_health == h].company_id.tolist()
        shown = " · ".join(ids[:MAX_IDS]) + (T(" · +{n} DN khác", n=len(ids) - MAX_IDS) if len(ids) > MAX_IDS else "")
        col.markdown(stat3d(f"{h} · {C.HEALTH_VI[h]}" if tech() else C.HEALTH_VI[h], len(ids), shown or "—",
                            C.HEALTH_COLOR[h]), unsafe_allow_html=True)
    n_alert = int((cur.predicted_severity.map(C.SEV_N) >= 1).sum())
    cols[4].markdown(stat3d(T("Cảnh báo ≥ MEDIUM") if tech() else T("Có cảnh báo"), f"{n_alert}/{len(cur)}",
                            f"CRITICAL {int((cur.predicted_severity == 'CRITICAL').sum())} · "
                            f"HIGH {int((cur.predicted_severity == 'HIGH').sum())}", COBALT), unsafe_allow_html=True)
    st.write("")

    left, right = st.columns([3, 2], gap="medium")
    with left, glass("ov_heat"):
        st.subheader(T("Bản đồ mức cảnh báo"))
        hm = ctx.FULL.pivot(index="company_id", columns="fiscal_year", values="predicted_severity").reindex(cur.company_id)
        n_all = len(hm)
        hm = hm.head(MAX_HEAT)   # nhiều doanh nghiệp (bộ dữ liệu thật): chỉ hiện nhóm ưu tiên cao nhất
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
        st.markdown(f'<div class="hmwrap"><table class="hm"><thead><tr><th class="l">{T("Doanh nghiệp")}</th>{th}'
                    + (f'<th class="l">{T("Sức khỏe {y}", y=ctx.Y)}</th>' if tech() else '') +
                    f'</tr></thead><tbody>{body}</tbody></table></div>', unsafe_allow_html=True)
        st.markdown(" ".join(chip(s) for s in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]) +
                    f'<span class="small"> · {T("xếp theo thứ tự ưu tiên năm {y}", y=ctx.Y)}</span>', unsafe_allow_html=True)
        if n_all > MAX_HEAT:
            tcap(T("Hiện {n}/{m} doanh nghiệp ưu tiên cao nhất; lọc theo ngành ở thanh bên để xem nhóm khác.", n=MAX_HEAT, m=n_all))
    with right, glass("ov_prio"):
        st.subheader(T("Nên xem trước {y}", y=ctx.Y) if ctx.D.get("real") else T("Ưu tiên xem xét {y}", y=ctx.Y))
        # Dữ liệu thật: lỗ ròng tự nó đã là tín hiệu mạnh. Chế độ «đang có lãi» xếp riêng các DN có lãi theo điểm rủi ro,
        # là chỗ điểm rủi ro cho thêm thông tin (docs/case-study.md); bảng mặc định vẫn xếp theo mức cảnh báo.
        prof_mode, lst = False, cur
        if ctx.D.get("real") and "net_income_vnd_mn" in cur.columns:
            mode = st.segmented_control(
                T("Danh sách"), ["profitable", "loss", "all"], key="ov_list", default="profitable", label_visibility="collapsed",
                format_func=lambda v: {"profitable": T("Nên xem trước: DN có lãi"), "loss": T("Đang lỗ ròng"),
                                       "all": T("Tất cả theo mức cảnh báo")}[v]) or "profitable"
            prof_mode = mode == "profitable"
            if mode == "loss":   # tín hiệu mạnh nhất trên dữ liệu thật; trong nhóm này xếp theo điểm rủi ro
                lst = cur[cur.net_income_vnd_mn < 0].sort_values("risk_score", ascending=False)
                tcap(T("{n} DN lỗ ròng năm {y}: nhóm có tỷ lệ bị sàn xử lý cao nhất.", n=len(lst), y=ctx.Y))
            if prof_mode:
                lst = cur[cur.net_income_vnd_mn >= 0].sort_values("risk_score", ascending=False)
                sc = ctx.D.get("scorecard")
                if sc:   # scorecard vòng 4 (docs/round4-results.md): xếp theo xác suất, DN đang bị sàn xử lý xuống cuối
                    s4 = sc["scores"][sc["scores"].fiscal_year == ctx.Y][["company_id", "probability_12m", "in_population"]]
                    lst = lst.merge(s4, on="company_id", how="left")
                    lst["probability_12m"] = lst.probability_12m.where(lst.in_population == 1)
                    lst = lst.sort_values(["probability_12m", "risk_score"], ascending=False, na_position="last")
                    tcap(T("{n} DN có lãi năm {y}, xếp theo xác suất bị sàn xử lý trong 12 tháng (scorecard kiểm tra trên "
                           "DN mới): danh sách nên xem trước, không phải kết luận.", n=len(lst), y=ctx.Y))
                else:
                    tcap(T("{n} DN có lãi năm {y}, xếp theo điểm rủi ro: danh sách nên xem trước, không phải kết luận.",
                           n=len(lst), y=ctx.Y))
        c_rank, c_lvl, c_co, c_scn = T("Hạng"), T("Mức"), T("DN"), T("Kịch bản")
        cols = ["priority_rank", "predicted_severity", "company_id", "predicted_primary_scenario", "risk_score"]
        if "probability_12m" in lst.columns:
            cols.append("probability_12m")
        pr = lst[cols].rename(
            columns={"priority_rank": c_rank, "predicted_severity": c_lvl, "company_id": c_co,
                     "predicted_primary_scenario": c_scn})
        if not tech():   # bản gọn: kịch bản tiếng Việt, bỏ cột điểm cho vừa khung (điểm vẫn có ở Trung tâm cảnh báo)
            pr[c_scn] = pr[c_scn].map(C.scen_vi)
            pr = pr.drop(columns=[c_rank] if ctx.D.get("real") and lst is not cur else ["risk_score", c_rank])   # danh sách lọc: giữ cột điểm
        # Luôn có ô chọn + 2 nút (không phụ thuộc ô vuông đầu dòng, vốn khó thấy với người mới)
        ids = pr[c_co].tolist()
        c = co_select(st, "ov", ids, label=T("Chọn doanh nghiệp để xem tiếp"))
        b1, b2 = st.columns(2)
        b1.button(T("Mở hồ sơ {cid}", cid=c), on_click=go_to, args=("Hồ sơ doanh nghiệp",), kwargs={"co": c},
                  width="stretch", icon=":material/domain:")
        b2.button(T("Xem cảnh báo {cid}", cid=c), on_click=go_to, args=("Trung tâm cảnh báo",),
                  kwargs={"co": c, "amin": "Tất cả"}, type="primary", width="stretch",
                  icon=":material/notifications_active:")
        k_sel = f"ov_sel_{ctx.Y}_{c}"   # khóa đổi theo doanh nghiệp để bảng không giữ dấu chọn cũ
        st.dataframe(pr.style.apply(co_highlight(pr), axis=1).map(SEV_STYLE, subset=[c_lvl]), hide_index=True,
                     width="stretch", on_select=co_table_cb(k_sel, ids), selection_mode="single-row", key=k_sel,
                     height=min(36 * len(pr) + 40, 560),
                     column_config={c_rank: st.column_config.NumberColumn(width=45),
                                    c_lvl: st.column_config.TextColumn(width=78),
                                    c_co: st.column_config.TextColumn(width=50),
                                    c_scn: st.column_config.TextColumn(width="large" if tech() else "medium"),
                                    "risk_score": st.column_config.ProgressColumn(T("Điểm rủi ro"), min_value=0.0, max_value=1.0,
                                                                                  format="%.2f", width=90),
                                    "probability_12m": st.column_config.NumberColumn(
                                        T("Xác suất 12 th."), format="percent", width=80,
                                        help=T("Scorecard vòng 4: xác suất bị sàn cảnh báo, kiểm soát, hạn chế giao dịch "
                                               "hoặc hủy niêm yết trong 12 tháng. Trống: DN đang bị sàn xử lý, ngoài "
                                               "phạm vi mô hình."))})
        tcap(T("Chọn ở ô phía trên, hoặc bấm ô vuông đầu một dòng trong bảng."))

    st.write("")
    with glass("ov_3d"):
        st.subheader(T("Không gian rủi ro 3D · {y}", y=ctx.Y))
        if tech():
            st.caption(T("Mỗi khối cầu là một doanh nghiệp: trục ngang là đòn bẩy (Nợ vay/TTS) và chất lượng dòng tiền "
                         "(CFO/Doanh thu), trục đứng là risk_score của engine; cầu càng lớn doanh thu càng cao. "
                         "Kéo để xoay, cuộn để phóng to, rê chuột để xem số."))
        else:
            st.caption(T("Càng lên cao càng rủi ro · Cầu càng lớn doanh thu càng lớn · Kéo để xoay."))
        show(risk_space_3d(cur))
