"""Thử Trợ lý mở rộng (Gemini) với API thật trên bộ câu hỏi kiểu chuyên gia, ghi minh chứng ra outputs/gemini_live_check.json.

Cần Internet và API key Gemini (Google AI Studio). Key lấy từ biến môi trường GEMINI_API_KEY, hoặc key đã lưu trên máy
bằng ô «Ghi nhớ trên máy này» của app. Key KHÔNG được ghi vào tệp kết quả.

Chạy:  python -X utf8 tools/gemini_live_check.py [datapack] [tools/gemini_live_questions.txt] [outputs/gemini_live_check.json]

Mỗi câu ghi: câu hỏi, trả lời được hay không (None = Gemini lỗi hoặc câu trả lời bị number-guard chặn → app dùng trợ lý luật),
lý do, mô hình, thời gian, các lần tra engine, câu trả lời. Nghỉ 4 giây giữa các câu để ở dưới hạn mức gói miễn phí.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "finreport")]
import core as C  # noqa: E402
import llm as L  # noqa: E402
from chatbot import ChatBot  # noqa: E402

dp = Path(sys.argv[1]) if len(sys.argv) > 1 else C.default_datapack()
qfile = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "tools" / "gemini_live_questions.txt"
out = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "outputs" / "gemini_live_check.json"

key = (os.environ.get("GEMINI_API_KEY") or L.load_saved().get("key") or "").strip()
if not key:
    sys.exit("Chưa có API key: đặt biến môi trường GEMINI_API_KEY hoặc lưu key trong app («Ghi nhớ trên máy này»).")
chk = L.check(key)
print("Kiểm tra kết nối:", "đã kết nối" if chk["ok"] else chk["msg"], chk.get("model", ""))
if not chk["ok"]:
    sys.exit(1)

D = C.run_all(dp)
bot = ChatBot(C.A.Asker(C.QA.QAEngine(dp), D["out"]), D["full"])
ext = L.Extended(bot, key)
Q = [ln.strip() for ln in qfile.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]

rows = []
for i, q in enumerate(Q, 1):
    t0 = time.perf_counter()
    a, why = ext.respond(q)
    s = round(time.perf_counter() - t0, 1)
    rule = bot.respond(q, {})[0]["intent"]
    rows.append({"cau_hoi": q, "tra_loi_duoc": a is not None, "ly_do_khong_dung": why or "", "giay": s,
                 "mo_hinh": (a or {}).get("model", ""), "loai_cau_tro_ly_luat": rule,
                 "tra_engine": [u["call"] for u in (a or {}).get("used", [])],
                 "tra_loi": (a or {}).get("lines", [""])[0]})
    print(f"[{i}/{len(Q)}] {'✓' if a else '✗'} {s:>5}s  {q}" + ("" if a else f"  → {why}"), flush=True)
    time.sleep(4)

ok = sum(r["tra_loi_duoc"] for r in rows)
res = {"tao_luc": dt.datetime.now().strftime("%d/%m/%Y %H:%M"), "mo_hinh_kiem_tra": chk.get("model", ""),
       "tra_loi_duoc": f"{ok}/{len(rows)}",
       "giay_trung_binh": round(sum(r["giay"] for r in rows) / max(len(rows), 1), 1), "cau": rows}
out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\nTrả lời được {ok}/{len(rows)} · trung bình {res['giay_trung_binh']} s/câu · đã ghi {out}")
