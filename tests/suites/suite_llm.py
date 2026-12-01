"""Kiểm thử trợ lý mở rộng (finreport/llm.py) KHÔNG cần mạng, không tốn hạn mức API: lời gọi HTTP tới Gemini được thay bằng bản giả.

Chạy:  python tests/suites/suite_llm.py <DataPack> [outputs/test_llm.json]
- Number-guard cho câu trả lời: số khớp engine thì cho qua, số lạ thì chặn (kể cả số mô hình tự viết ở lượt trung gian).
- Vòng gọi công cụ: mô hình (giả) gọi hoi_engine / so_lieu_doanh_nghiep, nhận kết quả từ engine thật, rồi trả lời.
- Hết hạn mức ở model chính → chuyển model dự phòng. Mất mạng, sai key, bị chặn → None kèm lý do (giao diện dùng trợ lý luật).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "finreport")]
import core as C  # noqa: E402
import llm as L  # noqa: E402
import requests  # noqa: E402
from chatbot import ChatBot  # noqa: E402

dp = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "datapack"
D = C.run_all(dp)
bot = ChatBot(C.A.Asker(C.QA.QAEngine(dp), D["out"]), D["full"])
checks = []


def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  [OK]  " if ok else "  [LỖI] ") + name + (f" – {detail}" if detail and not ok else ""), flush=True)


# 1. Đọc số định dạng Việt Nam và number-guard
nums = [v for _, v, _ in L.numbers("Doanh thu 1.074.482 triệu, DSO 56,2 ngày, giảm −3,90 điểm %, mã C012, năm 2025")]
check("Đọc số Việt Nam (1.074.482; 56,2; −3,90; 2025), bỏ qua mã C012", nums == [1074482.0, 56.2, -3.9, 2025.0], str(nums))
src = ["DSO bình quân của C003 năm 2024: 61,35 ngày", "Doanh thu 1.074.482 triệu VND"]
check("Number-guard cho qua số khớp engine (kể cả làm tròn 61,4)", L.unverified("DSO là 61,35 ngày, khoảng 61,4 ngày; doanh thu 1.074.482", src) == [])
check("Number-guard chặn số không có trong kết quả engine", L.unverified("DSO là 75,2 ngày", src) == ["75,2"])


# 2. HTTP giả: mỗi bước kịch bản là một hàm nhận body yêu cầu, trả (mã HTTP, json)
class Resp:
    def __init__(self, code, data):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class FakePost:
    def __init__(self, script):
        self.script, self.calls = list(script), []

    def __call__(self, url, json=None, timeout=None, headers=None):  # noqa: A002 - giống chữ ký requests.post
        self.calls.append({"url": url, "body": json, "headers": headers})
        step = self.script.pop(0)
        return step(json) if callable(step) else step


def fcall(name, args, i="c1", text=None):
    parts = ([{"text": text}] if text else []) + [{"functionCall": {"name": name, "args": args, "id": i}, "thoughtSignature": "sig"}]
    return Resp(200, {"candidates": [{"content": {"role": "model", "parts": parts}}], "modelVersion": "gemini-3.5-flash-lite"})


def final(text_fn):
    def f(body):   # đọc kết quả công cụ ở tin nhắn cuối để «trả lời» bằng đúng số engine
        res = body["contents"][-1]["parts"][0]["functionResponse"]["response"]["result"]
        return Resp(200, {"candidates": [{"content": {"role": "model", "parts": [{"text": text_fn(res)}]}, "finishReason": "STOP"}],
                          "modelVersion": "gemini-3.5-flash-lite"})
    return f


def ext_with(script):
    fp = FakePost(script)
    return L.Extended(bot, "khoa-gia", post=fp), fp


dso_txt = C.vn(bot.a.m[(bot.a.m.company_id == "C003") & (bot.a.m.fiscal_year == 2024)].dso_days.iloc[0], 1)
ext, fp = ext_with([fcall("hoi_engine", {"cau_hoi": "DSO của C003 năm 2024"}),
                    final(lambda res: f"Theo engine, DSO của C003 năm 2024 là {dso_txt} ngày.")])
a, why = ext.respond("C003 thu tiền khách hàng mất bao lâu vào năm 2024?")
check("Vòng công cụ: gọi hoi_engine, trả lời bằng số engine, qua number-guard", a is not None and dso_txt in a["lines"][0], why)
check("Câu trả lời ghi lại lần tra engine (để hiển thị bảng số liệu đã dùng)", a is not None and len(a["used"]) == 1)
b0, b1 = fp.calls[0], fp.calls[1]
check("Gọi đúng model chính, key ở header (không ở URL), có lời dặn hệ thống và 2 công cụ",
      "gemini-3.5-flash-lite:generateContent" in b0["url"] and "key=" not in b0["url"] and b0["headers"]["x-goog-api-key"] == "khoa-gia"
      and "Hướng dẫn sử dụng app" in b0["body"]["systemInstruction"]["parts"][0]["text"]
      and len(b0["body"]["tools"][0]["functionDeclarations"]) == 2)
mp = b1["body"]["contents"][-2]["parts"][0]
check("Lượt sau gửi lại nguyên phần gọi công cụ (giữ thoughtSignature) và trả functionResponse đúng id",
      mp.get("thoughtSignature") == "sig" and b1["body"]["contents"][-1]["parts"][0]["functionResponse"]["id"] == "c1")

ext, _ = ext_with([fcall("hoi_engine", {"cau_hoi": "DSO của C003 năm 2024"}),
                   final(lambda res: "DSO của C003 năm 2024 là 99,9 ngày.")])
a, why = ext.respond("DSO C003 2024?")
check("Number-guard chặn câu trả lời có số bịa (99,9)", a is None and "99,9" in why, why)

ext, _ = ext_with([fcall("hoi_engine", {"cau_hoi": "DSO của C003 năm 2024"}, text="Tôi đoán khoảng 88,8 ngày."),
                   final(lambda res: "DSO của C003 năm 2024 khoảng 88,8 ngày.")])
a, why = ext.respond("DSO C003 2024?")
check("Số mô hình tự viết ở lượt trung gian không được tính là nguồn (88,8 bị chặn)", a is None and "88,8" in why, why)

ext, _ = ext_with([fcall("so_lieu_doanh_nghiep", {"company_id": "C012", "nam": 2025}),
                   final(lambda res: "Mức cảnh báo: " + json.loads(res)["Mức cảnh báo"])])
a, why = ext.respond("C012 năm 2025 bị xếp mức gì?")
sev = D["out"][(D["out"].company_id == "C012") & (D["out"].fiscal_year == 2025)].predicted_severity.iloc[0]
check("Công cụ so_lieu_doanh_nghiep trả đúng mức cảnh báo của engine", a is not None and sev in a["lines"][0], why)

ext, _ = ext_with([fcall("so_lieu_doanh_nghiep", {"company_id": "C099", "nam": 2025}),
                   final(lambda res: "Không có dữ liệu cho doanh nghiệp này.")])
a, why = ext.respond("C099?")
check("Mã doanh nghiệp không tồn tại: công cụ báo không có dữ liệu, không lỗi", a is not None, why)

# hết hạn mức ở model chính → chuyển model dự phòng
ext, fp = ext_with([Resp(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota"}}),
                    fcall("hoi_engine", {"cau_hoi": "DSO của C003 năm 2024"}),
                    final(lambda res: f"DSO của C003 năm 2024 là {dso_txt} ngày.")])
a, why = ext.respond("DSO C003 2024?")
check("Hết hạn mức model chính: tự chuyển model dự phòng và trả lời được",
      a is not None and "gemini-3.1-flash-lite" in fp.calls[1]["url"], why)

ext, _ = ext_with([Resp(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}})])
a, why = ext.respond("DSO C003")
check("Sai API key: trả None với lý do rõ, không thử model khác", a is None and "API key" in why, why)

ext, _ = ext_with([Resp(200, {"candidates": [{"content": {"parts": []}, "finishReason": "SAFETY"}]})])
a, why = ext.respond("…")
check("Bị chặn vì an toàn: trả None để dùng trợ lý luật", a is None and "từ chối" in why, why)


def raise_conn(body):
    raise requests.exceptions.ConnectionError("không có mạng")


ext, _ = ext_with([raise_conn])
a, why = ext.respond("DSO C003")
check("Mất mạng: trả None với lý do «không kết nối được Internet»", a is None and "Internet" in why, why)

# 3. Kiểm tra kết nối (models.get) và lưu key trên máy (tệp tạm)
def fake_get(codes):
    seq = list(codes)

    def get(url, timeout=None, headers=None):
        c = seq.pop(0)
        if isinstance(c, Exception):
            raise c
        return Resp(c, {})
    return get


r = L.check("k", get=fake_get([200]))
check("Kiểm tra kết nối: key đúng → đã kết nối, ghi tên model", r["ok"] and r["model"] == L.MODELS[0], str(r))
r = L.check("k", get=fake_get([400]))
check("Kiểm tra kết nối: key sai → báo key không hợp lệ", not r["ok"] and "không hợp lệ" in r["msg"], str(r))
r = L.check("k", get=fake_get([404, 200]))
check("Kiểm tra kết nối: model chính không có → thử model dự phòng", r["ok"] and r["model"] == L.MODELS[1], str(r))
r = L.check("k", get=fake_get([requests.exceptions.ConnectionError("x")]))
check("Kiểm tra kết nối: mất mạng → báo không kết nối được Internet", not r["ok"] and "Internet" in r["msg"], str(r))

import os  # noqa: E402
import tempfile  # noqa: E402
os.environ.pop("FINREPORT_KEYFILE", None)
default = L.key_file()
check("Tệp key mặc định nằm ngoài thư mục project (không nằm trong repo)",
      ROOT.resolve() not in default.resolve().parents, str(default))
os.environ["FINREPORT_KEYFILE"] = str(Path(tempfile.mkdtemp(prefix="finreport_key_")) / "gemini.json")
ok_save = L.save_key(" abc ", True) and L.load_saved() == {"key": "abc", "on": True}
L.forget_key()
check("Lưu key trên máy: ghi, đọc lại, xóa", ok_save and L.load_saved() == {} and not L.key_file().exists())

ok = sum(c["ok"] for c in checks)
print(f"\nKết quả: {ok}/{len(checks)}")
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps({"llm": f"{ok}/{len(checks)}", "checks": checks}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
sys.exit(0 if ok == len(checks) else 1)
