"""Kiểm thử hỏi đáp gõ tự do: mỗi câu phải ra câu trả lời (không lỗi), đúng loại ý định, số khớp bảng chỉ tiêu;
câu gõ sai chính tả vẫn nhận đúng, câu mẫu không bị tự sửa.
Usage: python tests/suites/suite_ask.py <DataPack> [out.json]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "finreport"))
import ask as A  # noqa: E402
import pipeline as P  # noqa: E402
import qa as QA  # noqa: E402

dp = Path(sys.argv[1])
out = P.run(dp)[0]
eng = QA.QAEngine(dp)
ak = A.Asker(eng, out)
m = eng.m.set_index(["company_id", "fiscal_year"])
CASES = [  # (câu hỏi, ý định mong đợi, kiểm tra thêm)
    ("So sánh tình hình tài chính doanh nghiệp C001 với doanh nghiệp C002", "COMPARE_OVERVIEW", ["C001", "C002"]),
    ("so sánh tình hình tài chính của Tân Khải và Đại Thành năm 2024", "COMPARE_OVERVIEW", ["C001", "C012"]),
    ("So sánh tình hình tài chính doanh nghiệp A với doanh nghiệp B: C003 và C007", "COMPARE_OVERVIEW", ["C003", "C007"]),
    ("C005 với C010 doanh nghiệp nào tốt hơn", "COMPARE_OVERVIEW", ["C005", "C010"]),
    ("so sánh TKB và DTM", "COMPARE_OVERVIEW", ["C001", "C012"]),
    ("so sánh c1, c4 và c12 năm 2023", "COMPARE_OVERVIEW", ["C001", "C004", "C012"]),
    ("Hoàng Sơn vs Phong Châu", "COMPARE_OVERVIEW", ["C007", "C006"]),
    ("So sánh DSO của C003 và C007 năm 2024", "COMPARE_METRIC", None),
    ("so sánh biên lợi nhuận gộp giữa C001 và C012", "COMPARE_METRIC", None),
    ("doanh thu C002 và C008 qua các năm", "COMPARE_TREND", None),
    ("tình hình tài chính doanh nghiệp", "INDUSTRY_OVERVIEW", None),
    ("Tình hình tài chính của C012", "COMPANY_OVERVIEW", ["C012"]),
    ("Đại Thành năm 2025 thế nào", "COMPANY_OVERVIEW", ["C012"]),
    ("C009 có đáng lo không", "COMPANY_OVERVIEW", ["C009"]),
    ("đánh giá sức khỏe tài chính Ngọc Lâm 2023", "COMPANY_OVERVIEW", ["C003"]),
    ("DSO của C003 năm 2024", "RATIO_CALCULATION", ("C003", 2024, "dso_days")),
    ("Biên gộp C006 2025", "RATIO_CALCULATION", ("C006", 2025, "gross_margin_pct")),
    ("ROE của Gia Khang năm 2022", "RATIO_CALCULATION", ("C008", 2022, "roe_pct")),
    ("current ratio c4 2022", "RATIO_CALCULATION", ("C004", 2022, "current_ratio_x")),
    ("CFO/LNST C001 2023", "RATIO_CALCULATION", ("C001", 2023, "cfo_to_net_income_x")),
    ("CFO/LNST của C012 năm 2025", "RATIO_CALCULATION", None),
    ("khả năng trả lãi C012 2024", "RATIO_CALCULATION", ("C012", 2024, "interest_coverage_x")),
    ("Doanh thu C005 năm 2024", "DIRECT_VALUE", None),
    ("tổng nợ vay C007 2025", "RATIO_CALCULATION", None),
    ("phải thu của C003", "DIRECT_VALUE", None),
    ("Tăng trưởng doanh thu C001 2023", "RATIO_CALCULATION", ("C001", 2023, "revenue_growth_pct")),
    ("Tăng trưởng doanh thu C001 2021", "NOT_AVAILABLE", None),
    ("ROE C002 2021", "NOT_AVAILABLE", None),
    ("tăng trưởng nợ vay C005 2025", "GROWTH_CALCULATION", None),
    ("biên gộp C012 thay đổi bao nhiêu điểm từ 2022 đến 2024", "CHANGE_CALCULATION", None),
    ("xu hướng DSO của C003", "TREND", None),
    ("biên lợi nhuận gộp C006 từ 2022 đến 2025", "TREND", None),
    ("Doanh nghiệp nào có ROE cao nhất năm 2025", "RANKING", None),
    ("3 doanh nghiệp có doanh thu lớn nhất 2024", "RANKING", None),
    ("FCF thấp nhất", "RANKING", None),
    ("doanh nghiệp nào rủi ro nhất năm 2025", "RISK_RANKING", None),
    ("công ty nào cần chú ý", "RISK_RANKING", None),
    ("doanh nghiệp nào lành mạnh nhất", "HEALTH_RANKING", None),
    ("DSO toàn ngành năm 2024", "INDUSTRY_METRIC", None),
    ("So sánh tình hình tài chính doanh nghiệp A với doanh nghiệp B", "COMPARE_NEED_NAMES", None),
    ("so sánh tình hình tài chính C004", "COMPANY_OVERVIEW", ["C004"]),
    ("DSO C003 2020", "OUT_OF_SCOPE", None),
    ("giá cổ phiếu hôm nay", "OUT_OF_SCOPE", None),
    ("", "HELP", None),
    # gõ sai chính tả, không dấu, viết liền, từ đồng nghĩa, mã chứng khoán viết thường
    ("so sanh tinh hinh tai chinh tan khai va dai thanh", "COMPARE_OVERVIEW", ["C001", "C012"]),
    ("so sánh Tânn Khải và Đại Thàn", "COMPARE_OVERVIEW", ["C001", "C012"]),
    ("so snah TânKhải với ĐạiThành", "COMPARE_OVERVIEW", ["C001", "C012"]),
    ("so sánh tài chính Quang Vin và Ngọc Lâmm", "COMPARE_OVERVIEW", ["C002", "C003"]),
    ("tình hình tài chánh của Đại Thànk", "COMPANY_OVERVIEW", ["C012"]),
    ("Thiên Ânn năm 2023", "COMPANY_OVERVIEW", ["C010"]),
    ("biên lợi nhuậ gộp C004 qua các năm", "TREND", None),
    ("doanh nghiệp nào rủi do nhất", "RISK_RANKING", None),
    ("ROE cao nhứt năm 2024", "RANKING", None),
    ("so ngày tồn kho của Phog Châu năm 2025", "RATIO_CALCULATION", ("C006", 2025, "inventory_days")),
    ("kỳ thu tiền bình quân của c5 năm 2025", "RATIO_CALCULATION", ("C005", 2025, "dso_days")),
    ("tỷ suất lợi nhuận gộp của Đông Hải năm 2024", "RATIO_CALCULATION", ("C004", 2024, "gross_margin_pct")),
    ("roe cua tkb nam 2025", "RATIO_CALCULATION", ("C001", 2025, "roe_pct")),
]
CASES += [  # câu hỏi tự do khác: lọc, đếm, ngoài phạm vi, thông tin doanh nghiệp, so sánh năm, thay đổi
    ("Công ty nào lỗ năm 2025", "FILTER", ["C012"]),
    ("Doanh nghiệp nào có dòng tiền âm năm 2025", "FILTER", ["C012", "C007"]),
    ("Doanh nghiệp nào có ICR dưới 1", "FILTER", ["C012"]),
    ("Những công ty nào có ROE trên 15%", "FILTER", None),
    ("Doanh nghiệp nào có doanh thu trên 2000 tỷ", "FILTER", None),
    ("có doanh nghiệp nào CFO dương nhưng lỗ không", "FILTER", None),
    ("Có bao nhiêu doanh nghiệp ở mức CRITICAL", "SEVERITY_COUNT", ["C012", "C007", "C005"]),
    ("Công ty nào cải thiện nhiều nhất từ 2021 đến 2025", "CHANGE_RANKING", ["C011"]),
    ("có công ty nào nợ vay tăng mạnh không", "GROWTH_RANKING", None),
    ("So sánh năm 2024 và 2025 của C006", "COMPANY_YEARS", ["C006"]),
    ("Trụ sở của Tân Khải ở đâu", "COMPANY_PROFILE", ["C001"]),
    ("Nợ ngắn hạn của C005", "DIRECT_VALUE", None),
    ("Tiền mặt của C003 năm 2025", "DIRECT_VALUE", None),
    ("Tỷ lệ nợ trên vốn chủ sở hữu của Gia Khang năm 2023", "RATIO_CALCULATION", ("C008", 2023, "debt_to_equity_x")),
    ("Lợi nhuận của Đại Thành tăng hay giảm so với năm ngoái", "GROWTH_CALCULATION", None),
    ("Vì sao C012 bị cảnh báo nghiêm trọng", "COMPANY_OVERVIEW", ["C012"]),
    ("Nên đầu tư vào công ty nào", "OUT_OF_SCOPE_ADVICE", None),
    ("Ai là CEO của Đại Thành", "OUT_OF_SCOPE", None),
    ("Dự báo doanh thu C001 năm 2026", "OUT_OF_SCOPE", None),
    ("c13", "OUT_OF_SCOPE", None),
]
# Câu viết đúng không được bị tự sửa: 30 câu mẫu
import pandas as _pd  # noqa: E402
for _q in _pd.read_csv(dp / "reference/qa_questions.csv").question_text_vi:
    CASES.append((_q, None, "NO_FIX"))
res, fails = {}, []
for q, intent, chk in CASES:
    try:
        a = ak.ask(q)
        ok = a["intent"] == intent if intent else True
        if chk == "NO_FIX":
            ok = not any("sửa lỗi gõ" in n for n in a.get("notes", []))
        if ok and isinstance(chk, list):
            ok = all(c in a["title"] for c in chk) or (a["table"] is not None and all(any(c in str(x) for x in a["table"].columns) or
                                                                                      c in a["title"] for c in chk))
        if ok and isinstance(chk, tuple):
            cid, y, col = chk
            v = m.loc[(cid, y), col]
            ok = A.vn(v, 1 if col.endswith("_days") else 2).split(",")[0] in a["title"]
        res[q] = "PASS" if ok else f"FAIL got {a['intent']}: {a['title']}"
    except Exception as e:
        res[q] = f"ERROR {type(e).__name__}: {e}"
    if res[q] != "PASS":
        fails.append(q)
summary = {"cases": f"{len(CASES) - len(fails)}/{len(CASES)}", "fails": {q: res[q] for q in fails}}
print(json.dumps(summary, ensure_ascii=False, indent=1))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps({"summary": summary, "cases": res}, ensure_ascii=False, indent=1), encoding="utf-8")
sys.exit(0 if not fails else 1)
