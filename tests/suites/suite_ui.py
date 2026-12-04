"""Kiểm thử giao diện v3 bằng streamlit.testing (chạy trong tiến trình, không cần trình duyệt hay Internet).

- Mở đủ 7 màn hình (gồm Trang chủ) ở năm đầu và năm cuối của bộ dữ liệu: không có ngoại lệ.
- Trung tâm cảnh báo: chấp nhận ghi được nhật ký; bác bỏ thiếu lý do bị chặn.
- Trợ lý nổi (nút tròn góc phải dưới): mở/thu nhỏ khung; gõ câu hỏi tự do, hỏi nối tiếp nhớ ngữ cảnh, bấm gợi ý câu tiếp theo.
- What-if: nút «Về trung vị ngành» chạy được.
- Kiểm chứng: đổi ngưỡng rồi chạy lại engine.
Nhật ký quyết định ghi vào thư mục tạm, không đụng outputs/decision_log.csv.

Usage: python tests/suites/suite_ui.py [out.json]
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = Path(tempfile.mkdtemp(prefix="finreport_uitest_")) / "decision_log.csv"
os.environ["FINREPORT_LOG"] = str(LOG)
KEYF = LOG.with_name("gemini.json")          # key lưu trong thư mục tạm, không đụng key thật trên máy
os.environ["FINREPORT_KEYFILE"] = str(KEYF)
os.environ.pop("GEMINI_API_KEY", None)

from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(ROOT / "app" / "streamlit_app.py")
PAGES = ["Trang chủ", "Tổng quan ngành", "Hồ sơ doanh nghiệp", "Trung tâm cảnh báo", "What-if vốn lưu động",
         "Kiểm chứng", "KPI & xuất file"]
checks = []


def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  [OK]  " if ok else "  [LỖI] ") + name + (f" – {detail}" if detail and not ok else ""), flush=True)


def errs(at):
    return [str(x.value)[:300] for x in at.exception]


def btn(at, label):
    hits = [b for b in at.button if b.label == label]
    if not hits:
        raise AssertionError(f"không thấy nút {label!r}")
    return hits[0]


at = AppTest.from_file(APP, default_timeout=180)
at.query_params["data"] = "synthetic"   # bộ giả lập: có đáp án mẫu (mặc định là dữ liệu thật)
at.run()
check("Khởi động app", not at.exception, "; ".join(errs(at)))
years = [int(y) for y in at.selectbox(key="year").options]

for y in [years[0], years[-1]]:
    for p in PAGES:
        at.session_state["page"] = p
        at.session_state["year"] = y
        at.run()
        check(f"{p} · {y}", not at.exception, "; ".join(errs(at)))
# KPI: khối độ vững (đọc outputs/robustness.json) hiện khi kết quả khớp bộ dữ liệu đang chọn
at.session_state["page"] = "KPI & xuất file"
at.run()
rob = ROOT / "outputs" / "robustness.json"
shown = any(m.label == "Ngoài mẫu (bỏ-một)" for m in at.metric)
check("KPI: hiện khối độ vững (kiểm định bỏ-một, nhiễu ngưỡng, biên an toàn)", not at.exception and (shown or not rob.exists()),
      f"có tệp={rob.exists()}, hiện={shown}; " + "; ".join(errs(at)))

# ---- Trung tâm cảnh báo: quyết định
at.session_state["page"] = "Trung tâm cảnh báo"
at.session_state["year"] = years[-1]
at.run()
btn(at, "Chấp nhận cảnh báo").click()
at.run()
n1 = len(LOG.read_text(encoding="utf-8-sig").strip().splitlines()) - 1 if LOG.exists() else 0
check("Chấp nhận cảnh báo ghi 1 dòng nhật ký", not at.exception and n1 == 1, f"{n1} dòng; " + "; ".join(errs(at)))
btn(at, "Bác bỏ").click()
at.run()
n2 = len(LOG.read_text(encoding="utf-8-sig").strip().splitlines()) - 1 if LOG.exists() else 0
blocked = any("Cần nhập lý do" in str(x.value) for x in at.error)
check("Bác bỏ thiếu lý do bị chặn", blocked and n2 == n1, f"{n2} dòng, thông báo chặn: {blocked}")

# ---- Trợ lý nổi: nút tròn góc phải dưới mở/đóng khung trò chuyện, có ở mọi màn hình
at.session_state["page"] = "Tổng quan ngành"
at.run()
closed = len(at.chat_input) == 0
at.button(key="chat_fab").click().run()
opened = len(at.chat_input) == 1
at.button(key="chat_close").click().run()
check("Trợ lý nổi: nút tròn mở và thu nhỏ khung trò chuyện", not at.exception and closed and opened and len(at.chat_input) == 0,
      f"đóng={closed}, mở={opened}; " + "; ".join(errs(at)))
at.session_state["page"] = "Hồ sơ doanh nghiệp"
at.run()
cid0 = at.session_state["co"]
btn(at, f"Hỏi trợ lý về {cid0}").click().run()
asked = len(at.chat_input) == 1 and any(f"Gợi ý cải thiện cho {cid0}" in str(m.value) for m in at.markdown)
check("Hồ sơ DN: nút «Hỏi trợ lý» mở khung và gửi câu hỏi", not at.exception and asked, "; ".join(errs(at)))
btn(at, "Cuộc trò chuyện mới").click().run()

# ---- Hỏi đáp tự do (trong khung trò chuyện, mở từ nút tròn ở màn hình bất kỳ)
at.session_state["page"] = "What-if vốn lưu động"
at.run()
at.session_state["chat_open"] = True   # khung đang mở sẵn từ bài trước; đặt lại cho chắc
at.run()
at.chat_input[0].set_value("So sánh tình hình tài chính C001 và C012 năm 2025").run()
answered = any("C001" in str(m.value) for m in at.markdown)
check("Chatbot: câu hỏi gõ tự do trả lời được", not at.exception and answered, "; ".join(errs(at)))
at.chat_input[0].set_value("điểm mạnh và điểm yếu của C012").run()
at.chat_input[0].set_value("nên làm gì để cải thiện?").run()
ctx_ok = any("Gợi ý cải thiện cho C012" in str(m.value) for m in at.markdown)
check("Chatbot: câu nối tiếp nhớ doanh nghiệp của câu trước", not at.exception and ctx_ok, "; ".join(errs(at)))
sug = [b for b in at.button if str(b.key or "").startswith("sug_")]
if sug:
    n0 = len(at.session_state["chat_hist"])
    sug[0].click().run()
check("Chatbot: bấm gợi ý câu hỏi tiếp", not at.exception and sug and len(at.session_state["chat_hist"]) == n0 + 2,
      "; ".join(errs(at)))
# câu lạ: hiện 3 nút «Có phải bạn muốn hỏi…», ghi vào nhật ký câu chưa hiểu (thư mục tạm của bài test)
UNK = LOG.with_name("cau_chua_hieu.csv")
btn(at, "Cuộc trò chuyện mới").click().run()
at.chat_input[0].set_value("abc xyz qwe").run()
sug = [b for b in at.button if str(b.key or "").startswith("sug_")]
logged = UNK.exists() and "abc xyz qwe" in UNK.read_text(encoding="utf-8-sig")
check("Chatbot: câu chưa nhận ra có 3 gợi ý và được ghi nhật ký", not at.exception and len(sug) == 3 and logged,
      f"{len(sug)} gợi ý; ghi nhật ký={logged}; " + "; ".join(errs(at)))
# câu hỏi hướng dẫn sử dụng app (bot luật, offline)
at.chat_input[0].set_value("Làm sao để đổi ngưỡng cảnh báo?").run()
guide = any("Chạy lại engine với ngưỡng mới" in str(m.value) for m in at.markdown)
check("Chatbot: hướng dẫn sử dụng app (đổi ngưỡng)", not at.exception and guide, "; ".join(errs(at)))
# trợ lý mở rộng bật nhưng không gọi được API (cổng đóng trên máy, không ra mạng): app không lỗi, trợ lý luật trả lời kèm ghi chú
os.environ["GEMINI_BASE_URL"] = "http://127.0.0.1:9"
at.session_state["llm_on"] = True
at.run()
at.text_input(key="llm_key_in").input("khoa-gia-de-kiem-thu").run()
status = any("Chưa kết nối được Gemini" in str(m.value) for m in at.markdown)
check("Trợ lý mở rộng: nhập key thì tự kiểm tra kết nối và báo trạng thái", not at.exception and status,
      f"báo trạng thái={status}; " + "; ".join(errs(at)))
# tải lại trang (F5) = phiên mới: key và công tắc được nạp lại từ tệp đã lưu
at2 = AppTest.from_file(APP, default_timeout=180)
at2.query_params["data"] = "synthetic"   # bộ giả lập: có đáp án mẫu (mặc định là dữ liệu thật)
at2.run()
kept = at2.session_state["gemini_key"] == "khoa-gia-de-kiem-thu" and bool(at2.session_state["llm_on"]) if KEYF.exists() else False
check("Trợ lý mở rộng: key được ghi nhớ sau khi tải lại trang (F5)", not at2.exception and kept,
      f"tệp={KEYF.exists()}; " + "; ".join(errs(at2)))
at.chat_input[0].set_value("DSO của C003 năm 2024").run()
note = any("Trợ lý mở rộng không dùng được" in str(c.value) for c in at.caption)
rule = any("C003" in str(m.value) for m in at.markdown)
check("Trợ lý mở rộng lỗi kết nối: tự dùng trợ lý luật, có ghi chú, không lỗi", not at.exception and note and rule,
      f"ghi chú={note}, trả lời={rule}; " + "; ".join(errs(at)))
btn(at, "Xóa key đã lưu trên máy").click().run()
check("Trợ lý mở rộng: xóa key đã lưu", not at.exception and not KEYF.exists(), "; ".join(errs(at)))
at.session_state["llm_on"] = False
os.environ.pop("GEMINI_BASE_URL", None)

# ---- What-if
at.session_state["page"] = "What-if vốn lưu động"
at.run()
btn(at, "Về trung vị ngành").click()
at.run()
check("What-if: về trung vị ngành", not at.exception, "; ".join(errs(at)))

# ---- Kiểm chứng: đổi ngưỡng
at.session_state["page"] = "Kiểm chứng"
at.run()
at.select_slider(key="th_cfo_ni").set_value(1.2)
btn(at, "Chạy lại engine với ngưỡng mới").click()
at.run()
ran = any(m.label == "Số doanh nghiệp-năm đổi kết quả" for m in at.metric)
check("Kiểm chứng: đổi ngưỡng và chạy lại engine", not at.exception and ran, "; ".join(errs(at)))
# ngưỡng nằm trong khối «Tất cả 34 ngưỡng» (ICR bậc nghiêm trọng) cũng đổi được và được liệt kê trong kết quả
n_sl = len([s for s in at.select_slider if str(s.key).startswith("th_")])
at.select_slider(key="th_icr_crit").set_value(5.0)
btn(at, "Chạy lại engine với ngưỡng mới").click()
at.run()
shown = any("ICR dưới" in m.value for m in at.markdown if "Ngưỡng đã đổi" in m.value)
check("Kiểm chứng: hiện đủ 34 thanh ngưỡng, đổi ngưỡng trong khối mở rộng rồi chạy lại",
      not at.exception and n_sl == 34 and shown, f"{n_sl} thanh; liệt kê={shown}; " + "; ".join(errs(at)))

# ---- Doanh nghiệp dùng chung giữa các màn hình
at.session_state["page"] = "Hồ sơ doanh nghiệp"
at.run()
at.selectbox(key="pick_co").set_value("C005").run()
same = {}
for p, k in [("What-if vốn lưu động", "pick_wi"), ("Kiểm chứng", "pick_ver"), ("Trung tâm cảnh báo", "pick_al")]:
    at.session_state["page"] = p
    if p == "Trung tâm cảnh báo":
        at.session_state["amin"] = "Tất cả"
    at.run()
    same[p] = at.selectbox(key=k).value
check("Doanh nghiệp chọn ở Hồ sơ được giữ ở What-if, Kiểm chứng, Cảnh báo",
      not at.exception and all(v == "C005" for v in same.values()), str(same) + "; ".join(errs(at)))

# ---- Tổng quan: ô chọn + nút luôn hiện; nút mở hồ sơ đúng doanh nghiệp
at.session_state["page"] = "Tổng quan ngành"
at.run()
at.selectbox(key="pick_ov").set_value("C003").run()
btn(at, "Mở hồ sơ C003").click()
at.run()
check("Tổng quan: chọn C003 rồi bấm «Mở hồ sơ» mở đúng hồ sơ",
      not at.exception and at.session_state["page"] == "Hồ sơ doanh nghiệp" and at.selectbox(key="pick_co").value == "C003",
      "; ".join(errs(at)))
btn(at, "Chạy what-if vốn lưu động").click()
at.run()
check("Hồ sơ: nút «Chạy what-if» trên thanh hành động mở What-if cùng doanh nghiệp",
      not at.exception and at.session_state["page"] == "What-if vốn lưu động" and at.selectbox(key="pick_wi").value == "C003",
      "; ".join(errs(at)))

# ---- What-if (select_slider) chạy với mọi doanh nghiệp, cả năm đầu và năm cuối, kể cả nút «Về trung vị ngành»
bad = []
at.session_state["page"] = "What-if vốn lưu động"
for y in [years[0], years[-1]]:
    at.session_state["year"] = y
    at.run()
    for c in at.selectbox(key="pick_wi").options:
        cid = c.split(" · ")[0]
        at.selectbox(key="pick_wi").set_value(cid).run()
        if not at.exception:
            mids = [b for b in at.button if b.label == "Về trung vị ngành"]
            if mids:
                mids[0].click().run()
        if at.exception:
            bad.append(f"{cid} {y}: " + "; ".join(errs(at)))
            break
check("What-if: mọi doanh nghiệp × năm đầu/cuối, kể cả «Về trung vị ngành»", not bad, "; ".join(bad))
at.session_state["year"] = years[-1]

# ---- Bật «Hiện chi tiết kỹ thuật»: mọi màn hình vẫn chạy (đã có nhật ký và kết quả kiểm chứng trong phiên)
at.session_state["tech"] = True
for p in PAGES:
    at.session_state["page"] = p
    at.run()
    check(f"Chi tiết kỹ thuật · {p}", not at.exception, "; ".join(errs(at)))

# ---- Giao diện tiếng Anh (?lang=en / nút Ngôn ngữ): mọi màn hình chạy ở cả bản gọn và chi tiết kỹ thuật, chữ và số đổi theo
VI_CHARS = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
# Phiên mới với lang=en ngay từ đầu (như mở ?lang=en). AppTest gọi format_func của radio ngoài phiên script (T() khi đó
# không đọc được session_state nên trả tiếng Việt), vì vậy ép ngôn ngữ bằng i18n._OVERRIDE trong lúc kiểm.
import i18n  # noqa: E402

i18n._OVERRIDE = "en"
at = AppTest.from_file(APP, default_timeout=180)
at.query_params["data"] = "synthetic"   # bộ giả lập: có đáp án mẫu (mặc định là dữ liệu thật)
at.session_state["lang"] = "en"
at.run()
check("English: khởi động phiên tiếng Anh", not at.exception, "; ".join(errs(at)))
for tech in (False, True):
    at.session_state["tech"] = tech
    for p in PAGES:
        at.session_state["page"] = p
        at.run()
        check(f"English · {'chi tiết' if tech else 'gọn'} · {p}", not at.exception, "; ".join(errs(at)))
at.session_state["tech"] = False
at.session_state["page"] = "Tổng quan ngành"
at.run()
subs = [str(s.value) for s in at.subheader]
vi_left = [s for s in subs if VI_CHARS & set(s.lower())]
check("English: tiêu đề mục ở Tổng quan ngành là tiếng Anh", not at.exception and subs and not vi_left, f"còn tiếng Việt: {vi_left}")
at.session_state["page"] = "Trung tâm cảnh báo"
at.session_state["amin"] = "Tất cả"
at.run()
items = [str(m.value) for m in at.markdown if str(m.value).startswith("- ")]   # các ý nhận xét của engine
vi_items = [s for s in items if VI_CHARS & set(s.lower())]
check("English: Trung tâm cảnh báo có nút và nhận xét tiếng Anh",
      not at.exception and any(b.label == "Accept alert" for b in at.button) and items and not vi_items,
      f"{len(items)} ý, còn tiếng Việt: {vi_items[:2]}; " + "; ".join(errs(at)))
i18n._OVERRIDE = None

# ---- Bộ dữ liệu thật (datapack_real, mở bằng ?data=real): bộ ngưỡng TH_VN, nhãn dữ liệu thật, lọc ngành, 7 màn hình
if (ROOT / "datapack_real" / "data" / "income_statement.csv").exists():
    at = AppTest.from_file(APP, default_timeout=300)
    at.query_params["data"] = "real"
    at.run()
    check("Dữ liệu thật: mở bằng ?data=real, hiện nhãn dữ liệu thật",
          not at.exception and any("DỮ LIỆU THẬT" in str(m.value) for m in at.markdown), "; ".join(errs(at)))
    for ind in ("Tất cả", "Xây dựng và Vật liệu"):
        at.session_state["industry"] = ind
        for p in PAGES:
            at.session_state["page"] = p
            at.run()
            check(f"Dữ liệu thật · {ind} · {p}", not at.exception, "; ".join(errs(at)))
    at.session_state["industry"] = "Tất cả"
    at.session_state["page"] = "Tổng quan ngành"
    at.session_state["ov_list"] = "profitable"
    at.run()
    rs = [d.value for d in at.dataframe]
    rs = rs[0].data if rs and hasattr(rs[0], "data") else (rs[0] if rs else None)
    if (ROOT / "datapack_real" / "reference" / "scorecard_scores.csv").exists():   # scorecard vòng 4: xếp theo xác suất
        pr = rs["probability_12m"].dropna() if rs is not None and "probability_12m" in rs else None
        check("Dữ liệu thật: danh sách DN có lãi xếp theo xác suất scorecard giảm dần, DN ngoài phạm vi xuống cuối",
              not at.exception and pr is not None and len(pr) > 0 and pr.is_monotonic_decreasing
              and rs["probability_12m"].notna().iloc[:len(pr)].all(), "; ".join(errs(at)))
        at.session_state["page"] = "Hồ sơ doanh nghiệp"
        at.run()
        ms = [str(m.value) for m in at.markdown]
        lead = [i for i, v in enumerate(ms) if any(k in v for k in ("Scorecard:", "Lỗ ròng năm", "Đang bị sàn xử lý"))]
        sev = [i for i, v in enumerate(ms) if 'class="banner"' in v and 'class="chip"' in v]
        check("Dữ liệu thật: hồ sơ doanh nghiệp đặt tín hiệu chính (lỗ ròng / scorecard) trên mức cảnh báo",
              not at.exception and lead and sev and lead[0] < sev[0], "; ".join(errs(at)))
        at.session_state["page"] = "Tổng quan ngành"
        at.run()
        check("Dữ liệu thật: tổng quan có khung hướng dẫn đọc kết quả, danh sách mặc định Nên xem trước",
              not at.exception and any("theo thứ tự này" in str(m.value) for m in at.markdown)
              and at.session_state["ov_list"] == "profitable", "; ".join(errs(at)))
    else:
        check("Dữ liệu thật: danh sách DN có lãi xếp theo điểm rủi ro giảm dần",
              not at.exception and rs is not None and "risk_score" in rs and rs.risk_score.is_monotonic_decreasing,
              "; ".join(errs(at)))
    at.session_state["page"] = "KPI & xuất file"
    at.run()
    check("Dữ liệu thật: trang KPI hiện kết quả so với quyết định của sàn",
          not at.exception and any("AUC" in m.label for m in at.metric)
          and any("Scorecard" in m.label for m in at.metric), "; ".join(errs(at)))
    at.session_state["page"] = "Kiểm chứng"
    at.run()
    icr = [s.label for s in at.select_slider if "ICR dưới mức này là gánh nặng lãi vay" in s.label]
    check("Dữ liệu thật: trang Kiểm chứng lấy gốc từ bộ ngưỡng TH_VN (ICR 3)", icr and icr[0].endswith("3,00"), str(icr))

ok = sum(c["ok"] for c in checks)
out = {"ui_smoke": f"{ok}/{len(checks)}", "checks": checks}
print(f"\nKết quả: {ok}/{len(checks)}")
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
sys.exit(0 if ok == len(checks) else 1)
