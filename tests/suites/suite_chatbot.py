"""Kiểm thử chatbot hỏi đáp (finreport/chatbot.py): loại câu mới, hội thoại nối tiếp nhớ ngữ cảnh, what-if bằng lời.

Chạy:  python tests/suites/suite_chatbot.py <DataPack> [outputs/test_chatbot.json]
Mỗi trường hợp kiểm tra loại câu (intent) và một chuỗi phải có trong tiêu đề/nội dung; what-if được đối chiếu với
app/core.whatif (cùng công thức với màn hình What-if).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "finreport"))
sys.path.insert(0, str(ROOT / "app"))
import core as C  # noqa: E402
from chatbot import ChatBot  # noqa: E402

dp = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "datapack"
D = C.run_all(dp)
bot = ChatBot(C.A.Asker(C.QA.QAEngine(dp), D["out"]), D["full"])
Y = D["years"][-1]

# mỗi hội thoại: danh sách (câu hỏi, intent mong đợi hoặc None, chuỗi phải có trong câu trả lời hoặc None)
CONVS = [
    [("xin chào", "INTRO", "trợ lý"), ("cảm ơn", "SMALLTALK", None)],
    [("bạn làm được gì?", "INTRO", "Mô phỏng")],
    [("DSO là gì", "DEFINITION", "thu được tiền"), ("của C012?", None, "C012"), ("còn năm 2023 thì sao", None, "2023")],
    [("CFO/LNST nghĩa là gì", "DEFINITION", "chất lượng lợi nhuận")],
    [("ngưỡng cảnh báo ICR", "THRESHOLDS", "INTEREST_BURDEN")],
    [("các ngưỡng của engine", "THRESHOLDS", "signals.TH")],
    [("danh sách doanh nghiệp", "COMPANY_LIST", "doanh nghiệp")],
    [("DSO của C003 năm 2024", None, "C003"), ("còn năm 2023?", None, "2023"), ("so với C001 thì sao", None, "C001"),
     ("vì sao?", "COMPANY_OVERVIEW", "C003")],
    [("tình hình tài chính C012", "COMPANY_OVERVIEW", "C012"), ("điểm mạnh và điểm yếu", "STRENGTHS", "Điểm yếu"),
     ("nên làm gì để cải thiện", "RECOMMEND", "giải phóng"), ("engine bật những tín hiệu nào", "SIGNALS", "tín hiệu"),
     ("nếu giảm DSO xuống 60 ngày thì sao", "WHATIF", "60,0")],
    [("điểm yếu của Đại Thành", "STRENGTHS", "Điểm yếu")],
    [("ưu điểm của C001", "STRENGTHS", "Điểm mạnh")],
    [("nếu C012 đưa DSO về trung vị ngành thì FCF thế nào", "WHATIF", "FCF")],
    [("giả sử C005 giảm số ngày tồn kho 20 ngày", "WHATIF", "tồn kho")],
    [("doanh nghiệp nào rủi ro nhất năm 2025", "RISK_RANKING", "C0"), ("vì sao?", "COMPANY_OVERVIEW", "Căn cứ")],
    [("ROE cao nhất năm 2024", "RANKING", "ROE"), ("thấp nhất thì sao", "RANKING", "thấp nhất năm 2024")],
    [("so sánh Tân Khải và Đại Thành", "COMPARE_OVERVIEW", "C001")],
    [("công ty nào lỗ năm 2024", "FILTER", "lỗ")],
    [("có nên đầu tư C012 không", None, "khuyến nghị")],
    [("giá cổ phiếu C001", "OUT_OF_SCOPE", None)],
    [("asdf qwerty", "HELP", None)],
    # 11/11/2026: câu dài không nêu doanh nghiệp không được mượn doanh nghiệp của câu trước
    [("ROE của C001 năm 2024", None, "C001"), ("Hệ thống của bạn có dùng AI không?", "ABOUT", "luật")],
    [("tình hình tài chính C003", "COMPANY_OVERVIEW", "C003"), ("tóm tắt ngành", "INDUSTRY_OVERVIEW", "toàn ngành")],
    [("So sánh C005 và C007", "COMPARE_OVERVIEW", "C005")],
    [("Có gian lận ở doanh nghiệp nào không?", None, "không kết luận gian lận")],
    # 11/11/2026 (đánh giá lần 3)
    [("Doanh nghiệp nào có nợ vay trên 40% tổng tài sản?", "FILTER", "Nợ vay / Tổng tài sản")],
    [("Biên lợi nhuận ròng của Hoàng Sơn năm 2023", None, "2023"), ("so với năm trước thì sao", "CHANGE_CALCULATION", "2022")],
    [("Hàng tồn kho của C004 tăng bao nhiêu?", "CHANGE_CALCULATION", "so với 2024")],
    [("Bao nhiêu doanh nghiệp có lãi năm 2025?", "FILTER", "dương")],
    [("Giải thích điểm rủi ro được tính thế nào", "DEFINITION", "trọng số")],
    [("xếp hạng doanh nghiệp theo ROE năm 2025", "RANKING", "Xếp 12")],
    # câu hỏi thường gặp về phương pháp
    [("Hệ thống cảnh báo dựa trên tiêu chí gì?", "ABOUT", "tín hiệu")],
    [("Làm sao hệ thống biết số liệu đúng?", "ABOUT", "Verify")],
    [("Hệ thống có thể sai không?", "ABOUT", "Number-guard")],
    [("Tại sao lại dùng trung vị mà không dùng trung bình?", "ABOUT", "trung vị")],
    [("Có những tín hiệu cảnh báo nào?", "SIGNAL_LIST", "17 tín hiệu")],
    [("Những chỉ tiêu nào được tính?", "METRIC_LIST", "18 chỉ tiêu")],
    [("Có bao nhiêu doanh nghiệp được cảnh báo năm 2024?", "SEVERITY_COUNT", "Năm 2024")],
    [("C012 lỗ bao nhiêu năm 2025?", None, "Lợi nhuận sau thuế")],
    [("Vòng quay tồn kho của C006", "RATIO_CALCULATION", "vòng")],
    [("Chu kỳ chuyển đổi tiền mặt của C003", "RATIO_CALCULATION", "DPO")],
    [("Kỳ phải trả bình quân của C004", None, "DPO")],
    [("C009 thuộc ngành gì?", "COMPANY_PROFILE", "C009")],
    [("Nếu lãi suất tăng thì doanh nghiệp nào bị ảnh hưởng nhất?", "RANKING", "ICR")],
    [("Doanh nghiệp nào phụ thuộc vào vay nợ nhiều nhất?", "RANKING", "Nợ vay")],
    [("C006 hoạt động thế nào trong 5 năm qua?", "COMPANY_YEARS", "2021")],
    [("Ngân hàng có nên cho C001 vay không?", None, "không đưa khuyến nghị")],
    [("thời tiết hôm nay thế nào", "OUT_OF_SCOPE", "ngoài phạm vi")],
    [("abc xyz qwe", "HELP", "Có phải bạn muốn hỏi")],
    # 14/11/2026: hướng dẫn sử dụng app (offline)
    [("App có những màn hình nào?", "GUIDE", "Kiểm chứng")],
    [("Làm sao để đổi ngưỡng cảnh báo?", "GUIDE", "Tất cả 34 ngưỡng")],
    [("Muốn sửa số liệu đầu vào thì làm thế nào?", "GUIDE", "Delete")],
    [("Xuất file kết quả ở đâu?", "GUIDE", "alerts_output.csv")],
    [("What-if dùng thế nào?", "GUIDE", "Về trung vị ngành")],
    [("Tình hình tài chính toàn ngành năm 2025", "INDUSTRY_OVERVIEW", "toàn ngành")],
]

checks, t_all = [], []
for conv in CONVS:
    ctx = {}
    for q, intent, must in conv:
        t0 = time.perf_counter()
        try:
            a, ctx = bot.respond(q, ctx)
            err = ""
        except Exception as ex:  # noqa: BLE001
            a, err = {"intent": "EXCEPTION", "title": repr(ex), "lines": [], "notes": [], "suggest": []}, repr(ex)
        ms = (time.perf_counter() - t0) * 1000
        t_all.append(ms)
        body = " ".join([a["title"], *a["lines"], *a.get("notes", [])]) + (a["table"].to_string() if a.get("table") is not None else "")
        ok = not err and (intent is None or a["intent"] == intent) and (must is None or must in body) and a["intent"] != "EXCEPTION"
        checks.append({"q": q, "ok": ok, "intent": a["intent"], "title": a["title"], "suggest": a.get("suggest", []),
                       "ms": round(ms, 1), "err": err})
        print(f"  [{'OK' if ok else 'XX'}]  {q}  →  {a['intent']} · {a['title'][:90]}")

# what-if bằng lời so với app/core.whatif
a, _ = bot.respond(f"nếu C012 giảm DSO xuống 60 ngày năm {Y}")
F = D["full"]
r = F[(F.company_id == "C012") & (F.fiscal_year == Y)].iloc[0]
w = C.whatif(r, 60.0, r.dio_end_days)
fcf_bot = a["table"].iloc[-1]["Mô phỏng"]
same = fcf_bot == C.vn(w["fcf1"])
checks.append({"q": "what-if khớp core.whatif", "ok": bool(same), "intent": a["intent"], "title": f"{fcf_bot} vs {C.vn(w['fcf1'])}",
               "suggest": [], "ms": 0, "err": ""})
print(f"  [{'OK' if same else 'XX'}]  what-if khớp core.whatif: {fcf_bot} vs {C.vn(w['fcf1'])}")

# what-if bằng lời: «giảm X ngày» là giảm thêm X ngày, «xuống X ngày» là mức mới (kiểm đúng số mục tiêu trong bảng)
def wi_target(q, row):
    a, _ = bot.respond(q)
    return a["table"].iloc[row]["Mô phỏng"] if a.get("table") is not None else None


for q, cid, col, row, exp in [("Nếu C012 giảm DSO 30 ngày thì sao", "C012", "dso_end_days", 0, lambda v: v - 30),
                              ("giả sử C005 giảm số ngày tồn kho 20 ngày", "C005", "dio_end_days", 1, lambda v: v - 20),
                              ("Nếu C012 giảm DSO xuống 60 ngày thì sao", "C012", "dso_end_days", 0, lambda v: 60.0),
                              ("Nếu C012 tăng số ngày tồn kho 10 ngày thì sao", "C012", "dio_end_days", 1, lambda v: v + 10)]:
    cur = float(F[(F.company_id == cid) & (F.fiscal_year == Y)][col].iloc[0])
    got, want = wi_target(q, row), C.vn(exp(cur), 1)
    ok_w = got == want
    checks.append({"q": f"what-if mục tiêu: {q}", "ok": ok_w, "intent": "WHATIF", "title": f"{got} vs {want}", "suggest": [], "ms": 0,
                   "err": ""})
    print(f"  [{'OK' if ok_w else 'XX'}]  what-if «{q}»: mục tiêu {got} (đúng: {want})")

# chu kỳ chuyển đổi tiền = DSO + số ngày tồn kho − DPO, đối chiếu bảng chỉ tiêu đã Verify
a, _ = bot.respond(f"chu kỳ chuyển đổi tiền của C003 năm {Y}")
mr = bot.a.m[(bot.a.m.company_id == "C003") & (bot.a.m.fiscal_year == Y)].iloc[0]
exp = C.vn(mr.dso_days + mr.inventory_days - mr.dpo_days, 1)
same = f": {exp} ngày" in a["title"]
checks.append({"q": "chu kỳ chuyển đổi tiền khớp DSO + DIO − DPO", "ok": bool(same), "intent": a["intent"], "title": a["title"],
               "suggest": [], "ms": 0, "err": ""})
print(f"  [{'OK' if same else 'XX'}]  chu kỳ chuyển đổi tiền khớp DSO + DIO − DPO: {exp}")

# câu chưa nhận ra: có đúng 3 gợi ý, và mỗi gợi ý bấm vào đều được trả lời (không rơi lại «chưa nhận ra»)
a, _ = bot.respond("xyz abc qwe")
sug = a.get("suggest", [])
bad = [s for s in sug if bot.respond(s)[0]["intent"] == "HELP"]
ok_s = len(sug) == 3 and not bad
checks.append({"q": "gợi ý khi chưa nhận ra đều trả lời được", "ok": ok_s, "intent": a["intent"], "title": str(sug),
               "suggest": sug, "ms": 0, "err": str(bad)})
print(f"  [{'OK' if ok_s else 'XX'}]  gợi ý khi chưa nhận ra: {sug}")
# mọi câu trong ngân hàng gợi ý cũng phải được trả lời
import chatbot as CBm  # noqa: E402
bank_bad = [s for s in (x.format(c="C012", y=Y) for x in CBm.BANK) if bot.respond(s)[0]["intent"] == "HELP"]
checks.append({"q": f"{len(CBm.BANK)} câu gợi ý mẫu đều trả lời được", "ok": not bank_bad, "intent": "", "title": str(bank_bad),
               "suggest": [], "ms": 0, "err": ""})
print(f"  [{'OK' if not bank_bad else 'XX'}]  {len(CBm.BANK)} câu gợi ý mẫu đều trả lời được {bank_bad or ''}")

ok = sum(c["ok"] for c in checks)
print(f"\nKết quả: {ok}/{len(checks)} · trung bình {sum(t_all) / len(t_all):.1f} ms/câu")
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps({"chatbot": f"{ok}/{len(checks)}", "checks": checks}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
sys.exit(0 if ok == len(checks) else 1)
