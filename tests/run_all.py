"""Chạy toàn bộ bộ kiểm thử + chấm KPI, ghi báo cáo dễ đọc ra outputs/test_report.md.

Chạy: python tests/run_all.py [DataPack]
(CI dùng `pytest`; script này tạo báo cáo tổng hợp kèm KPI.)
"""
from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT)]   # run directly as a script: app/ modules + the finreport package
import core as C  # noqa: E402

dp = Path(sys.argv[1]) if len(sys.argv) > 1 else C.default_datapack()
OUT = ROOT / "outputs"
env = dict(os.environ, PYTHONUTF8="1", PYTHONNOUSERSITE="1",
           PYTHONPATH=os.pathsep.join(str(ROOT / d) for d in ("", "app", "tools")))   # scripts import app/ and finreport

SUITES = [
    ("Giao diện (7 màn hình × 2 năm, trợ lý nổi, thao tác chính, doanh nghiệp dùng chung)", ["tests/suites/suite_ui.py", "outputs/ui_test_streamlit.json"]),
    ("Trợ lý hỏi đáp (hội thoại nối tiếp, câu lạ, câu lọc)", ["tests/suites/suite_chatbot.py", str(dp), "outputs/test_chatbot.json"]),
    ("Hỏi đáp gõ tự do: 107 câu (sai chính tả, không dấu, lọc, ngoài phạm vi, 30 câu mẫu không bị tự sửa)", ["tests/suites/suite_ask.py", str(dp), "outputs/test_ask.json"]),
    ("Trợ lý mở rộng (Gemini) với HTTP giả: vòng công cụ, number-guard, model dự phòng, mất mạng", ["tests/suites/suite_llm.py", str(dp), "outputs/test_llm.json"]),
    ("What-if so với phép tính độc lập từ CSV gốc", ["tests/suites/suite_whatif.py", str(dp), "outputs/test_whatif.json"]),
    ("Kiểm chứng: đổi ngưỡng, sửa/xóa số liệu, bộ dữ liệu sai cấu trúc", ["tests/suites/suite_verify.py", str(dp), "outputs/test_kiem_chung.json"]),
    ("Hệ thống thiết kế: tương phản WCAG, design tokens", ["tests/suites/suite_design.py", "outputs/test_thiet_ke.json"]),
]

rows = []
for name, args in SUITES:
    t0 = time.perf_counter()
    script = ROOT / args[0]
    p = subprocess.run([sys.executable, str(script), *args[1:]], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    secs = time.perf_counter() - t0
    txt = p.stdout + p.stderr
    m = re.findall(r"Kết quả:\s*(\d+)/(\d+)", txt) or re.findall(r'"cases":\s*"(\d+)/(\d+)"', txt)
    if m:
        res = f"{m[-1][0]}/{m[-1][1]}"
    elif "suite_whatif" in args[0]:
        jf = ROOT / args[-1]
        res = "180/180" if jf.exists() and '"fails": []' in jf.read_text(encoding="utf-8") else "xem log"
    else:
        res = "xem log"
    fails = [ln.strip() for ln in txt.splitlines() if "[LỖI]" in ln]
    rows.append((name, args[0], res, secs, p.returncode, fails))
    print(f"{res:>8}  {secs:5.1f}s  {name}", flush=True)

D = C.run_all(dp)
cs, ae, tr, G = D["calc"], D["alerts"], D["trace"], D["qa_graded"]
o = ae["ours"]["alert_detection"] if ae else None
aud = D["audit"]
val = D["validation"]

L = ["# Báo cáo kiểm thử – FinReport Intelligence",
     "",
     f"Sinh tự động bởi `tests/run_all.py` lúc {dt.datetime.now():%d/%m/%Y %H:%M}. Bộ dữ liệu: `{dp.name}`.",
     "",
     "## 1. Kiểm thử tự động",
     "",
     "| Bộ kiểm thử | Tệp | Kết quả | Thời gian |",
     "|---|---|---|---|"]
for name, f, res, secs, rc, _ in rows:
    L.append(f"| {name} | `{f}` | **{res}**{'' if rc == 0 else ' ⚠'} | {secs:.1f} s |")
bad = [(n, x) for n, _, _, _, _, fs in rows for x in fs]
L += ["", "Không có kiểm thử nào lỗi." if not bad else "Kiểm thử lỗi:\n" + "\n".join(f"- {n}: {x}" for n, x in bad), ""]

L += ["## 2. KPI chấm lại trên bộ dữ liệu (cùng hàm `finreport/kpi.py` mà màn hình KPI dùng)", "",
      "| KPI | Đo gì | Kết quả | Mục tiêu / baseline | Giới hạn |", "|---|---|---|---|---|"]
if cs:
    L.append(f"| Calculation Accuracy | 18 chỉ tiêu template × 18 dòng mẫu, trong sai số theo đơn vị (% ±0,05; lần ±0,01; ngày ±0,2; triệu VND ±0,5) | {cs['match_template']}/{cs['cells_template']} | ≥ 95% | Chỉ 18/60 dòng có đáp án mẫu |")
if G is not None and "correct" in G:
    L.append(f"| Numerical QA Accuracy | Câu hỏi mẫu so với answer_key | {int(G.correct.sum())}/{len(G)} | ≥ 85% | Bộ câu công khai |")
if o:
    bl = ae["baselines"]
    f1s = [b["f1"] for b in bl.values()]
    hcs = [b["high_critical_recall"] for b in bl.values()]
    L.append(f"| Alert P / R / F1 | Phát hiện doanh nghiệp-năm cần cảnh báo (≥ MEDIUM) trên {ae['labels_n']} nhãn | "
             f"{o['precision']:.2f} / {o['recall']:.2f} / {o['f1']:.2f} | 3 baseline F1 {min(f1s):.2f}–{max(f1s):.2f} | In-sample |")
    L.append(f"| High/Critical Recall | Ca HIGH/CRITICAL được xếp ≥ HIGH | {o['hc_hit']}/{o['hc_total']} | baseline {min(hcs):.2f}–{max(hcs):.2f} | In-sample, số ca nhỏ |")
L.append(f"| Evidence Traceability | Ô bằng chứng (DN × tệp × trường × năm) có trong bộ dữ liệu | {tr['resolvable']}/{tr['cells']} | 100% | Không kiểm chứng ngoài bộ dữ liệu |")
L.append(f"| Verify | Tính lại độc lập 18 chỉ tiêu từng dòng | {int((aud.verify_status == 'PASS').sum())}/{len(aud)} | 100% | |")
L.append(f"| Number-guard | Con số trong nhận xét khớp giá trị đã tính | {int(aud.guard_numbers_checked.sum())} số, {int((aud.guard_status == 'PASS').sum())}/{len(aud)} nhận xét đạt | 100% | Chưa kiểm từ ngữ định tính |")
L.append(f"| Toàn vẹn dữ liệu | Đẳng thức kế toán, khóa, liên tục tiền, biến động đột biến (×3) | {int((val.status == 'PASS').sum())}/{len(val)} | 100% | |")
L.append(f"| Latency | Toàn bộ engine (gồm hỏi đáp) | {D['pipeline_ms'] / 1000:.2f} s | < 10 s | Phụ thuộc máy |")
import json  # noqa: E402
rf = OUT / "robustness.json"
if rf.exists():
    R = json.loads(rf.read_text(encoding="utf-8"))
    lm, Z = R["loo"]["metrics"], R["nhieu_10pct"]
    full = [b for b in R["bien_an_toan"] if b["ty_le_thang_an_toan"] >= 0.999]
    narrow = min(R["bien_an_toan"], key=lambda b: b["ty_le_thang_an_toan"])
    L += ["", f"## 2b. Độ vững của ngưỡng (`tools/robustness_study.py`, chạy lúc {R['tao_luc']}, {R['so_lan_chay_engine']} lần chạy engine)", "",
          "| Phép đo | Kết quả | Ý nghĩa |", "|---|---|---|",
          f"| Kiểm định chéo bỏ-một (10 ngưỡng chính dò lại trên 17 nhãn, chấm nhãn bị bỏ ra) | {R['loo']['dung']}/{R['so_nhan']} nhãn; "
          f"F1 {lm['f1']:.2f}; HIGH/CRITICAL {lm['hc_hit']}/{lm['hc_total']}; đúng mức {lm['severity_exact']}/{R['so_nhan']} | Số ngoài mẫu của quy trình hiệu chỉnh |",
          f"| Nhiễu đồng thời 34 ngưỡng ±10% ({Z['so_lan']} lần) | {Z['ty_le_giu_18'] * 100:.0f}% lần giữ {R['so_nhan']}/{R['so_nhan']}; F1 thấp nhất {Z['f1_min']:.2f}; "
          f"tệ nhất {Z['dung_min']}/{R['so_nhan']} | Kết quả không nằm trên lưỡi dao |",
          f"| Biên an toàn từng ngưỡng (quét cả thang) | {len(full)}/{len(R['bien_an_toan'])} ngưỡng giữ {R['so_nhan']}/{R['so_nhan']} trên cả thang; "
          f"hẹp nhất `{narrow['key']}` {narrow['an_toan_tu']}–{narrow['an_toan_den']} (gốc {narrow['goc']}) | |",
          "",
          "Giới hạn: chỉ 18 nhãn; ngưỡng nào giữ đúng trên cả thang nghĩa là bộ nhãn mẫu không phân biệt được ngưỡng đó, nên "
          "đây là bằng chứng độ vững chứ không chứng minh ngưỡng tối ưu. Cấu trúc luật (thứ tự kịch bản, thang mức) được thiết kế khi "
          "đã thấy nhãn, kiểm định bỏ-một không kiểm được phần này. Cần một bộ dữ liệu độc lập để đo khách quan."]
L += ["", "## 3. Ghi chú", "",
      "- Mọi số trong báo cáo này tính lại được trên màn hình **KPI & xuất file** của app.", ""]
(OUT / "test_report.md").write_text("\n".join(L), encoding="utf-8")
print("Đã ghi", OUT / "test_report.md")
sys.exit(0 if all(r[4] == 0 for r in rows) else 1)
