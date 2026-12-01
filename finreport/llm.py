"""Trợ lý mở rộng (tùy chọn, cần Internet): mô hình Gemini (Google AI Studio, gói miễn phí) hiểu câu hỏi khó và diễn đạt câu trả lời.

Nguyên tắc giữ nguyên quy trình Calculate → Verify → Explain:
- Mô hình không tự tính hay nhớ số: mọi con số lấy qua 2 công cụ gọi vào engine (hoi_engine, so_lieu_doanh_nghiep).
- Number-guard cho câu trả lời: mọi con số trong câu trả lời phải trùng (sau làm tròn hiển thị) một con số engine đã trả về
  trong lượt này, hoặc có trong câu hỏi/hướng dẫn. Có số lạ → không hiển thị câu trả lời của mô hình, dùng trợ lý luật.
- Lỗi mạng, sai API key, hết hạn mức, bị chặn → trả về None kèm lý do; giao diện dùng trợ lý luật offline.
Gọi REST API của Gemini bằng thư viện requests (đã có trong runtime), không cần SDK riêng.
API key lấy từ biến môi trường GEMINI_API_KEY hoặc ô nhập ở thanh bên; nếu chọn «Ghi nhớ trên máy này» thì lưu ở
%LOCALAPPDATA%/FinReport/gemini.json (ngoài thư mục project).
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import pandas as pd

import app_guide as G

# model chính và model dự phòng (mỗi model có hạn mức miễn phí riêng; model chính hết lượt/lỗi máy chủ thì thử model sau)
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
MAX_TOOL_ROUNDS = 6
PROVIDER = "Gemini (Google AI Studio)"

TOOLS = [{"functionDeclarations": [
    {
        "name": "hoi_engine",
        "description": (
            "Hỏi engine FinReport một câu tiếng Việt ngắn, rõ doanh nghiệp (mã C001…), chỉ tiêu và năm. Engine trả lời bằng số "
            "đã Verify, kèm bảng và nguồn. Engine hiểu các dạng: một chỉ tiêu ('DSO của C003 năm 2024', 'ROE của C001 qua các năm'), "
            "so sánh ('So sánh DSO của C003 và C007 năm 2024', 'So sánh tình hình tài chính C001 và C012'), tổng quan "
            "('Tình hình tài chính C012 năm 2025', 'Tình hình tài chính toàn ngành năm 2025'), xếp hạng/lọc ('Doanh nghiệp nào "
            "rủi ro nhất năm 2025', 'Doanh nghiệp nào có ICR dưới 1', 'Có bao nhiêu doanh nghiệp bị cảnh báo năm 2024'), phân tích "
            "('Điểm mạnh và điểm yếu của C006', 'C012 nên làm gì để cải thiện', 'Engine bật những tín hiệu nào cho C005'), mô phỏng "
            "('Nếu C012 giảm DSO xuống 60 ngày thì sao'), kiến thức ('CFO/LNST là gì', 'Ngưỡng cảnh báo ICR', 'Có những tín hiệu "
            "cảnh báo nào', 'Những chỉ tiêu nào được tính', 'Điểm rủi ro được tính thế nào'), cách dùng app ('Đổi ngưỡng cảnh báo "
            "thế nào', 'Xuất file kết quả ở đâu'). Mỗi lần hỏi một ý; cần nhiều ý thì gọi nhiều lần."),
        "parameters": {"type": "object", "properties": {"cau_hoi": {"type": "string", "description": "Câu hỏi tiếng Việt cho engine"}},
                       "required": ["cau_hoi"]},
    },
    {
        "name": "so_lieu_doanh_nghiep",
        "description": (
            "Lấy toàn bộ số liệu đã Verify của một doanh nghiệp trong một năm: 18 chỉ tiêu, một số trường gốc, trung vị ngành, "
            "mức cảnh báo, kịch bản, điểm rủi ro và lý do cảnh báo. Dùng khi cần nhiều con số cùng lúc hoặc khi hoi_engine "
            "không có dạng câu phù hợp."),
        "parameters": {"type": "object",
                       "properties": {"company_id": {"type": "string", "description": "Mã doanh nghiệp, ví dụ C005"},
                                      "nam": {"type": "integer", "description": "Năm tài chính"}},
                       "required": ["company_id", "nam"]},
    },
]}]

RAW_COLS = ["revenue_vnd_mn", "gross_profit_vnd_mn", "net_income_vnd_mn", "cfo_vnd_mn", "total_assets_vnd_mn", "total_debt_vnd_mn",
            "accounts_receivable_vnd_mn", "inventory_vnd_mn", "debt_maturing_12m_pct", "dso_end_days", "dio_end_days",
            "dso_end_days_peer_med", "dio_end_days_peer_med"]


def _system(bot) -> str:
    a = bot.a
    names = "; ".join(f"{c} = {a.eng.names[c]}" for c in a.ids)
    return f"""Bạn là trợ lý mở rộng của FinReport Intelligence, app phân tích và cảnh báo sức khỏe tài chính doanh nghiệp.
Người hỏi thường là chuyên viên phân tích tài chính, tín dụng; trả lời bằng tiếng Việt, ngắn gọn (thường dưới 150 chữ), đi thẳng vào ý.

Dữ liệu: bộ dữ liệu giả lập, {len(a.ids)} doanh nghiệp, các năm {bot.years[0]}–{bot.years[-1]}, đơn vị triệu VND.
Doanh nghiệp: {names}.

Quy tắc về số liệu (bắt buộc):
- Mọi con số về doanh nghiệp, ngành, ngưỡng, kết quả cảnh báo phải lấy từ công cụ (hoi_engine, so_lieu_doanh_nghiep) trong lượt này.
  Không tự tính thêm (không cộng, trừ, chia, làm tròn lại), không nhớ số từ trước; chép đúng con số và định dạng engine trả về
  (dấu chấm phân cách hàng nghìn, dấu phẩy thập phân).
- Nếu cần một phép tính mà engine không có, nói rõ engine chưa có chỉ tiêu đó thay vì tự tính.
- Câu hỏi mô phỏng (thu tiền nhanh hơn, giảm tồn kho…) thì hỏi engine đúng dạng mô phỏng, ví dụ 'Nếu C012 giảm DSO 30 ngày thì sao',
  'Nếu C005 giảm số ngày tồn kho xuống 60 ngày thì sao', 'Nếu C012 đưa DSO về trung vị ngành thì sao'; không tự tính số ngày mục tiêu.
  Giữ đúng ý và con số người hỏi nêu: «nhanh hơn 30 ngày» / «giảm 30 ngày» là giảm 30 ngày (hỏi 'giảm DSO 30 ngày'),
  «xuống 60 ngày» mới là mục tiêu 60 ngày. Nêu rõ giả định đã dùng trong câu trả lời.
- Ghi mã doanh nghiệp đủ 3 chữ số (C007, không viết C07).
- Câu hỏi không ghi năm thì dùng năm gần nhất có dữ liệu ({bot.years[-1]}) và nói rõ năm trong câu trả lời.
- Câu trả lời có con số không có trong kết quả công cụ sẽ bị hệ thống chặn, nên đừng thêm số ngoài kết quả công cụ.
- Không có dữ liệu thì nói không có, không đoán. Không dự báo năm ngoài dữ liệu.
- Không kết luận gian lận, phá sản, vi phạm; không khuyến nghị đầu tư hay cho vay: chỉ nêu tín hiệu tài chính để người phân tích tự đánh giá.
- Câu ngoài phạm vi (thời tiết, chính trị…) thì nói ngắn là ngoài phạm vi của app.

Về chính hệ thống: số liệu do engine luật tất định tính (Calculate → Verify → Explain, number-guard); bạn chỉ giúp hiểu câu hỏi và
diễn đạt. Khi được hỏi cách dùng app, trả lời theo hướng dẫn dưới đây, gọi đúng tên nút và màn hình.

# Hướng dẫn sử dụng app
{G.as_text()}
"""


# ---------------------------------------------------------------- number-guard cho câu trả lời
_NUM = re.compile(r"(?<![\w.,])[-−+]?\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\w])|(?<![\w.,])[-−+]?\d+(?:,\d+)?(?![\w])")


def numbers(text: str) -> list[tuple[str, float, int]]:
    """Các con số định dạng Việt Nam trong văn bản: (chuỗi gốc, giá trị, số chữ số thập phân). Bỏ qua số dính chữ (C012)."""
    out = []
    for m in _NUM.finditer(text or ""):
        s = m.group(0)
        core = s.replace("−", "-").replace("+", "")
        dec = len(core.split(",")[1]) if "," in core else 0
        try:
            out.append((s, float(core.replace(".", "").replace(",", ".")), dec))
        except ValueError:
            pass
    return out


def unverified(answer: str, sources: list[str]) -> list[str]:
    """Con số trong câu trả lời không khớp (theo độ chính xác hiển thị) số nào trong nguồn. Số nguyên 0–10 được bỏ qua
    (đánh số bước, «3 doanh nghiệp» đã có trong bảng engine)."""
    pool = {abs(v) for src in sources for _, v, _ in numbers(src)}
    bad = []
    for s, v, d in numbers(answer):
        if d == 0 and 0 <= abs(v) <= 10:
            continue
        tol = 0.5 * 10 ** (-d) + 1e-9
        if not any(abs(abs(v) - u) <= tol for u in pool):
            bad.append(s)
    return bad


def _fmt_table(df: pd.DataFrame | None, n=40) -> str:
    """Bảng của engine gửi cho mô hình, số đã định dạng Việt Nam như trên màn hình (để mô hình chép nguyên, không tự làm tròn)."""
    if df is None or not len(df):
        return ""
    from ask import vn
    t = df.head(n).copy()
    for c in t.columns:
        if pd.api.types.is_numeric_dtype(t[c]) and not pd.api.types.is_bool_dtype(t[c]):
            t[c] = [("" if pd.isna(v) else vn(float(v), 0 if abs(float(v)) >= 1000 else 2)) for v in t[c]]
    # phân cách « | » thay cho dấu phẩy CSV: dấu phẩy là dấu thập phân kiểu Việt Nam, để lẫn sẽ đọc sai số
    rows = [" | ".join(map(str, t.columns))] + [" | ".join("" if pd.isna(x) else str(x) for x in r) for r in t.itertuples(index=False)]
    return "\n".join(rows)


_CODE = re.compile(r"\bC(\d{1,4})\b")


def fix_codes(answer: str, ids: list[str]) -> tuple[str, list[str]]:
    """Chuẩn hóa mã doanh nghiệp mô hình viết thiếu số 0 (C07 → C007) khi mã đầy đủ tồn tại; trả về các mã không có thật."""
    valid = set(ids)

    def rep(m):
        full = f"C{int(m.group(1)):03d}"
        return full if full in valid else m.group(0)
    out = _CODE.sub(rep, answer)
    bad = sorted({m.group(0) for m in _CODE.finditer(out) if m.group(0) not in valid})
    return out, bad


# ---------------- lưu key trên máy và kiểm tra kết nối ----------------
def key_file() -> Path:
    """Tệp lưu key trên máy này, NGOÀI thư mục project (không nằm trong repo). Đổi được bằng FINREPORT_KEYFILE."""
    if os.environ.get("FINREPORT_KEYFILE"):
        return Path(os.environ["FINREPORT_KEYFILE"])
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "FinReport" / "gemini.json"


def load_saved() -> dict:
    """{"key": str, "on": bool} đã lưu, hoặc {} nếu chưa có / tệp hỏng."""
    try:
        d = json.loads(key_file().read_text(encoding="utf-8"))
        return {"key": str(d.get("key", "")).strip(), "on": bool(d.get("on", False))} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_key(key: str, on: bool) -> bool:
    try:
        f = key_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"key": key.strip(), "on": bool(on)}), encoding="utf-8")
        return True
    except OSError:
        return False


def forget_key() -> None:
    try:
        key_file().unlink()
    except OSError:
        pass


def check(api_key: str, models: list[str] | None = None, timeout: float = 6.0, get=None) -> dict:
    """Kiểm tra key bằng models.get (không sinh văn bản, không tốn hạn mức hỏi đáp).
    Trả {"ok": bool, "msg": str, "model": str, "ms": float}."""
    import requests
    get = get or requests.get
    base = os.environ.get("GEMINI_BASE_URL", BASE_URL)
    t0, msg = time.perf_counter(), "không kiểm tra được"
    for model in list(models or MODELS):
        try:
            r = get(f"{base}/models/{model}", timeout=timeout, headers={"x-goog-api-key": api_key.strip()})
        except requests.exceptions.Timeout:
            return {"ok": False, "msg": "Gemini phản hồi quá lâu (kiểm tra mạng)", "model": "", "ms": (time.perf_counter() - t0) * 1000}
        except requests.exceptions.RequestException:
            return {"ok": False, "msg": "không kết nối được Internet", "model": "", "ms": (time.perf_counter() - t0) * 1000}
        if r.status_code == 200:
            return {"ok": True, "msg": "đã kết nối", "model": model, "ms": (time.perf_counter() - t0) * 1000}
        if r.status_code in (400, 401, 403):
            return {"ok": False, "msg": "API key không hợp lệ hoặc không có quyền", "model": "", "ms": (time.perf_counter() - t0) * 1000}
        if r.status_code == 429:
            return {"ok": False, "msg": "key đúng nhưng đang hết hạn mức miễn phí, thử lại sau", "model": "",
                    "ms": (time.perf_counter() - t0) * 1000}
        msg = f"không có mô hình {model}" if r.status_code == 404 else f"lỗi API ({r.status_code})"
    return {"ok": False, "msg": msg, "model": "", "ms": (time.perf_counter() - t0) * 1000}


class Extended:
    def __init__(self, bot, api_key: str, models: list[str] | None = None, timeout: float = 30.0, post=None):
        import requests
        self.bot, self.key = bot, api_key
        self.models = list(models or MODELS)
        self.timeout = timeout
        self.requests = requests
        self.post = post or requests.post          # thay được bằng bản giả khi kiểm thử
        self.base = os.environ.get("GEMINI_BASE_URL", BASE_URL)
        self.system = _system(bot)

    # ---------------- công cụ ----------------
    def tool(self, name: str, args: dict, used: list) -> str:
        if name == "hoi_engine":
            q = str(args.get("cau_hoi", ""))[:300]
            a, _ = self.bot.respond(q, {})
            if a.get("intent") == "HELP":
                return "Engine không nhận ra câu này. Hãy diễn đạt lại ngắn hơn, nêu rõ mã doanh nghiệp, chỉ tiêu, năm."
            body = "\n".join([a["title"], *a.get("lines", []), *a.get("notes", [])])
            tab = _fmt_table(a.get("table"))
            used.append({"call": f"hoi_engine: {q}", "title": a["title"], "table": a.get("table"), "sources": a.get("sources", "")})
            return body + (f"\nBảng:\n{tab}" if tab else "") + (f"\nNguồn: {a['sources']}" if a.get("sources") else "")
        if name == "so_lieu_doanh_nghiep":
            c = str(args.get("company_id", "")).upper().strip()
            try:
                y = int(args.get("nam", 0))
            except (TypeError, ValueError):
                y = 0
            m = self.bot.a.m
            r = m[(m.company_id == c) & (m.fiscal_year == y)]
            o = self.bot.a.out[(self.bot.a.out.company_id == c) & (self.bot.a.out.fiscal_year == y)]
            if r.empty or o.empty:
                return f"Không có dữ liệu cho {c} năm {y}. Có: {', '.join(self.bot.a.ids)}; năm {self.bot.years[0]}–{self.bot.years[-1]}."
            from ask import LABEL, fmt
            row, out = r.iloc[0], o.iloc[0]
            data = {}
            for col in [c2 for c2 in self.bot.a.out.columns if c2 in LABEL] + [c2 for c2 in RAW_COLS if c2 in r.columns]:
                v = row.get(col)
                if v is not None and pd.notna(v):
                    data[LABEL.get(col, col)] = fmt(col, float(v)) if col in LABEL else self.raw_fmt(col, float(v))
            data["Mức cảnh báo"] = out.predicted_severity
            data["Kịch bản"] = out.predicted_primary_scenario
            data["Sức khỏe"] = out.predicted_overall_health
            data["Điểm rủi ro"] = self.raw_fmt("risk_score", float(out.risk_score))
            data["Lý do cảnh báo"] = out.alert_reason
            used.append({"call": f"so_lieu_doanh_nghiep: {c} {y}", "title": f"Số liệu {c} năm {y}",
                         "table": pd.DataFrame({"Mục": list(data), "Giá trị": [str(x) for x in data.values()]}),
                         "sources": "bảng chỉ tiêu đã Verify, alerts_output"})
            return json.dumps(data, ensure_ascii=False)
        return f"Không có công cụ {name}."

    @staticmethod
    def raw_fmt(col, v):
        from ask import vn
        return vn(v, 2) if col.endswith(("_pct", "_x")) or col == "risk_score" else vn(v, 1) if col.endswith("_days") else vn(v, 0)

    # ---------------- gọi API ----------------
    def _call(self, model: str, contents: list) -> tuple[dict | None, str, bool]:
        """Một lượt generateContent. Trả (json, lỗi, có_nên_thử_model_khác)."""
        body = {"systemInstruction": {"parts": [{"text": self.system}]}, "contents": contents, "tools": TOOLS,
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048}}
        try:
            r = self.post(f"{self.base}/models/{model}:generateContent", json=body, timeout=self.timeout,
                          headers={"x-goog-api-key": self.key, "Content-Type": "application/json; charset=utf-8"})
        except self.requests.exceptions.Timeout:
            return None, "mô hình phản hồi quá lâu", True
        except self.requests.exceptions.RequestException:
            return None, "không kết nối được Internet", False
        try:
            d = r.json()
        except ValueError:
            d = {}
        if r.status_code == 200:
            return d, "", False
        err = (d.get("error") or {}) if isinstance(d, dict) else {}
        msg, st = str(err.get("message", "")), str(err.get("status", ""))
        if r.status_code == 429 or st == "RESOURCE_EXHAUSTED":
            return None, "hết hạn mức miễn phí của mô hình, thử lại sau", True
        if r.status_code in (400, 401, 403) and ("API key" in msg or "API_KEY" in msg or st in ("UNAUTHENTICATED", "PERMISSION_DENIED")):
            return None, "API key không hợp lệ hoặc không có quyền", False
        if r.status_code == 404:
            return None, f"không có mô hình {model}", True
        if r.status_code >= 500:
            return None, f"máy chủ Gemini lỗi ({r.status_code})", True
        return None, f"lỗi API ({r.status_code})", False

    def respond(self, text: str, history: list[tuple[str, str]] | None = None) -> tuple[dict | None, str]:
        """Trả (câu trả lời, "") hoặc (None, lý do không dùng được). history: [(role, text)] các lượt trước, đã rút gọn."""
        base = []
        for role, txt in (history or [])[-6:]:
            if txt:
                base.append({"role": "model" if role == "assistant" else "user", "parts": [{"text": txt[:1500]}]})
        while base and base[0]["role"] != "user":
            base.pop(0)
        base.append({"role": "user", "parts": [{"text": text}]})
        why = "không gọi được mô hình"
        for model in self.models:
            ans, why, retry = self._run(model, list(base))
            if ans is not None or not retry:
                return ans, why
        return None, why

    def _run(self, model: str, contents: list) -> tuple[dict | None, str, bool]:
        used, t0, d, n0 = [], time.perf_counter(), None, len(contents)
        for _ in range(MAX_TOOL_ROUNDS):
            d, err, retry = self._call(model, contents)
            if d is None:
                return None, err, retry
            cands = d.get("candidates") or []
            if not cands:
                return None, "mô hình chặn câu hỏi này", False
            cand = cands[0]
            parts = (cand.get("content") or {}).get("parts") or []
            calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not calls:
                if cand.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "RECITATION"):
                    return None, "mô hình từ chối trả lời câu này", False
                break
            contents.append({"role": "model", "parts": parts})       # giữ nguyên (kể cả thoughtSignature) như API yêu cầu
            resp = []
            for fc in calls:
                try:
                    out = self.tool(fc.get("name", ""), dict(fc.get("args") or {}), used)
                except Exception as ex:  # noqa: BLE001 - lỗi công cụ trả về cho mô hình, không làm dừng app
                    out = f"Lỗi: {ex}"
                fr = {"name": fc.get("name", ""), "response": {"result": out}}
                if fc.get("id"):
                    fr["id"] = fc["id"]
                resp.append({"functionResponse": fr})
            contents.append({"role": "user", "parts": resp})
        else:
            return None, "mô hình gọi công cụ quá nhiều lần", False
        answer = "\n".join(p.get("text", "") for p in parts if "text" in p and not p.get("thought")).strip()
        if not answer:
            return None, "mô hình không trả lời", False
        # number-guard: nguồn hợp lệ = lịch sử + câu hỏi (trước lượt này) + kết quả công cụ lượt này + lời dặn hệ thống.
        # Chữ mô hình tự viết trong lượt này KHÔNG được tính là nguồn (tránh số bịa tự hợp thức hóa).
        srcs = [p["text"] for c in contents[:n0] for p in c["parts"] if "text" in p]
        srcs += [str(p["functionResponse"]["response"].get("result", "")) for c in contents[n0:] for p in c["parts"]
                 if "functionResponse" in p]
        answer, bad_codes = fix_codes(answer, list(self.bot.a.ids))
        if bad_codes:
            return None, f"câu trả lời nhắc mã doanh nghiệp không có thật ({', '.join(bad_codes[:5])}) nên bị chặn", False
        bad = unverified(answer, srcs + [self.system])
        if bad:
            return None, f"câu trả lời có số không khớp engine ({', '.join(bad[:5])}) nên bị chặn", False
        return {"intent": "LLM", "title": "", "lines": [answer], "table": None, "notes": [], "sources": "",
                "confidence": 0.9, "used": used, "model": d.get("modelVersion", model),
                "ms": (time.perf_counter() - t0) * 1000}, "", False
