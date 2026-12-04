"""Conversational Q&A over the figures (wraps ask.Asker without changing it).

On top of the single-question box:
- Remembers the conversation context: company, metric and year of the previous question ("còn năm 2023 thì sao?",
  "so với C001?", "vì sao?", "của C005?").
- New answer types: greeting and capabilities; metric definitions and meaning; engine alert thresholds; company list;
  strengths and weaknesses; signals the engine raised; improvement hints with the cash released by bringing DSO and
  inventory days to the industry median; working-capital what-if typed in words ("nếu C012 giảm DSO xuống 60 ngày").
- Suggested follow-up questions after every answer.

Still deterministic, offline and free of language models: every number comes from the verified metric table, the engine
output and the thresholds declared in signals.TH. The conversation state (ctx) is kept by the UI and passed in, so one
ChatBot object can serve many sessions.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import app_guide as G
from . import metrics as M
from . import periods as PR
from . import signals as S
from .ask import (DIRECTION, HEALTH_VI, KEY_METRICS, LABEL, RAW_FIELDS, SEV_VI, Asker, fmt, reason_text, vn)
from .qa import detect_metric, detect_quantities, norm

# ---- what each metric means (plain-language explanation)
MEANING = {
    "revenue_growth_pct": "Tốc độ tăng doanh thu so với năm trước.",
    "gross_margin_pct": "Phần doanh thu còn lại sau giá vốn hàng bán; phản ánh khả năng định giá và kiểm soát chi phí sản xuất.",
    "operating_margin_pct": "Lợi nhuận từ hoạt động kinh doanh chính trên mỗi đồng doanh thu, sau chi phí bán hàng và quản lý.",
    "net_margin_pct": "Lợi nhuận sau thuế trên mỗi đồng doanh thu.",
    "current_ratio_x": "Tài sản ngắn hạn chia nợ ngắn hạn; trên 1 nghĩa là tài sản ngắn hạn đủ trang trải nợ ngắn hạn.",
    "quick_ratio_x": "Như current ratio nhưng chỉ tính tiền và phải thu (bỏ tồn kho), nên khắt khe hơn.",
    "total_debt_vnd_mn": "Tổng vay ngắn hạn và vay dài hạn.",
    "debt_to_assets_pct": "Tỷ trọng tài sản được tài trợ bằng nợ vay; càng cao thì đòn bẩy càng lớn.",
    "debt_to_equity_x": "Nợ vay chia vốn chủ sở hữu; đo mức đòn bẩy tài chính.",
    "roa_pct": "Lợi nhuận sau thuế trên tổng tài sản bình quân; đo hiệu quả sử dụng tài sản.",
    "roe_pct": "Lợi nhuận sau thuế trên vốn chủ sở hữu bình quân; đo hiệu quả sử dụng vốn của cổ đông.",
    "cfo_margin_pct": "Dòng tiền từ hoạt động kinh doanh trên doanh thu: mỗi đồng doanh thu mang về bao nhiêu tiền thật.",
    "cfo_to_net_income_x": "Dòng tiền kinh doanh chia lợi nhuận sau thuế; đo chất lượng lợi nhuận. Dưới 1 kéo dài nghĩa là "
                           "lợi nhuận chưa chuyển thành tiền (thường vì phải thu hoặc tồn kho tăng).",
    "free_cash_flow_vnd_mn": "Tiền còn lại sau khi chi đầu tư tài sản cố định (CFO cộng CAPEX mang dấu âm).",
    "dso_days": "Số ngày bình quân để thu được tiền từ khách hàng sau khi bán chịu.",
    "inventory_days": "Số ngày bình quân hàng hóa nằm trong kho trước khi bán được.",
    "dpo_days": "Số ngày bình quân doanh nghiệp trả tiền cho nhà cung cấp.",
    "interest_coverage_x": "Lợi nhuận hoạt động chia chi phí lãi vay: lợi nhuận gấp bao nhiêu lần tiền lãi phải trả.",
    "working_capital_vnd_mn": "Tài sản ngắn hạn trừ nợ ngắn hạn.",
}


def _n(v, d=1):
    return vn(abs(v), d)


# ---- engine thresholds per metric: (TH key, description; {v} is the threshold's absolute value)
THRESH = {
    "gross_margin_pct": [("gm_d1", "Biên gộp giảm từ {v} điểm % trong 1 năm → tín hiệu GM_DECLINE"),
                         ("gm_d2", "hoặc giảm từ {v} điểm % trong 2 năm → GM_DECLINE"),
                         ("impr_gm", "Biên gộp tăng từ {v} điểm % hai năm liền → tín hiệu tích cực MARGIN_IMPROVEMENT")],
    "operating_margin_pct": [("om_d2", "Biên LN hoạt động giảm từ {v} điểm % trong 2 năm → OM_PRESSURE"),
                             ("low_om", "Biên LN hoạt động dưới {v}% (hoặc biên ròng âm) → LOW_MARGIN")],
    "net_margin_pct": [("low_om", "Biên ròng âm, hoặc biên LN hoạt động dưới {v}% → LOW_MARGIN")],
    "cfo_to_net_income_x": [("cfo_ni", "CFO/LNST dưới {v}× (khi có lãi) → CFO_WEAK"),
                            ("cfo_ni_severe", "dưới {v}× là bậc nặng, góp phần vào LIQUIDITY_PRESSURE và leo thang mức HIGH"),
                            ("cfo_ni_good", "từ {v}× trở lên được coi là dòng tiền tốt (điều kiện của STRONG_GROWTH, STRONG_LIQUIDITY)")],
    "cfo_margin_pct": [("cfo_margin_liq", "CFO / doanh thu dưới {v}% được coi là tiền yếu trong tín hiệu LIQUIDITY_PRESSURE")],
    "dso_days": [("ar_gap", "Phải thu tăng nhanh hơn doanh thu từ {v} điểm % → điều kiện 1 của AR_RISK"),
                 ("ar_peer", "kèm DSO cuối kỳ từ {v} lần trung vị ngành → AR_RISK"),
                 ("dso_rise", "hoặc kèm DSO cuối kỳ tăng từ {v} ngày trong 2 năm → AR_RISK")],
    "inventory_days": [("inv_gap", "Tồn kho tăng nhanh hơn doanh thu từ {v} điểm % → điều kiện 1 của INV_RISK"),
                       ("dio_peer", "kèm số ngày tồn kho cuối kỳ từ {v} lần trung vị ngành → INV_RISK"),
                       ("dio_rise", "hoặc kèm số ngày tồn kho cuối kỳ tăng từ {v} ngày trong 2 năm → INV_RISK")],
    "debt_to_assets_pct": [("high_da", "Nợ vay / tổng tài sản từ {v}% → HIGH_LEVERAGE"),
                           ("da_d1", "D/A tăng từ {v} điểm % trong năm, kèm nợ vay tăng mạnh → DEBT_EXPANSION"),
                           ("da_distress", "D/A từ {v}% là điều kiện của kịch bản DISTRESS_BASELINE")],
    "total_debt_vnd_mn": [("debt_g", "Nợ vay tăng từ {v}% trong năm, kèm D/A tăng → DEBT_EXPANSION"),
                          ("delev_g", "Nợ vay giảm từ {v}% và D/A giảm → tín hiệu tích cực DELEVERAGING")],
    "interest_coverage_x": [("icr", "ICR dưới {v}× → INTEREST_BURDEN"),
                            ("icr_crit", "ICR dưới {v}× kèm đòn bẩy cao là bậc nghiêm trọng"),
                            ("icr_drop", "ICR còn không quá {v} lần mức 2 năm trước (giảm từ 40%) → INTEREST_BURDEN")],
    "current_ratio_x": [("cr_min", "Current ratio từ {v}× (kèm top 25% ngành và dòng tiền tốt) → STRONG_LIQUIDITY")],
}
THRESH["debt_to_equity_x"] = THRESH["debt_to_assets_pct"]
THRESH["roe_pct"] = THRESH["net_margin_pct"]

# ---- management hints when a metric is worse than the industry median
ACTIONS = {
    "dso_days": "Siết chính sách bán chịu: rút ngắn hạn thanh toán, chiết khấu khi trả sớm, theo dõi tuổi nợ và thu hồi các khoản quá hạn.",
    "inventory_days": "Giảm tồn kho: xử lý hàng chậm luân chuyển, đặt hàng theo nhu cầu thực, rà soát kế hoạch sản xuất.",
    "gross_margin_pct": "Bảo vệ biên gộp: rà soát giá vốn nguyên liệu, đàm phán nhà cung cấp, điều chỉnh giá bán và cơ cấu sản phẩm.",
    "net_margin_pct": "Kiểm soát chi phí bán hàng và quản lý; ưu tiên dòng sản phẩm có biên lợi nhuận cao.",
    "roe_pct": "Nâng hiệu quả vốn: cải thiện biên lợi nhuận và vòng quay tài sản trước khi mở rộng.",
    "cfo_margin_pct": "Chuyển lợi nhuận thành tiền: thu hồi công nợ và giảm tồn kho để dòng tiền kinh doanh dương trở lại.",
    "cfo_to_net_income_x": "Cải thiện chất lượng lợi nhuận: đối chiếu doanh thu ghi nhận với tiền thu thực tế, xử lý phải thu tăng nhanh.",
    "debt_to_assets_pct": "Giảm đòn bẩy: hạn chế vay mới, dùng dòng tiền tự do trả nợ, cân nhắc tăng vốn chủ.",
    "interest_coverage_x": "Giảm gánh nặng lãi vay: tái cơ cấu nợ, ưu tiên trả các khoản lãi suất cao, kéo dài kỳ hạn.",
    "current_ratio_x": "Tăng thanh khoản: chuyển bớt nợ ngắn hạn sang dài hạn, giữ thêm tiền dự phòng.",
    "revenue_growth_pct": "Tìm động lực tăng trưởng có lãi: mở kênh bán, sản phẩm mới; tránh tăng doanh thu bằng cách nới bán chịu.",
}

# a wording of each metric that is sure to be recognised (used when filling context into a follow-up question)
ALIAS = {"dso_days": "DSO", "inventory_days": "số ngày tồn kho", "cfo_to_net_income_x": "CFO/LNST",
         "interest_coverage_x": "ICR", "debt_to_assets_pct": "nợ vay / tổng tài sản", "roe_pct": "ROE", "roa_pct": "ROA",
         "current_ratio_x": "current ratio", "free_cash_flow_vnd_mn": "free cash flow", "dpo_days": "DPO"}

W_DEFINE = r"\bla gi\b|nghia la|y nghia|dinh nghia|cong thuc|cach tinh|tinh nhu the nao|tinh the nao|hieu the nao|hieu la|dung de lam gi|de lam gi"
W_LIST = r"danh sach (doanh nghiep|cong ty)|(nhung|cac) (doanh nghiep|cong ty) nao\b(?! (co|bi|o|dang|lo|rui|tang|giam))|gom (nhung )?(doanh nghiep|cong ty)|" \
         r"co (bao nhieu|may) (doanh nghiep|cong ty)\s*$|co (bao nhieu|may) (doanh nghiep|cong ty) (trong|tat ca)|liet ke (doanh nghiep|cong ty)"
W_RECO = r"nen lam gi|can lam gi|phai lam gi|giai phap|de xuat|bien phap|hanh dong|goi y cai thien|lam sao de|lam the nao de|" \
         r"cai thien (nhu the nao|the nao|bang cach|ra sao)|cach cai thien|khuyen nghi cai thien|cai thien gi"
W_SW = r"diem manh|uu diem|the manh|lam tot|diem yeu|nhuoc diem|han che|yeu kem|kem o dau|manh o dau|yeu o dau|diem can cai thien"
W_SIGNAL = r"tin hieu|dau hieu|co canh bao gi|canh bao gi|bat nhung"
W_WHATIF = r"\bneu\b|gia su|gia dinh|what if|whatif|mo phong"
W_INDUSTRY = r"doanh nghiep nao|cong ty nao|toan nganh|ca nganh|cac doanh nghiep|tat ca|nhung doanh nghiep|bao nhieu doanh nghiep|" \
             r"cao nhat|thap nhat|xep hang|rui ro nhat|lanh manh nhat|danh sach|trung vi nganh|binh quan nganh|trung binh nganh"
W_FOLLOW = r"^con\b|thi sao|the con|\bcon .*(thi sao|nua)|nua khong|^vay\b|^the\b|nam truoc|nam ngoai|qua cac nam|xu huong|ra sao$"
# questions about the system itself ("có dùng AI không?", "số liệu lấy từ đâu?"); a bare "ai" is not matched because it also means "who"
W_ABOUT = r"(dung|su dung|ung dung|cong nghe|co phai) (ai|tri tue nhan tao|mo hinh ngon ngu|llm|chatgpt|gpt)\b|tri tue nhan tao|" \
          r"mo hinh ngon ngu|\bllm\b|chatgpt|(he thong|ban|app|ung dung) hoat dong (the nao|ra sao|nhu the nao)|" \
          r"(so lieu|du lieu|con so) (lay )?tu dau|lam sao (biet|dam bao)|co chinh xac khong|co dang tin"
# questions asking for a legal or going-concern verdict: answer with a limitation note
W_VERDICT = r"gian lan|lua dao|lam gia|thao tung|pha san|vo no|vi pham"
# questions asking for a lending/investment recommendation: still answer with figures, plus a limitation note
W_ADVICE = r"cho vay|cap tin dung|giai ngan|nen dau tu|co nen dau tu|mua co phieu|ban co phieu|rot von"
# frequently asked questions about the method
W_TRUST = r"lam sao .{0,30}(biet|dam bao|kiem tra)|(so lieu|du lieu|ket qua|con so|tinh toan) .{0,15}(dung|chinh xac) (khong|chua)|" \
          r"do chinh xac|sai so|co the sai|co sai khong|co bao gio sai|tin (tuong )?duoc khong|kiem chung (the nao|ra sao|nhu the nao)"
W_MEDIAN = r"trung vi .{0,40}(trung binh|binh quan)|(trung binh|binh quan) .{0,40}trung vi|(vi sao|tai sao|sao lai) .{0,25}trung vi"
W_METHOD = r"(tieu chi|dua (tren|vao)|co che|phuong phap|logic|nguyen tac) .{0,25}(canh bao|xep muc|danh gia|cham diem)|" \
           r"(canh bao|xep muc|danh gia) .{0,25}(dua (tren|vao)|tieu chi|co che|phuong phap)|" \
           r"(he thong|engine) (canh bao|danh gia|xep muc) (the nao|ra sao|nhu the nao)"
W_SIGLIST = r"(nhung|cac|co nhung|bao nhieu|may) (loai )?tin hieu|tin hieu (canh bao )?(nao|gi)\b|danh sach tin hieu"
W_METLIST = r"(nhung|cac|bao nhieu|may) chi (tieu|so)\b(?! (cua|nao (cao|thap|tot|xau)))|chi tieu nao (duoc )?(tinh|dung)|danh sach chi tieu|tinh nhung chi tieu"
W_SEVCOUNT = r"(bao nhieu|may) (doanh nghiep|cong ty).{0,25}(canh bao|o muc|moi muc|tung muc)|phan bo muc canh bao|so luong .{0,10}canh bao"
W_LEVEL = r"critical|high|medium|low|nghiem trong|muc cao|trung binh|muc thap"
W_CCC = r"chu ky (chuyen doi )?tien( mat)?|cash conversion|\bccc\b|chu ky vong quay tien"
W_TURN = r"vong quay (hang |khoan )?(ton kho|phai thu)"
W_DPO = r"ky (tra tien|phai tra) (binh quan|trung binh)|so ngay (phai tra|tra tien)|thoi gian tra (tien )?(cho )?nha cung cap"
W_RATE = r"lai suat (tang|len|cao)|tang lai suat"
W_DEBTDEP = r"phu thuoc (nhieu )?(vao )?(vay|no)|vay no nhieu nhat|(no|vay) nhieu nhat|don bay (cao|lon) nhat"
W_YEARS = r"\d+ nam (qua|gan day|lien)|qua (cac|nhung) nam|cac nam qua|theo (tung )?nam|dien bien"
W_OFFTOPIC = r"thoi tiet|bong da|the thao|am nhac|bai hat|phim\b|nau an|mon an|gia vang|bitcoin|tien ao|chinh tri|xo so|" \
             r"chung khoan hom nay|ty gia|du lich|tinh yeu|ke chuyen|lam tho|viet tho"
W_SECTOR = r"thuoc nganh|nganh gi|linh vuc gi|kinh doanh gi|san xuat gi|hoat dong trong (nganh|linh vuc)"

# example questions for the «Có phải bạn muốn hỏi…» (did you mean…) hint when a question is not recognised ({c}: company, {y}: year)
BANK = ["Tình hình tài chính {c}", "Điểm mạnh và điểm yếu của {c}", "{c} nên làm gì để cải thiện?",
        "Engine bật những tín hiệu nào cho {c}?", "Nếu {c} đưa DSO về trung vị ngành thì sao?", "DSO của {c} năm {y}",
        "ROE của {c} qua các năm", "Doanh thu của {c} năm {y}", "Lợi nhuận sau thuế của {c} năm {y}",
        "{c} qua các năm", "Chu kỳ chuyển đổi tiền của {c}", "Vòng quay tồn kho của {c}", "Thông tin {c}",
        "Doanh nghiệp nào rủi ro nhất năm {y}?", "Doanh nghiệp nào lành mạnh nhất năm {y}?",
        "Có bao nhiêu doanh nghiệp bị cảnh báo năm {y}?", "Doanh nghiệp nào lỗ năm {y}?",
        "Doanh nghiệp nào có dòng tiền âm năm {y}?", "Tình hình tài chính toàn ngành năm {y}", "Danh sách doanh nghiệp",
        "Những chỉ tiêu nào được tính?", "Có những tín hiệu cảnh báo nào?", "Hệ thống cảnh báo dựa trên tiêu chí gì?",
        "Điểm rủi ro được tính thế nào?", "Làm sao biết kết quả đúng?", "Hệ thống có dùng AI không?",
        "Vì sao dùng trung vị ngành?", "CFO/LNST là gì?", "Ngưỡng cảnh báo ICR", "Doanh nghiệp nào có ICR thấp nhất?",
        "Doanh nghiệp nào nợ vay nhiều nhất?", "Doanh nghiệp nào cải thiện nhiều nhất?"]
STOP = {"cua", "la", "co", "khong", "nao", "the", "thi", "va", "voi", "nam", "cho", "toi", "biet", "gi", "nhung", "cac", "duoc",
        "bao", "nhieu", "sao", "nhu", "hay", "o", "trong", "ra", "doanh", "nghiep", "cong", "ty"}


class ChatBot:
    def __init__(self, asker: Asker, full: pd.DataFrame, th: dict | None = None, quarterly: PR.Quarterly | None = None):
        self.a, self.full = asker, full
        self.qt = quarterly                           # quarterly statements (periods.Quarterly) or None
        self.th = S.TH if th is None else th          # the threshold profile the engine ran with (TH or TH_VN)
        self.th_name = "TH_VN" if self.th.get("level_rules") else "TH"
        self.years = asker.years
        self.phrase = {}
        for col in set(LABEL) | set(ALIAS):
            for cand in [ALIAS.get(col), LABEL.get(col)]:
                if cand and self.metric(self.normalize(cand)) == col:
                    self.phrase[col] = cand
                    break

    # ---------------- helpers ----------------
    def normalize(self, text: str) -> str:
        t0 = norm(text)
        t1 = re.sub(r"\s*/\s*", " / ", re.sub(r"[^\w/%.,\s]|(?<!\d)[.,]|[.,](?!\d)", " ", t0))
        return self.a.fix_typos(re.sub(r"\s+", " ", t1).strip())[0]

    def metric(self, t: str):
        mtr = detect_metric(t)
        if mtr is None and re.search(r"tang truong doanh thu|toc do tang doanh thu", t):
            mtr = "revenue_growth_pct"
        if mtr:
            return mtr
        for pat, f, _, _ in RAW_FIELDS:
            if re.search(r"\b(?:" + pat + r")\b", t):
                return f
        qty = detect_quantities(t)
        return qty[0][0] if qty else None

    def years_in(self, t: str) -> list[int]:
        return sorted({int(y) for y in re.findall(r"(?<![<>])\b(20\d\d)\b(?![.,]\d)", t)})

    def frow(self, cid, y):
        r = self.full[(self.full.company_id == cid) & (self.full.fiscal_year == y)]
        return r.iloc[0] if len(r) else None

    def short(self, c):
        return f"{c} ({self.a.eng.names[c].replace(' JSC', '')})"

    @staticmethod
    def pack(intent, title, lines=None, table=None, notes=None, sources="", conf=0.95):
        return {"intent": intent, "title": title, "lines": lines or [], "table": table, "notes": notes or [],
                "sources": sources, "confidence": conf}

    # ---------------- dispatch ----------------
    def respond(self, text: str, ctx: dict | None = None) -> tuple[dict, dict]:
        """Answer one turn. ctx: {"cids", "col", "year"} of the previous question. Returns (answer, new ctx)."""
        a, new = self._respond(text, ctx)
        t = self.normalize(text or "")
        # fraud/bankruptcy questions: state the limitation before giving the risk signals
        if re.search(W_VERDICT, t) and a.get("intent") not in ("HELP", "OUT_OF_SCOPE"):
            a["lines"] = ["Hệ thống không kết luận gian lận, phá sản hay vi phạm; dưới đây là tín hiệu rủi ro tài chính từ số liệu "
                          "để người phân tích xem xét."] + list(a.get("lines") or [])
        elif re.search(W_ADVICE, t) and a.get("intent") not in ("HELP", "OUT_OF_SCOPE", "OUT_OF_SCOPE_ADVICE"):
            a["lines"] = ["Hệ thống không đưa khuyến nghị cho vay hay đầu tư; dưới đây là sức khỏe tài chính từ số liệu để người "
                          "phân tích tự đánh giá."] + list(a.get("lines") or [])
        # question not recognised: suggest the closest questions the assistant can answer instead of a bare «not recognised»
        if a.get("intent") == "HELP" and (text or "").strip():
            near = self.closest(t, (ctx or {}).get("cids") or [])
            a["lines"] = ["Có phải bạn muốn hỏi một trong các câu dưới đây? Bấm vào gợi ý để hỏi ngay."] + list(a.get("lines") or [])
            a["suggest"] = near
            a["unknown"] = True
        return a, new

    def closest(self, t: str, cids: list) -> list[str]:
        """The 3 example questions closest to the input (shared normalised keywords weighted by rarity), with company/year filled in."""
        import difflib
        c = (self.a.companies(t, t) or cids or [self.a.out[self.a.out.fiscal_year == self.years[-1]]
                                                 .sort_values("priority_rank").company_id.iloc[0]])[0]
        cands = [s.format(c=c, y=self.years[-1]) for s in BANK]
        words = {w for w in t.split() if w not in STOP and len(w) > 1}
        df = {}
        for s in cands:
            for w in set(self.normalize(s).split()):
                df[w] = df.get(w, 0) + 1
        scored = []
        for i, s in enumerate(cands):
            ns = self.normalize(s)
            sw = set(ns.split())
            hit = sum(1.0 / df.get(w, 1) for w in words & sw)
            scored.append((hit + 0.3 * difflib.SequenceMatcher(None, t, ns).ratio(), -i, s))
        scored.sort(reverse=True)
        if scored[0][0] < 0.35:   # nothing similar: suggest typical questions
            return [cands[0], cands[13], cands[24]]
        return [s for *_, s in scored[:3]]

    def _respond(self, text: str, ctx: dict | None = None) -> tuple[dict, dict]:
        ctx = dict(ctx or {})
        raw = (text or "").strip()
        if not raw:
            return self.finish(self.a.help("Chưa có câu hỏi."), ctx, [], None, [])
        t = self.normalize(raw)
        cids, col, yrs = self.a.companies(raw, t), self.metric(t), self.years_in(t)
        r = self.period(t, cids, col, ctx)
        if r is not None:
            return r
        r = self.extra(raw, t, cids, col, yrs, ctx)
        if r is not None:
            return r

        # "So sánh C005 và C007" with no metric -> overall comparison (instead of picking a metric)
        if len(cids) >= 2 and col is None and re.search(r"so sanh|\bvs\b|doi chieu", t) \
                and not re.search(r"tinh hinh|tong quan|suc khoe", t):
            return self._respond("So sánh tình hình tài chính " + " và ".join(cids[:4]) +
                                 (f" năm {yrs[-1]}" if yrs else ""), ctx)
        # "điểm rủi ro tính thế nào?" (how is the risk score computed) -> explain the engine's risk_score formula
        if not cids and re.search(r"diem rui ro|risk score|risk_score|muc canh bao", t) \
                and re.search(W_DEFINE + r"|giai thich|tinh (ra )?sao|xep muc", t):
            return self.finish(self.risk_score_def(), ctx, ctx.get("cids", []), None, [])
        # "tồn kho của C004 tăng bao nhiêu?" (how much did inventory grow) -> change vs prior year, not the balance
        if len(cids) == 1 and col and len(yrs) <= 1 and re.search(r"(tang|giam) (them )?bao nhieu|thay doi bao nhieu", t) \
                and not re.search(r"phan tram|%", t):
            y1 = yrs[-1] if yrs else self.years[-1]
            r = self.change_value(cids[0], col, y1)
            if r is not None:
                return self.finish(r, ctx, cids, col, [y1])
        # "tóm tắt ngành", "ngành thế nào?" -> industry overview (do not reuse the previous company)
        if not cids and col is None and re.search(r"\bnganh\b", t) and not re.search(W_INDUSTRY, t) \
                and re.search(r"tom tat|tinh hinh|tong quan|the nao|ra sao|suc khoe|danh gia|nhan xet", t):
            return self._respond(f"Tình hình tài chính toàn ngành năm {yrs[-1] if yrs else self.years[-1]}", ctx)

        if not cids and col is None:
            r = self.smalltalk(t)
            if r:
                return self.finish(r, ctx, ctx.get("cids", []), ctx.get("col"), [])
        if not cids and col and re.search(W_DEFINE, t):
            return self.finish(self.define(col), ctx, ctx.get("cids", []), col, [])
        if re.search(r"\bnguong\b", t) and not cids:
            return self.finish(self.thresholds(col), ctx, ctx.get("cids", []), col, [])
        if not cids and re.search(W_LIST, t):
            return self.finish(self.company_list(yrs[-1] if yrs else self.years[-1]), ctx, [], None, yrs)

        # ---- fill in the previous question's context
        add, used = [], []
        industry = bool(re.search(W_INDUSTRY, t))
        prev_c, prev_col, prev_y = ctx.get("cids") or [], ctx.get("col"), ctx.get("year")
        follow = bool(re.search(W_FOLLOW, t)) or len(t.split()) <= 5
        why = bool(re.search(r"vi sao|tai sao|giai thich|ly do|nguyen nhan", t))
        first = None
        # borrow the previous company only for a follow-up (short, "còn…", "vì sao") or a single-metric question;
        # a long, complete question without a company does not inherit the old one
        about_co = bool(re.search("|".join([W_RECO, W_SW, W_SIGNAL, W_WHATIF, r"tinh hinh|tong quan|suc khoe"]), t))
        if not cids and prev_c and not industry and (follow or why or about_co or col is not None):
            pick = prev_c[:1] if why else prev_c[:2]   # "vì sao?" (why) after a comparison: explain the main company
            add += pick; used.append(" và ".join(pick))
        elif len(cids) == 1 and prev_c and cids[0] not in prev_c and re.search(r"\bso voi\b|so sanh|\bvs\b|\bvoi\b", t):
            add.append(prev_c[0]); used.append(f"so sánh với {prev_c[0]}"); first = prev_c[0]
        if col is None and prev_col and follow and not re.search(r"tinh hinh|tong quan|suc khoe|danh gia|" + W_RECO + "|" + W_SW + "|" + W_SIGNAL, t) \
                and prev_col in self.phrase and (add or cids or industry):
            add.append(self.phrase[prev_col]); used.append(LABEL.get(prev_col, prev_col))
        if not yrs and prev_y and (add or used):
            mm = re.search(r"nam (truoc|ngoai)", t)
            if re.search(r"so voi nam (truoc|ngoai)", t) and prev_y - 1 in self.years:
                # "so với năm trước thì sao" after a 2023 question: compare 2022 with 2023 (used to fall back to the last 2 years)
                add.append(f"thay đổi năm {prev_y - 1} và năm {prev_y}"); used.append(f"năm {prev_y - 1} so với {prev_y}")
            elif mm and not re.search(r"so voi nam", t) and prev_y - 1 in self.years:
                add.append(f"năm {prev_y - 1}"); used.append(f"năm {prev_y - 1}")
            elif not re.search(r"qua cac nam|xu huong|nam (truoc|ngoai)", t):
                add.append(f"năm {prev_y}"); used.append(f"năm {prev_y}")
        aug = raw + (" " + " ".join(add) if add else "")
        if add:
            t = self.normalize(aug)
            cids, col, yrs = self.a.companies(aug, t), self.metric(t), self.years_in(t)
            if first in cids:   # keep the previous company as the main one
                cids = [first] + [c for c in cids if c != first]
        notes = [f"Hiểu theo ngữ cảnh câu trước: {', '.join(used)}."] if used else []

        bad = [y for y in yrs if y not in self.years]
        y = yrs[-1] if yrs and not bad else self.years[-1]
        if len(cids) == 1 and not bad and self.frow(cids[0], y) is not None:
            c = cids[0]
            r = None
            if re.search(W_WHATIF, t) and re.search(r"\bdso\b|ton kho|phai thu|von luu dong", t):
                r = self.whatif(c, y, t)
            elif re.search(W_RECO, t):
                r = self.recommend(c, y)
            elif re.search(W_SW, t):
                r = self.strengths(c, y, t)
            elif re.search(W_SIGNAL, t) and col is None:
                r = self.signals(c, y)
            if r is not None:
                if not yrs:
                    r["notes"].append(f"Câu hỏi không ghi năm nên dùng năm gần nhất có dữ liệu ({y}).")
                r["notes"] = notes + r["notes"]
                return self.finish(r, ctx, cids, col, [y])
        a = self.a.ask(aug)
        a["notes"] = notes + list(a.get("notes", []))
        if not cids:   # industry-wide question: the top company in the answer becomes the context for the next one ("vì sao?")
            m = re.search(r"\bC\d{3}\b", a["title"])
            cids = [m.group(0)] if m and a["intent"] not in ("HELP", "OUT_OF_SCOPE") else []
        return self.finish(a, ctx, cids, col, yrs)

    # ---------------- quarter / half-year / nine-month questions ----------------
    def period(self, t: str, cids: list, col, ctx: dict):
        """«Doanh thu 6 tháng đầu năm 2025 của FPT», «LNST quý 3/2026 của HPG», «DN nào có doanh thu 9 tháng cao nhất».
        Answers from the quarterly statements; None when the question names no period (fiscal-year flow continues)."""
        p = PR.parse(t)
        if p is None:
            return None
        short = len(t.split()) <= 6 or bool(re.search(W_FOLLOW, t))
        if p.year is None and p.kind != "ttm" and ctx.get("pyear") and short:   # «còn 9 tháng thì sao» keeps the year
            p = PR.Period(p.kind, p.quarters, ctx["pyear"])
        if self.qt is None:
            r = self.pack("PERIOD", "Bộ dữ liệu này chỉ có số liệu theo năm",
                          [f"Không có báo cáo quý nên không tính được số {p.label()}. Hỏi theo năm, ví dụ "
                           f"«doanh thu năm {self.years[-1]}»."], conf=0.9)
            return self.finish(r, ctx, cids or ctx.get("cids", []), col, [])
        rank = bool(re.search(r"cao nhat|thap nhat|lon nhat|nho nhat|nhieu nhat|it nhat|\btop\b|xep hang|dung dau", t))
        notes = []
        if not cids and not rank and ctx.get("cids"):
            cids = list(ctx["cids"])
            notes.append(f"Hiểu theo ngữ cảnh câu trước: {', '.join(cids)}.")
        if col is None and ctx.get("col") and short:
            col = ctx["col"]
        cols = [col] if col else ["revenue_vnd_mn", "gross_profit_vnd_mn", "net_income_vnd_mn",
                                  "net_cash_from_operating_activities_vnd_mn"]
        src = "datapack_real/quarterly/quarterly.csv (báo cáo tài chính quý, VNDirect)"
        how = ("Kết quả kinh doanh và dòng tiền: cộng các quý trong kỳ; số dư bảng cân đối: lấy cuối kỳ. Báo cáo quý chưa "
               "kiểm toán nên tổng 4 quý có thể lệch báo cáo năm đã kiểm toán.")
        if col and not self.qt.supports(col):
            lab = LABEL.get(col, col)
            r = self.pack("PERIOD", f"{lab} chỉ có theo năm",
                          [f"{lab} cần số bình quân hoặc chuẩn ngành nên engine chỉ tính theo năm tài chính. Theo kỳ "
                           "có: doanh thu, giá vốn, lợi nhuận gộp, lợi nhuận hoạt động, lợi nhuận trước/sau thuế, CFO, "
                           "dòng tiền đầu tư/tài chính, các số dư bảng cân đối và biên lợi nhuận."], conf=0.8)
            return self.finish(r, ctx, cids, col, [])
        if not cids:
            if not rank:
                return None
            c0 = cols[0]
            keys, y = self.qt.resolve(p, None)
            asc = bool(re.search(r"thap nhat|nho nhat|it nhat", t))
            tb = self.qt.rank(c0, keys, n=10, asc=asc)
            lab = LABEL.get(c0, c0)
            if tb.empty:
                return self.finish(self.pack("PERIOD", f"Chưa có đủ số liệu {p.label(y)}", [], conf=0.7), ctx, [], c0, [])
            tb.insert(1, "Doanh nghiệp", tb.company_id.map(lambda c: self.a.eng.names.get(c, c)))
            top = tb.iloc[0]
            lines = [f"{'Thấp' if asc else 'Cao'} nhất: {self.short(top.company_id)}, {fmt(c0, top.value)}."]
            tb["value"] = [fmt(c0, v) for v in tb.value]
            tb = tb.rename(columns={"company_id": "Mã", "value": lab})
            r = self.pack("PERIOD", f"{lab} {p.label(y)}: {'thấp' if asc else 'cao'} nhất", lines, tb,
                          [how, "Chỉ tính doanh nghiệp có đủ các quý của kỳ."], src)
            r["pyear"] = y
            return self.finish(r, ctx, [], c0, [])
        if len(cids) > 1 or len(cols) > 1:
            rows, lines = [], []
            for c in cids[:6]:
                keys, y = self.qt.resolve(p, c)
                for cc in cols:
                    cur = self.qt.value(c, cc, keys)
                    prv = self.qt.value(c, cc, self.qt.prior(keys))
                    ch = (cur["value"] / prv["value"] - 1) * 100 if cur["value"] is not None and prv["value"] \
                        and prv["value"] > 0 and not cc.endswith(("_pct", "_x")) else None
                    rows.append({"Mã": c, "Kỳ": p.label(y), "Chỉ tiêu": LABEL.get(cc, cc), "Giá trị": fmt(cc, cur["value"]),
                                 "Cùng kỳ năm trước": fmt(cc, prv["value"]), "Thay đổi": vn(ch, 1, plus=True) + "%" if ch is not None else "—"})
                    if cur["missing"]:
                        notes.append(f"{c}: chưa có " + ", ".join(f"quý {k % 10}/{k // 10}" for k in cur["missing"]) + ".")
            lab = LABEL.get(cols[0], cols[0]) if len(cols) == 1 else "Kết quả kinh doanh"
            for c in cids[:6]:
                keys, y = self.qt.resolve(p, c)
                v = self.qt.value(c, cols[0], keys)["value"]
                lines.append(f"{self.short(c)}: {LABEL.get(cols[0], cols[0])} {p.label(y)} {fmt(cols[0], v)}.")
            r = self.pack("PERIOD", f"{lab} {rows[0]['Kỳ']} — " + ", ".join(cids[:6]), lines, pd.DataFrame(rows),
                          notes + [how], src)
            r["pyear"] = y
            return self.finish(r, ctx, cids, col, [])
        c, cc = cids[0], cols[0]
        keys, y = self.qt.resolve(p, c)
        if p.kind == "span" and not p.quarters and keys:   # «quý gần nhất»: name the quarter that was used
            p = PR.Period("span", (keys[-1] % 10,), keys[-1] // 10)
        lab = LABEL.get(cc, cc)
        if p.kind == "by_quarter":
            tb = self.qt.table(c, cc, keys)
            if tb.empty:
                return self.finish(self.pack("PERIOD", f"Chưa có số liệu quý năm {y} của {c}", [], conf=0.7), ctx, cids, cc, [])
            for k in ("Giá trị", "Cùng kỳ năm trước"):
                tb[k] = [fmt(cc, v) for v in tb[k]]
            tb["Thay đổi %"] = [vn(v, 1, plus=True) + "%" if v is not None and pd.notna(v) else "—" for v in tb["Thay đổi %"]]
            parts = self.qt.value(c, cc, keys)["parts"]
            line = "; ".join(f"quý {k % 10}: {fmt(cc, v)}" for k, v in parts)
            r = self.pack("PERIOD", f"{lab} từng quý năm {y} — {self.short(c)}", [f"{lab} {self.short(c)} năm {y}: {line}."],
                          tb, notes + [how], src)
            r["pyear"] = y
            return self.finish(r, ctx, cids, cc, [])
        cur = self.qt.value(c, cc, keys)
        name = p.label(y, (keys[-1] // 10, keys[-1] % 10)) if keys else p.label(y)
        if cur["value"] is None:
            last = self.qt.latest(c)
            miss = ", ".join(f"quý {k % 10}/{k // 10}" for k in cur["missing"]) or "một số quý"
            r = self.pack("PERIOD", f"Chưa đủ số liệu {name} của {self.short(c)}",
                          [f"Thiếu {miss}." + (f" Quý gần nhất có báo cáo: quý {last[1]}/{last[0]}." if last else "")],
                          notes=notes + [how], sources=src, conf=0.8)
            r["pyear"] = y
            return self.finish(r, ctx, cids, cc, [])
        prv = self.qt.value(c, cc, self.qt.prior(keys))
        line = f"{lab} {name} của {self.short(c)}: **{fmt(cc, cur['value'])}**."
        if prv["value"] is not None:
            if cc.endswith(("_pct", "_x")):
                line += f" Cùng kỳ năm trước: {fmt(cc, prv['value'])}."
            elif prv["value"] > 0:
                line += f" Cùng kỳ năm trước: {fmt(cc, prv['value'])} ({vn((cur['value'] / prv['value'] - 1) * 100, 1, plus=True)}%)."
            else:
                line += f" Cùng kỳ năm trước: {fmt(cc, prv['value'])}."
        tb = self.qt.table(c, cc, keys) if len(keys) > 1 else None
        if tb is not None:
            for k in ("Giá trị", "Cùng kỳ năm trước"):
                tb[k] = [fmt(cc, v) for v in tb[k]]
            tb["Thay đổi %"] = [vn(v, 1, plus=True) + "%" if v is not None and pd.notna(v) else "—" for v in tb["Thay đổi %"]]
        r = self.pack("PERIOD", f"{lab} {name} — {self.short(c)}", [line], tb,
                      notes + ([how] if len(keys) > 1 else []), src)
        r["pyear"] = y
        return self.finish(r, ctx, cids, cc, [])

    def finish(self, a: dict, ctx: dict, cids, col, yrs) -> tuple[dict, dict]:
        y = yrs[-1] if yrs and yrs[-1] in self.years else None
        new = {"cids": list(cids or [])[:4], "col": col, "year": y or (ctx.get("year") if cids and cids == ctx.get("cids") else None)}
        if a.get("pyear"):
            new["pyear"] = a.pop("pyear")      # year of a quarter/half-year answer, for «còn 9 tháng thì sao»
        a["suggest"] = self.suggest(a, new)
        return a, new

    # ---------------- follow-up suggestions ----------------
    def suggest(self, a: dict, ctx: dict) -> list[str]:
        y = ctx.get("year") or self.years[-1]
        cids, col = ctx.get("cids") or [], ctx.get("col")
        it = a.get("intent", "")
        out = []
        o = self.a.out[self.a.out.fiscal_year == y].sort_values("priority_rank")
        if len(cids) == 1:
            c = cids[0]
            best = next((x for x in o.company_id[::-1] if x != c), None)
            if col:
                lab = self.phrase.get(col, LABEL.get(col, col))
                out += [f"{lab} của {c} qua các năm", f"{lab} cao nhất ngành năm {y}"]
                if col in MEANING:
                    out.append(f"{lab} là gì?")
            if it != "STRENGTHS":
                out.append(f"Điểm mạnh và điểm yếu của {c}")
            if it != "RECOMMEND":
                out.append(f"{c} nên làm gì để cải thiện?")
            if it != "WHATIF":
                out.append(f"Nếu {c} đưa DSO về trung vị ngành thì sao?")
            if best and it not in ("COMPARE_OVERVIEW",):
                out.append(f"So sánh {c} với {best}")
            if it != "SIGNALS":
                out.append(f"Engine bật những tín hiệu nào cho {c}?")
        elif len(cids) >= 2:
            out += [f"{cids[0]} nên làm gì để cải thiện?", f"Điểm mạnh và điểm yếu của {cids[1]}",
                    f"So sánh DSO của {cids[0]} và {cids[1]} qua các năm"]
        elif col:
            lab = self.phrase.get(col, LABEL.get(col, col))
            out += [f"{lab} cao nhất năm {y}", f"{lab} của {o.company_id.iloc[0]} qua các năm", f"Ngưỡng cảnh báo {lab}"]
        else:
            top = o.company_id.iloc[0] if len(o) else "C001"
            out += [f"Doanh nghiệp nào rủi ro nhất năm {y}?", f"Tình hình tài chính {top}", "Doanh nghiệp nào lỗ năm " + str(y),
                    "DSO là gì?", "Có bao nhiêu doanh nghiệp ở mức CRITICAL?"]
        seen, res = set(), []
        for s in out:
            if s not in seen and norm(s) != norm(a.get("title", "")):
                seen.add(s); res.append(s)
        return res[:4]

    # ---------------- method FAQ ----------------
    def extra(self, raw, t, cids, col, yrs, ctx):
        """Return (answer, ctx) for the newer question groups, or None to continue with the original flow."""
        y = yrs[-1] if yrs and yrs[-1] in self.years else self.years[-1]
        keep = ctx.get("cids", [])
        if not cids:   # app user guide (changing a threshold may name a metric: «đổi ngưỡng ICR thế nào»)
            for key, pat, title, steps in G.TOPICS:
                if (col is None or key == "threshold") and re.search(pat, t):
                    r = self.pack("GUIDE", title, [f"{i}. {s}" for i, s in enumerate(steps, 1)], sources="finreport/app_guide.py",
                                  conf=1.0)
                    return self.finish(r, ctx, keep, col, [])
        if not cids and col is None and re.search(W_OFFTOPIC, t):
            r = self.pack("OUT_OF_SCOPE", "Câu hỏi nằm ngoài phạm vi của trợ lý",
                          [f"Trợ lý chỉ trả lời về số liệu tài chính của {len(self.a.ids)} doanh nghiệp trong bộ dữ liệu "
                           f"({self.years[0]}–{self.years[-1]}) và cách hệ thống cảnh báo."], conf=1.0)
            return self.finish(r, ctx, [], None, [])
        if not cids and re.search(W_TRUST, t):
            return self.finish(self.trust(), ctx, keep, None, [])
        if re.search(W_MEDIAN, t):
            return self.finish(self.why_median(), ctx, keep, None, [])
        if not cids and re.search(W_METHOD, t):
            return self.finish(self.method(), ctx, keep, None, [])
        # «engine bật những tín hiệu nào» after a question on one company: that company's signals, not the general list
        if not cids and re.search(W_SIGLIST, t) and not (keep and re.search(r"\bbat\b|\bcua\b|dang co|hien co|\bco tin hieu", t)):
            return self.finish(self.signal_list(), ctx, keep, None, [])
        if not cids and col is None and re.search(W_METLIST, t):
            return self.finish(self.metric_list(), ctx, keep, None, [])
        if not cids and re.search(W_SEVCOUNT, t) and not re.search(W_LEVEL, t):
            return self.finish(self.severity_count(y), ctx, [], None, [y])
        if re.search(W_CCC, t):
            c = cids[0] if cids else (keep[0] if keep and re.search(W_FOLLOW, t) else None)
            return self.finish(self.ccc(c, y), ctx, [c] if c else keep, "dso_days", [y])
        m = re.search(W_TURN, t)
        if m:
            c = cids[0] if cids else None
            return self.finish(self.turnover("inventory_days" if "ton kho" in m.group(0) else "dso_days", c, y), ctx,
                               [c] if c else keep, None, [y])
        if re.search(W_DPO, t):
            if not cids:
                return self._respond("DPO là gì", ctx)
            ys = f" năm {yrs[-1]}" if yrs else (" qua các năm" if re.search(W_YEARS, t) else "")
            return self._respond(f"DPO của {' và '.join(cids[:2]) if len(cids) > 1 else cids[0]}{ys}", ctx)
        if len(cids) == 1 and re.search(r"\b(lo|lai) (bao nhieu|may)|\b(lo|lai) (it|nhieu) khong", t):
            a = self.a.ask(f"Lợi nhuận sau thuế của {cids[0]} năm {y}")
            return self.finish(a, ctx, cids, "net_income_vnd_mn", [y])
        if len(cids) == 1 and re.search(W_SECTOR, t):
            return self.finish(self.a.ask(f"giới thiệu {cids[0]}"), ctx, cids, None, [])
        if not cids and re.search(W_RATE, t):
            a = self.a.ask(f"Doanh nghiệp nào có ICR thấp nhất năm {y}")
            a["lines"] = ["Hệ thống không dự báo lãi suất. Doanh nghiệp chịu tác động mạnh nhất khi lãi suất tăng là doanh nghiệp "
                          "có khả năng trả lãi (ICR) thấp nhất và nợ vay lớn, nên xếp theo ICR:"] + list(a.get("lines") or [])
            return self.finish(a, ctx, [], "interest_coverage_x", [y])
        if not cids and re.search(W_DEBTDEP, t):
            return self.finish(self.a.ask(f"Doanh nghiệp nào có nợ vay / tổng tài sản cao nhất năm {y}"), ctx, [],
                               "debt_to_assets_pct", [y])
        if len(cids) == 1 and col is None and re.search(W_YEARS, t):
            return self.finish(self.company_years(cids[0]), ctx, cids, None, [])
        return None

    def trust(self) -> dict:
        return self.pack("ABOUT", "Làm sao biết kết quả đúng?",
                         ["Có 3 lớp kiểm tra:",
                          "• Verify: 18 chỉ tiêu được tính lại độc lập lần hai từ CSV gốc và kiểm đẳng thức kế toán; dòng nào lệch "
                          "bị gắn cờ và hạ độ tin cậy.",
                          "• Number-guard: mọi con số trong câu nhận xét cảnh báo được đối chiếu lại với số đã tính; câu nào lệch bị thay bằng "
                          "ghi chú «cần người xem». Câu trả lời của trợ lý này lấy số trực tiếp từ bảng chỉ tiêu đã Verify.",
                          "• Đối chiếu với đáp án mẫu: chỉ tiêu mẫu, câu hỏi mẫu và nhãn cảnh báo mẫu; kết quả xem ở màn hình "
                          "«KPI & xuất file».",
                          "Mỗi câu trả lời ghi nguồn (tệp, trường, năm) để tự kiểm lại. Bật «Hiện chi tiết kỹ thuật» trong mục «Cài đặt» ở thanh bên để "
                          "xem bảng kiểm tra.",
                          "Giới hạn: nhãn cảnh báo mẫu chỉ có 18 dòng và ngưỡng được hiệu chỉnh trên chính bộ này; màn hình Kiểm chứng "
                          "cho đổi ngưỡng, sửa số liệu để thử độ vững."], conf=1.0)

    def why_median(self) -> dict:
        return self.pack("ABOUT", "Vì sao so với trung vị ngành mà không dùng trung bình?",
                         [f"Ngành chỉ có {len(self.a.ids)} doanh nghiệp, nên một doanh nghiệp bất thường (ví dụ đang lỗ nặng hay "
                          "nợ rất cao) có thể kéo trung bình lệch hẳn. Trung vị là giá trị ở giữa, không bị một vài số cực đoan kéo theo.",
                          "• Trung vị tính lại cho từng năm, nên so sánh luôn cùng điều kiện thị trường.",
                          "• Câu hỏi có chữ «trung bình» vẫn được trả lời bằng cả trung bình và trung vị.",
                          "Ví dụ: “ROA trung bình ngành năm 2025”."], conf=1.0)

    def method(self) -> dict:
        n_risk = sum(1 for v in S.SIGNAL_META.values() if v[0] == "risk")
        return self.pack("ABOUT", "Hệ thống cảnh báo dựa trên tiêu chí gì?",
                         [f"Mỗi doanh nghiệp, mỗi năm đi qua 4 bước, đều bằng luật công khai trong signals.py ({len(self.th)} ngưỡng):",
                          f"• Tín hiệu: {len(S.SIGNAL_META)} tín hiệu ({n_risk} rủi ro, {len(S.SIGNAL_META) - n_risk} tích cực) "
                          "về biên lợi nhuận, dòng tiền, phải thu, tồn kho, nợ vay, thanh khoản; nhiều tín hiệu so với trung vị ngành.",
                          "• Điểm rủi ro 0–1: 6 thành phần có trọng số, cộng thêm thành phần xấu nhất.",
                          "• Kịch bản chính: chọn theo thứ tự ưu tiên (rủi ro đa yếu tố → khó khăn tài chính → phục hồi tài chính → "
                          "căng thẳng thanh khoản → biên lợi nhuận suy giảm → …).",
                          "• Mức cảnh báo LOW → CRITICAL theo thang leo thang: lỗ ròng hoặc dòng tiền âm là CRITICAL; có tín hiệu rủi ro "
                          "kèm điểm rủi ro cao, dòng tiền yếu hay ICR thấp là HIGH; chỉ có tín hiệu sớm là MEDIUM.",
                          "Hỏi “Có những tín hiệu cảnh báo nào?”, “Điểm rủi ro được tính thế nào?” hoặc “Ngưỡng cảnh báo ICR” để xem chi tiết."],
                         sources="finreport/signals.py", conf=1.0)

    def signal_list(self) -> dict:
        tab = pd.DataFrame([{"Tín hiệu": k, "Loại": "Rủi ro" if v[0] == "risk" else "Tích cực", "Ý nghĩa": v[1]}
                            for k, v in S.SIGNAL_META.items()])
        n_risk = int((tab["Loại"] == "Rủi ro").sum())
        return self.pack("SIGNAL_LIST", f"Engine dùng {len(tab)} tín hiệu: {n_risk} rủi ro, {len(tab) - n_risk} tích cực",
                         ["Hỏi “Engine bật những tín hiệu nào cho C012?” để xem tín hiệu của một doanh nghiệp, hoặc “Ngưỡng cảnh báo DSO” "
                          "để xem điều kiện bật."], tab, sources="finreport/signals.py › SIGNAL_META", conf=1.0)

    def metric_list(self) -> dict:
        cols = [c for c in self.a.out.columns if c in M.FORMULAS]
        tab = pd.DataFrame([{"Chỉ tiêu": LABEL.get(c, c), "Công thức": M.FORMULAS[c][0]} for c in cols])
        return self.pack("METRIC_LIST", f"Hệ thống tính {len(tab)} chỉ tiêu theo template",
                         ["Mỗi chỉ tiêu được tính lại độc lập lần hai (Verify). Hỏi “DSO là gì?” để xem ý nghĩa và ngưỡng của một chỉ tiêu."],
                         tab, sources="finreport/metrics.py › FORMULAS", conf=1.0)

    def severity_count(self, y) -> dict:
        o = self.a.out[self.a.out.fiscal_year == y]
        rows, n_alert = [], 0
        for lv in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]:
            ids = sorted(o[o.predicted_severity == lv].company_id)
            rows.append({"Mức": lv, "Số doanh nghiệp": len(ids), "Doanh nghiệp": ", ".join(ids) or "—"})
            n_alert += len(ids) if lv != "LOW" else 0
        return self.pack("SEVERITY_COUNT", f"Năm {y}: {n_alert}/{len(o)} doanh nghiệp bị cảnh báo (từ MEDIUM trở lên)",
                         ["LOW nghĩa là không có tín hiệu rủi ro chính."], pd.DataFrame(rows),
                         sources="alerts_output: predicted_severity", conf=1.0)

    def _mrow(self, c, y):
        r = self.a.m[(self.a.m.company_id == c) & (self.a.m.fiscal_year == y)]
        return r.iloc[0] if len(r) else None

    def ccc(self, c, y) -> dict:
        lines = ["Chu kỳ chuyển đổi tiền = DSO + số ngày tồn kho − DPO: số ngày từ lúc trả tiền nhà cung cấp đến lúc thu được "
                 "tiền khách hàng. Càng ngắn, doanh nghiệp càng ít bị giam vốn."]
        sub = self.a.m[self.a.m.fiscal_year == y].dropna(subset=["dso_days", "inventory_days", "dpo_days"])
        cc = (sub.dso_days + sub.inventory_days - sub.dpo_days)
        med = float(cc.median()) if len(cc) else None
        if c is None:
            if med is not None:
                lo = sub.company_id.iloc[int(np.argmin(cc.values))]; hi = sub.company_id.iloc[int(np.argmax(cc.values))]
                lines.append(f"Năm {y}: trung vị ngành {vn(med, 1)} ngày; ngắn nhất {lo} ({vn(cc.min(), 1)}), dài nhất {hi} ({vn(cc.max(), 1)}).")
            return self.pack("DEFINITION", "Chu kỳ chuyển đổi tiền là gì?", lines, sources="dso_days, inventory_days, dpo_days", conf=1.0)
        r = self._mrow(c, y)
        if r is None or any(pd.isna(r[k]) for k in ("dso_days", "inventory_days", "dpo_days")):
            return self.pack("NOT_AVAILABLE", f"Chưa tính được chu kỳ chuyển đổi tiền của {c} năm {y}",
                             ["Cần DSO, số ngày tồn kho và DPO (cần số liệu năm trước, nên năm đầu để trống)."], conf=1.0)
        v = r.dso_days + r.inventory_days - r.dpo_days
        lines.append(f"{vn(r.dso_days, 1)} (DSO) + {vn(r.inventory_days, 1)} (tồn kho) − {vn(r.dpo_days, 1)} (DPO) = {vn(v, 1)} ngày.")
        if med is not None:
            lines.append(f"Trung vị ngành năm {y}: {vn(med, 1)} ngày → {c} {'dài hơn' if v > med else 'ngắn hơn'} "
                         f"{vn(abs(v - med), 1)} ngày.")
        return self.pack("RATIO_CALCULATION", f"Chu kỳ chuyển đổi tiền của {self.short(c)} năm {y}: {vn(v, 1)} ngày", lines,
                         sources=f"dso_days, inventory_days, dpo_days: {c} {y}", conf=0.95)

    def turnover(self, col, c, y) -> dict:
        name = "Vòng quay tồn kho" if col == "inventory_days" else "Vòng quay phải thu"
        days = "số ngày tồn kho" if col == "inventory_days" else "DSO"
        base = f"{name} = 365 ÷ {days}: số lần {'hàng tồn kho được bán hết' if col == 'inventory_days' else 'phải thu được thu hồi'} " \
               "trong năm; càng cao càng tốt."
        r = self._mrow(c, y) if c else None
        if r is None or pd.isna(r[col]) or not r[col]:
            return self.pack("DEFINITION", f"{name} là gì?", [base, f"Hỏi “{name.lower()} của C006” để xem số của một doanh nghiệp."],
                             conf=1.0)
        sub = self.a.m[self.a.m.fiscal_year == y][col].dropna()
        med = 365 / sub.median() if len(sub) and sub.median() else None
        lines = [base, f"365 ÷ {vn(r[col], 1)} ngày = {vn(365 / r[col], 2)} vòng."]
        if med:
            lines.append(f"Trung vị ngành năm {y}: {vn(med, 2)} vòng.")
        return self.pack("RATIO_CALCULATION", f"{name} của {self.short(c)} năm {y}: {vn(365 / r[col], 2)} vòng", lines,
                         sources=f"{col}: {c} {y}", conf=0.95)

    def company_years(self, c) -> dict:
        o = self.a.out[self.a.out.company_id == c].sort_values("fiscal_year")
        tab = pd.DataFrame({"Năm": o.fiscal_year.astype(str), "Mức cảnh báo": o.predicted_severity,
                            "Kịch bản": o.predicted_primary_scenario, "Sức khỏe": o.predicted_overall_health,
                            "Điểm rủi ro": o.risk_score.map(lambda v: vn(v, 2))})
        first, last = o.iloc[0], o.iloc[-1]
        trend = "giảm (tốt lên)" if last.risk_score < first.risk_score - 0.05 else \
            "tăng (xấu đi)" if last.risk_score > first.risk_score + 0.05 else "gần như không đổi"
        return self.pack("COMPANY_YEARS", f"{self.short(c)} qua các năm {int(first.fiscal_year)}–{int(last.fiscal_year)}",
                         [f"Điểm rủi ro {vn(first.risk_score, 2)} → {vn(last.risk_score, 2)}: {trend}.",
                          f"Hỏi “Tình hình tài chính {c} năm {int(last.fiscal_year)}” để xem lý do của một năm."], tab,
                         sources="alerts_output: risk_score, predicted_severity", conf=1.0)

    # ---------------- newer answer types ----------------
    def smalltalk(self, t: str):
        if re.search(r"\b(cam on|thanks|thank you|tks|cam ta)\b", t):
            return self.pack("SMALLTALK", "Rất vui được hỗ trợ!",
                             ["Bạn có thể hỏi tiếp về một doanh nghiệp, một chỉ tiêu hay toàn ngành; tôi nhớ ngữ cảnh câu trước."], conf=1.0)
        if re.search(W_ABOUT, t):
            return self.pack("ABOUT", "Mọi con số do engine luật tất định tính, không do AI đoán",
                             ["Engine chạy offline: cùng dữ liệu luôn cho cùng kết quả.",
                              "• Calculate: tính 18 chỉ tiêu theo đúng công thức trong từ điển dữ liệu, từ 4 báo cáo tài chính.",
                              "• Verify: tính lại độc lập lần hai và kiểm đẳng thức kế toán; dòng nào lệch bị gắn cờ.",
                              "• Explain: nhận xét sinh từ luật; mọi con số trong nhận xét được đối chiếu lại với số đã tính "
                              "(number-guard) trước khi hiển thị.",
                              "Trợ lý này mặc định hiểu câu hỏi bằng luật, offline. Khi bật «Trợ lý mở rộng» (cần Internet), mô hình "
                              "Gemini của Google giúp hiểu câu hỏi khó và diễn đạt câu trả lời; nó chỉ lấy số qua engine, và câu trả lời có số "
                              "không khớp engine sẽ bị chặn. Tắt công tắc hoặc mất mạng thì mọi chức năng vẫn chạy offline."], conf=1.0)
        if re.search(r"\b(tam biet|bye|hen gap lai)\b", t):
            return self.pack("SMALLTALK", "Hẹn gặp lại!", ["Lịch sử trò chuyện vẫn giữ trên màn hình cho đến khi bấm «Cuộc trò chuyện mới»."], conf=1.0)
        if re.search(r"ban la ai|ban lam duoc gi|ban co the lam gi|ban giup duoc gi|huong dan|tro giup|\bhelp\b|cach hoi|hoi duoc gi|"
                     r"hoi nhung gi|chuc nang", t) or re.fullmatch(r"(xin )?(chao|hello|hi|hey|alo)( ban| bot| em| anh| chi)?( a)?", t):
            n, y0, y1 = len(self.a.ids), self.years[0], self.years[-1]
            return self.pack("INTRO", "Xin chào! Tôi là trợ lý số liệu của FinReport Intelligence",
                             [f"Tôi trả lời từ bộ dữ liệu đang chọn ({n} doanh nghiệp, {y0}–{y1}), bằng số đã Verify, kèm công thức và "
                              "nguồn; không đoán số. Bạn có thể hỏi:",
                              "• Một chỉ tiêu: “DSO của C003 năm 2024”, “ROE Đại Thành qua các năm”",
                              "• Tổng quan và so sánh: “Tình hình tài chính C012”, “So sánh Tân Khải và Đại Thành”",
                              "• Toàn ngành: “Doanh nghiệp nào rủi ro nhất?”, “Công ty nào có ICR dưới 1?”",
                              "• Phân tích: “Điểm mạnh và điểm yếu của C006”, “C012 nên làm gì để cải thiện?”",
                              "• Mô phỏng: “Nếu C012 giảm DSO xuống 60 ngày thì FCF thế nào?”",
                              "• Kiến thức: “CFO/LNST là gì?”, “Ngưỡng cảnh báo ICR”",
                              "• Cách dùng app: “App có những màn hình nào?”, “Đổi ngưỡng cảnh báo thế nào?”, “Xuất file kết quả ở đâu?”",
                              "Câu sau có thể nối tiếp câu trước: “còn năm 2023?”, “so với C001?”, “vì sao?”."], conf=1.0)
        return None

    def change_value(self, c, col, y):
        """Change of a metric or raw field from year y-1 to year y (absolute and %), taken from the verified table."""
        a, b = self.frow(c, y - 1), self.frow(c, y)
        if a is None or b is None or col not in b.index or pd.isna(a[col]) or pd.isna(b[col]):
            return None
        v0, v1 = float(a[col]), float(b[col])
        lab = LABEL.get(col, next((label for _, f, _, label in RAW_FIELDS if f == col), col))
        pct = col.endswith("_pct")
        d = v1 - v0
        lines = [f"{y - 1}: {fmt(col, v0)} → {y}: {fmt(col, v1)}."]
        if pct:
            title = f"{lab} của {c} năm {y} so với {y - 1}: {vn(d, 2, plus=True)} điểm %"
        else:
            rel = d / abs(v0) * 100 if v0 else None
            title = f"{lab} của {c} năm {y} so với {y - 1}: {'tăng' if d >= 0 else 'giảm'} {fmt(col, abs(d))}" + \
                    (f" ({vn(rel, 1, plus=True)}%)" if rel is not None else "")
        return self.pack("CHANGE_CALCULATION", title, lines, sources=f"{col}: {c} {y - 1}, {y}", conf=0.95)

    def risk_score_def(self) -> dict:
        """Explain risk_score from the weights declared in signals.WEIGHTS."""
        lab = {"cash_quality": "Chất lượng dòng tiền", "profitability": "Sinh lời", "receivables": "Phải thu",
               "inventory": "Tồn kho", "leverage": "Đòn bẩy", "liquidity": "Thanh khoản"}
        w = getattr(S, "WEIGHTS", {})
        parts = "; ".join(f"{lab.get(k, k)} {vn(v * 100, 0)}%" for k, v in w.items())
        return self.pack("DEFINITION", "Điểm rủi ro được tính thế nào?",
                         ["Điểm rủi ro đi từ 0 (không có dấu hiệu) đến 1 (rủi ro cao nhất), tính lại cho từng doanh nghiệp, từng năm.",
                          "• Bước 1: chấm 6 thành phần, mỗi thành phần từ 0 đến 1, dựa trên chỉ tiêu tài chính và so với trung vị ngành "
                          "cùng năm: " + (", ".join(lab.values()) if not w else ", ".join(lab.get(k, k) for k in w)) + ".",
                          "• Bước 2: điểm rủi ro = 50% trung bình có trọng số của 6 thành phần + 50% thành phần xấu nhất "
                          "(để một rủi ro đơn lẻ nghiêm trọng vẫn được ghi nhận)." + (f" Trọng số: {parts}." if parts else ""),
                          "• Mức cảnh báo (LOW → CRITICAL) xếp bằng luật riêng: kết hợp tín hiệu rủi ro, điểm rủi ro và các điều kiện "
                          "nghiêm trọng như lỗ ròng, dòng tiền âm, đòn bẩy cao kèm khả năng trả lãi thấp.",
                          "Xem điểm từng thành phần của một doanh nghiệp ở tab «Tín hiệu & điểm rủi ro» trong Hồ sơ doanh nghiệp."],
                         sources="signals.component_scores, signals.risk_score", conf=1.0)

    def define(self, col: str) -> dict:
        lab = LABEL.get(col, col)
        y = self.years[-1]
        lines = [MEANING.get(col, f"{lab} là trường số liệu gốc trong bộ dữ liệu.")]
        f = M.FORMULAS.get(col)
        if f:
            lines.append(f"Công thức: {f[0]}." + (" Cần số liệu năm trước (năm đầu để trống)." if f[2] else ""))
        if col in DIRECTION:
            lines.append(f"Đọc chỉ tiêu: {'cao hơn' if DIRECTION[col] > 0 else 'thấp hơn'} thường là tốt hơn.")
        if col in self.a.m.columns:
            sub = self.a.m[self.a.m.fiscal_year == y][["company_id", col, "net_income_vnd_mn"]].dropna(subset=[col])
            if col == "cfo_to_net_income_x":
                sub = sub[sub.net_income_vnd_mn > 0]
            if len(sub):
                hi, lo = sub.loc[sub[col].idxmax()], sub.loc[sub[col].idxmin()]
                lines.append(f"Năm {y}: trung vị ngành {fmt(col, sub[col].median())}; cao nhất {hi.company_id} ({fmt(col, hi[col])}), "
                             f"thấp nhất {lo.company_id} ({fmt(col, lo[col])}).")
        th = self.thresh_lines(col)
        if th:
            lines.append("Engine dùng ngưỡng: " + "; ".join(th) + ".")
        return self.pack("DEFINITION", f"{lab} là gì?", lines,
                         sources=("nguồn: " + ", ".join(f[1])) if f else "", conf=1.0)

    def thresh_lines(self, col) -> list[str]:
        return [d.format(v=_n(self.th[k], 2).rstrip("0").rstrip(",")) for k, d in THRESH.get(col, []) if k in self.th]

    def thresholds(self, col) -> dict:
        if col and THRESH.get(col):
            lines = self.thresh_lines(col)
            return self.pack("THRESHOLDS", f"Ngưỡng cảnh báo liên quan đến {LABEL.get(col, col)}", ["• " + x for x in lines] +
                             ["Có thể đổi các ngưỡng này ở màn hình Kiểm chứng rồi chạy lại engine."],
                             sources=f"finreport/signals.py › {self.th_name}", conf=1.0)
        rows = []
        for c, items in THRESH.items():
            for k, d in items:
                if k in self.th and not any(r["Khóa"] == k for r in rows):
                    rows.append({"Chỉ tiêu": LABEL.get(c, c), "Khóa": k, "Giá trị": vn(self.th[k], 2), "Ý nghĩa": d.format(v=_n(self.th[k], 2))})
        return self.pack("THRESHOLDS", f"Engine dùng {len(self.th)} ngưỡng, khai báo tập trung trong signals.{self.th_name}",
                         ["Bảng dưới là các ngưỡng gắn với từng chỉ tiêu. Hỏi “ngưỡng cảnh báo DSO” để xem riêng một chỉ tiêu; "
                          "màn hình Kiểm chứng cho đổi ngưỡng rồi chạy lại engine."], pd.DataFrame(rows),
                         sources=f"finreport/signals.py › {self.th_name}", conf=1.0)

    def company_list(self, y) -> dict:
        info = self.a.eng.raw["company"]
        o = self.a.out[self.a.out.fiscal_year == y].set_index("company_id")
        tab = pd.DataFrame({"Mã": info.company_id, "Mã CK": info.get("ticker_simulated", ""), "Tên doanh nghiệp": info.company_name,
                            f"Mức {y}": [o.predicted_severity.get(c, "") for c in info.company_id],
                            f"Sức khỏe {y}": [o.predicted_overall_health.get(c, "") for c in info.company_id]})
        return self.pack("COMPANY_LIST", f"Bộ dữ liệu có {len(info)} doanh nghiệp", [
            "Gọi doanh nghiệp bằng mã (C001), tên ngắn (Tân Khải) hoặc mã chứng khoán giả lập."], tab, sources="company_info.csv")

    def gaps(self, c, y):
        r = self.a.row(c, y)
        res = []
        for col, lab, d in KEY_METRICS:
            v, med = r[col], self.a.peer_med(col, y)
            if pd.isna(v) or pd.isna(med) or (col == "cfo_to_net_income_x" and r.net_income_vnd_mn <= 0):
                continue
            rel = (v - med) * d / max(abs(med), 1e-9)
            res.append((rel, col, lab, v, med))
        return r, res

    def signals_of(self, c, y):
        fr = self.frow(c, y)
        on = [s for s in str(fr.signals_on if fr is not None else "").split(";") if s in S.SIGNAL_META]
        return [s for s in on if S.SIGNAL_META[s][0] == "risk"], [s for s in on if S.SIGNAL_META[s][0] == "positive"]

    def strengths(self, c, y, t) -> dict:
        r, g = self.gaps(c, y)
        good = sorted([x for x in g if x[0] > 0], reverse=True)
        bad = sorted([x for x in g if x[0] < 0])
        risk, pos = self.signals_of(c, y)
        want_s = not re.search(r"diem yeu|nhuoc diem|han che|yeu kem|kem o dau|yeu o dau|can cai thien", t) or re.search(r"diem manh|uu diem", t)
        want_w = not re.search(r"diem manh|uu diem|the manh|lam tot|manh o dau", t) or re.search(r"diem yeu|nhuoc diem", t)
        lines = []
        if want_s:
            lines.append("**Điểm mạnh** (tốt hơn trung vị ngành): " + ("; ".join(
                f"{lab} {fmt(col, v)} (ngành {fmt(col, med)})" for _, col, lab, v, med in good[:4]) or "không có chỉ tiêu nào") + ".")
            if pos:
                lines.append("Tín hiệu tích cực engine ghi nhận: " + "; ".join(S.SIGNAL_META[s][1] for s in pos) + ".")
        if want_w:
            lines.append("**Điểm yếu** (kém hơn trung vị ngành): " + ("; ".join(
                f"{lab} {fmt(col, v)} (ngành {fmt(col, med)})" for _, col, lab, v, med in bad[:4]) or "không có chỉ tiêu nào") + ".")
            if risk:
                lines.append("Tín hiệu rủi ro engine bật: " + "; ".join(S.SIGNAL_META[s][1] for s in risk) + ".")
        tab = pd.DataFrame([{"Chỉ tiêu": lab, f"{c} {y}": fmt(col, v), f"Trung vị ngành {y}": fmt(col, med),
                             "Đánh giá": "Điểm mạnh" if rel > 0 else "Điểm yếu", "Lệch so với ngành": vn(rel * 100, 0, plus=True) + "%"}
                            for rel, col, lab, v, med in sorted(g, reverse=True)])
        title = ("Điểm mạnh và điểm yếu" if want_s and want_w else "Điểm mạnh" if want_s else "Điểm yếu") + f" của {self.short(c)} năm {y}"
        return self.pack("STRENGTHS", title, lines, tab,
                         ["Lệch so với ngành = (giá trị − trung vị) ÷ |trung vị|, đổi dấu với chỉ tiêu thấp hơn là tốt."],
                         "nguồn: bảng chỉ tiêu đã Verify; trung vị theo năm của toàn bộ doanh nghiệp trong bộ dữ liệu", 0.95)

    def signals(self, c, y) -> dict:
        risk, pos = self.signals_of(c, y)
        o = self.a.orow(c, y)
        rows = [{"Tín hiệu": s, "Loại": "Rủi ro" if s in risk else "Tích cực", "Ý nghĩa": S.SIGNAL_META[s][1],
                 "Trường bằng chứng": S.SIGNAL_META[s][2]} for s in risk + pos]
        lines = [f"Mức cảnh báo {o.predicted_severity} ({SEV_VI[o.predicted_severity]}), kịch bản {o.predicted_primary_scenario}, "
                 f"risk_score {vn(o.risk_score, 2)}.",
                 f"Engine bật {len(risk)} tín hiệu rủi ro và {len(pos)} tín hiệu tích cực trong {len(S.SIGNAL_META)} tín hiệu."]
        if o.predicted_severity != "LOW":
            lines.append("Căn cứ: " + reason_text(o.alert_reason) + ".")
        return self.pack("SIGNALS", f"Tín hiệu của {self.short(c)} năm {y}", lines, pd.DataFrame(rows) if rows else None,
                         sources=f"evidence: {o.evidence_fields}", conf=float(o.confidence))

    def _wi(self, fr, dso_t, dio_t):
        """Same formula as app/core.whatif: move period-end DSO/DIO to the target, revenue and COGS unchanged."""
        rel_ar = fr.accounts_receivable_vnd_mn - dso_t * fr.revenue_vnd_mn / 365
        rel_inv = fr.inventory_vnd_mn - dio_t * fr.cost_of_goods_sold_vnd_mn / 365
        return rel_ar, rel_inv, fr.free_cash_flow_vnd_mn + rel_ar + rel_inv

    def recommend(self, c, y) -> dict:
        r, g = self.gaps(c, y)
        fr = self.frow(c, y)
        o = self.a.orow(c, y)
        weak = sorted([x for x in g if x[0] < 0])
        risk, _ = self.signals_of(c, y)
        lines = [f"{self.short(c)} năm {y}: mức {o.predicted_severity}, sức khỏe {o.predicted_overall_health} "
                 f"({HEALTH_VI.get(o.predicted_overall_health, '')}). Ưu tiên xử lý theo độ lệch so với ngành:"]
        done = set()
        for i, (_rel, col, lab, v, med) in enumerate(weak[:4], 1):
            act = ACTIONS.get(col)
            if act and act not in done:
                done.add(act)
                lines.append(f"{i}. {lab}: {fmt(col, v)} so với trung vị ngành {fmt(col, med)}. {act}")
        if not weak:
            lines.append("Không có chỉ tiêu chính nào kém hơn trung vị ngành; ưu tiên duy trì biên lợi nhuận và dòng tiền.")
        tab = None
        if fr is not None and fr.revenue_vnd_mn > 0 and fr.cost_of_goods_sold_vnd_mn > 0:
            md, mi = fr.dso_end_days_peer_med, fr.dio_end_days_peer_med
            dso_t, dio_t = min(fr.dso_end_days, md), min(fr.dio_end_days, mi)
            rel_ar, rel_inv, fcf1 = self._wi(fr, dso_t, dio_t)
            if rel_ar + rel_inv > 0.5:
                lines.append(f"Lượng hóa: nếu đưa DSO cuối kỳ ({vn(fr.dso_end_days, 1)} ngày) và số ngày tồn kho cuối kỳ "
                             f"({vn(fr.dio_end_days, 1)} ngày) về không cao hơn trung vị ngành ({vn(md, 1)} và {vn(mi, 1)} ngày), "
                             f"doanh nghiệp giải phóng khoảng {vn(rel_ar + rel_inv)} triệu VND; FCF năm {y} từ "
                             f"{vn(fr.free_cash_flow_vnd_mn)} thành {vn(fcf1)} triệu VND (tác động một lần).")
                tab = pd.DataFrame([
                    {"Hạng mục": "Phải thu", "Hiện tại (ngày)": vn(fr.dso_end_days, 1), "Mục tiêu (ngày)": vn(dso_t, 1),
                     "Tiền giải phóng (triệu VND)": vn(rel_ar, 0, plus=True)},
                    {"Hạng mục": "Tồn kho", "Hiện tại (ngày)": vn(fr.dio_end_days, 1), "Mục tiêu (ngày)": vn(dio_t, 1),
                     "Tiền giải phóng (triệu VND)": vn(rel_inv, 0, plus=True)}])
        if "INTEREST_BURDEN" in risk or "LIQUIDITY_PRESSURE" in risk:
            lines.append("Engine bật tín hiệu áp lực trả lãi/thanh khoản: nên ưu tiên dòng tiền trả nợ đáo hạn trước khi đầu tư mở rộng.")
        return self.pack("RECOMMEND", f"Gợi ý cải thiện cho {self.short(c)}", lines, tab,
                         ["Gợi ý quản trị tham khảo, sinh bằng luật từ các chỉ tiêu kém hơn ngành; không phải khuyến nghị đầu tư. "
                          "Thử mức mục tiêu khác ở màn hình What-if vốn lưu động."],
                         "nguồn: bảng chỉ tiêu đã Verify, signals_on của engine; công thức what-if như màn hình What-if", 0.9)

    def whatif(self, c, y, t) -> dict:
        fr = self.frow(c, y)
        if fr is None or not (fr.revenue_vnd_mn > 0 and fr.cost_of_goods_sold_vnd_mn > 0):
            return self.pack("WHATIF", f"Không mô phỏng được {c} năm {y}", ["Doanh thu hoặc giá vốn không dương."], conf=0.0)
        num = r"(-?\d+(?:[.,]\d+)?)(?!\d)"

        def target(pat, cur, med):
            seg = re.search(r"(.{0,25}?)(?:" + pat + r")(.{0,40})", t)
            if not seg:
                return None
            pre, s = seg.group(1), seg.group(2)
            if re.search(r"trung vi|binh quan nganh|muc nganh|bang nganh", s):
                return med
            m = re.search(r"(giam|tang|bot|them|rut ngan|keo dai)?\D{0,12}?" + num + r"\s*(ngay|%)?", s)
            if not m or re.fullmatch(r"20\d\d", m.group(2)):
                return None
            x = float(m.group(2).replace(",", "."))
            verb, unit = m.group(1) or "", m.group(3) or ""
            if not verb:   # verb before the metric: «giảm DSO 30 ngày», «giảm số ngày tồn kho 20 ngày» = reduce by, not a new level
                pv = re.search(r"(giam|tang|bot|them|rut ngan|keo dai)\s*$", pre)
                verb = pv.group(1) if pv else ""
            if unit == "%":
                return cur * (1 - x / 100) if verb in ("giam", "bot", "rut ngan") else cur * (1 + x / 100)
            if re.search(r"xuong|ve|con|thanh|bang|muc", s[:m.start(2)]) or not verb:
                return x
            return cur - x if verb in ("giam", "bot", "rut ngan") else cur + x

        dso_t = target(r"\bdso\b|phai thu", fr.dso_end_days, fr.dso_end_days_peer_med)
        dio_t = target(r"so ngay ton kho|ton kho", fr.dio_end_days, fr.dio_end_days_peer_med)
        if dso_t is None and dio_t is None:
            dso_t, dio_t = fr.dso_end_days_peer_med, fr.dio_end_days_peer_med
            hint = "Không đọc được mức mục tiêu nên dùng trung vị ngành cho cả DSO và số ngày tồn kho."
        else:
            hint = ""
        dso_t = max(0.0, fr.dso_end_days if dso_t is None else dso_t)
        dio_t = max(0.0, fr.dio_end_days if dio_t is None else dio_t)
        rel_ar, rel_inv, fcf1 = self._wi(fr, dso_t, dio_t)
        cfo0 = fr.net_cash_from_operating_activities_vnd_mn
        tab = pd.DataFrame([
            {"Hạng mục": "DSO cuối kỳ (ngày)", "Hiện tại": vn(fr.dso_end_days, 1), "Mô phỏng": vn(dso_t, 1), "Trung vị ngành": vn(fr.dso_end_days_peer_med, 1)},
            {"Hạng mục": "Số ngày tồn kho cuối kỳ", "Hiện tại": vn(fr.dio_end_days, 1), "Mô phỏng": vn(dio_t, 1), "Trung vị ngành": vn(fr.dio_end_days_peer_med, 1)},
            {"Hạng mục": "Tiền từ phải thu (triệu VND)", "Hiện tại": "", "Mô phỏng": vn(rel_ar, 0, plus=True), "Trung vị ngành": ""},
            {"Hạng mục": "Tiền từ tồn kho (triệu VND)", "Hiện tại": "", "Mô phỏng": vn(rel_inv, 0, plus=True), "Trung vị ngành": ""},
            {"Hạng mục": "CFO (triệu VND)", "Hiện tại": vn(cfo0), "Mô phỏng": vn(cfo0 + rel_ar + rel_inv), "Trung vị ngành": ""},
            {"Hạng mục": "FCF (triệu VND)", "Hiện tại": vn(fr.free_cash_flow_vnd_mn), "Mô phỏng": vn(fcf1), "Trung vị ngành": ""}])
        tot = rel_ar + rel_inv
        lines = [f"{'Giải phóng' if tot >= 0 else 'Giam thêm'} {vn(abs(tot))} triệu VND tiền vốn lưu động; FCF năm {y} "
                 f"{vn(fr.free_cash_flow_vnd_mn)} → {vn(fcf1)} triệu VND.",
                 "Cách tính: phải thu mục tiêu = DSO mục tiêu × doanh thu ÷ 365; tồn kho mục tiêu = số ngày tồn kho mục tiêu × giá vốn ÷ 365; "
                 "phần chênh với số dư thực tế cộng vào CFO và FCF (doanh thu, giá vốn giữ nguyên; tác động một lần)."]
        if hint:
            lines.insert(0, hint)
        return self.pack("WHATIF", f"Mô phỏng vốn lưu động {self.short(c)} năm {y}", lines, tab,
                         ["Kéo thanh trượt ở màn hình What-if vốn lưu động để thử nhiều mức và xem mặt cong FCF 3D."],
                         "nguồn: balance_sheet.csv (phải thu, tồn kho), income_statement.csv (doanh thu, giá vốn), cashflow.csv (CFO, CAPEX)", 0.95)
