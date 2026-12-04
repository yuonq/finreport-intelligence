"""Free-text Q&A box in the UI.

Any Vietnamese question is parsed by rules (company id/name/ticker, year, metric, intent keywords) and answered from the
verified metric table and the engine's alerts. No language model is used and no number is generated.
A question without a year uses the latest year and says so in the answer.
"""
from __future__ import annotations

import re
from types import SimpleNamespace

import numpy as np
import pandas as pd

from . import metrics as M
from .qa import METRIC_PATTERNS, QUANTITY_PATTERNS, QAEngine, detect_metric, detect_quantities, norm

# 11 of the template's 18 metrics, used for overviews and comparisons: (column, label, good direction: +1 higher is better, -1 lower is better)
KEY_METRICS = [
    ("revenue_growth_pct", "Tăng trưởng doanh thu", +1), ("gross_margin_pct", "Biên lợi nhuận gộp", +1),
    ("net_margin_pct", "Biên lợi nhuận ròng", +1), ("roe_pct", "ROE", +1),
    ("cfo_margin_pct", "CFO / Doanh thu", +1), ("cfo_to_net_income_x", "CFO / LNST", +1),
    ("dso_days", "DSO bình quân (ngày)", -1), ("inventory_days", "Số ngày tồn kho bình quân", -1),
    ("debt_to_assets_pct", "Nợ vay / Tổng tài sản", -1), ("current_ratio_x", "Current ratio", +1),
    ("interest_coverage_x", "Khả năng trả lãi (ICR)", +1),
]
LABEL = {
    "revenue_growth_pct": "Tăng trưởng doanh thu", "gross_margin_pct": "Biên lợi nhuận gộp",
    "operating_margin_pct": "Biên lợi nhuận hoạt động", "net_margin_pct": "Biên lợi nhuận ròng",
    "current_ratio_x": "Current ratio", "quick_ratio_x": "Quick ratio", "debt_to_assets_pct": "Nợ vay / Tổng tài sản",
    "debt_to_equity_x": "Nợ vay / Vốn chủ", "roa_pct": "ROA", "roe_pct": "ROE", "cfo_margin_pct": "CFO / Doanh thu",
    "cfo_to_net_income_x": "CFO / LNST", "free_cash_flow_vnd_mn": "Free cash flow", "dso_days": "DSO bình quân",
    "inventory_days": "Số ngày tồn kho bình quân", "dpo_days": "DPO bình quân", "interest_coverage_x": "Khả năng trả lãi (ICR)",
    "working_capital_vnd_mn": "Vốn lưu động", "total_debt_vnd_mn": "Tổng nợ vay", "revenue_vnd_mn": "Doanh thu",
    "net_income_vnd_mn": "Lợi nhuận sau thuế", "accounts_receivable_vnd_mn": "Phải thu khách hàng",
    "inventory_vnd_mn": "Hàng tồn kho", "cost_of_goods_sold_vnd_mn": "Giá vốn", "total_assets_vnd_mn": "Tổng tài sản",
    "net_cash_from_operating_activities_vnd_mn": "CFO",
}
DIRECTION = {k: d for k, _, d in KEY_METRICS}
DIRECTION.update({"operating_margin_pct": +1, "quick_ratio_x": +1, "debt_to_equity_x": -1, "roa_pct": +1,
                  "free_cash_flow_vnd_mn": +1, "revenue_vnd_mn": +1, "net_income_vnd_mn": +1})
SEV_VI = {"LOW": "thấp", "MEDIUM": "trung bình", "HIGH": "cao", "CRITICAL": "nghiêm trọng"}
HEALTH_VI = {"HEALTHY": "lành mạnh", "WATCH": "cần theo dõi", "RECOVERING": "đang phục hồi", "HIGH_RISK": "rủi ro cao"}
SEV_N = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
NAME_STOP = {"jsc", "building", "materials", "construction", "manufacturing", "ceramics", "tiles", "paints", "steel",
             "glass", "cement", "insulation", "bricks", "sanitaryware", "plaster"}

W_COMPARE = r"so sanh|\bso voi\b|\bvoi\b|\bva\b|\bvs\b|hon|khac nhau|chenh lech"
W_TREND = r"xu huong|giam manh|tang manh|giam dan|tang dan|di xuong|qua cac nam|qua tung nam|giai doan|dien bien|bien dong|\b5 nam\b|nhieu nam|cac nam"
W_RANK_HI = r"cao nhat|lon nhat|nhieu nhat|tot nhat|highest|largest"
W_RANK_LO = r"thap nhat|nho nhat|it nhat|kem nhat|lowest|smallest"
W_RISK = r"rui ro nhat|kho khan|risk score|risk_score|xep hang|muc canh bao|uu tien|rui ro cao|nguy co|dang lo|can chu y|can theo doi|canh bao|xau nhat|yeu nhat|nguy hiem|van de"
W_HEALTHY = r"lanh manh nhat|khoe nhat|tot nhat|on dinh nhat|manh nhat|an toan nhat"
W_CHANGE = r"thay doi|bao nhieu diem|tang hay giam|tang giam"
W_GROWTH = r"tang truong|growth|tang bao nhieu phan tram"

# Synonyms of a metric -> the wording the engine recognises (on accent-free text)
SYNONYMS = [
    (r"ky thu tien( binh quan)?|so ngay phai thu|thoi gian thu tien|vong thu tien", "dso"),
    (r"so ngay luu kho|ky luu kho|thoi gian ton kho|so ngay hang ton kho", "so ngay ton kho"),
    (r"ky tra tien|thoi gian tra tien|so ngay phai tra", "dpo"),
    (r"ty suat (loi nhuan|lai) gop|bien lai gop", "bien loi nhuan gop"),
    (r"ty suat (loi nhuan|lai) rong|bien lai rong|bien rong", "bien loi nhuan rong"),
    (r"loi nhuan tren von chu so huu|loi nhuan tren von chu|sinh loi tren von chu so huu", "roe"),
    (r"loi nhuan tren (tong )?tai san|sinh loi tren (tong )?tai san", "roa"),
    (r"(he so )?(kha nang )?thanh toan ngan han|he so thanh toan hien hanh", "thanh toan hien hanh"),
    (r"(ty le |he so )?no( vay)? tren (tong )?von chu( so huu)?|don bay tai chinh|\bd/e\b|\bde ratio\b", "no vay / von chu"),
    (r"(ty le |he so )?no( vay)? tren (tong )?tai san|ty le no vay|\bd/a\b", "no vay / tong tai san"),
    (r"he so no(?! tren| vay tren)", "no vay / tong tai san"),
    (r"thanh khoan|kha nang thanh toan(?! lai| nhanh)", "thanh toan hien hanh"),
    (r"\bicr\b|he so (kha nang )?tra lai|bao phu lai vay|kha nang chi tra lai", "kha nang tra lai"),
    (r"doanh so", "doanh thu"),
    (r"\bcty\b|\bct\b", "cong ty"), (r"\bdn\b|\bdns\b", "doanh nghiep"),
    (r"hieu qua su dung von|hieu qua von chu", "roe"),
    (r"lai rong|loi nhuan rong(?! bien)", "loi nhuan sau thue"),
    (r"loi nhuan(?! (gop|hoat dong|tu hoat dong|sau thue|truoc thue|tren|thuan|rong))", "loi nhuan sau thue"),
]
# A ratio condition split across the sentence ("nợ vay trên 40% tổng tài sản" = debt above 40 % of total assets) is
# rewritten as the ratio metric plus a condition; otherwise "nợ vay" reads as an amount and "40%" as VND 40 mn (11/11/2026)
_OP = r"(tren|duoi|vuot qua|vuot|lon hon|nho hon|cao hon|thap hon|it hon|nhieu hon)"
RATIO_REWRITE = [
    (r"\bno( vay)? " + _OP + r" (\d+(?:[.,]\d+)?) ?% (cua |so voi |tren )?(tong )?tai san\b", r"no vay / tong tai san \2 \3%"),
    (r"\bno( vay)? " + _OP + r" (\d+(?:[.,]\d+)?) ?% (cua |so voi |tren )?(tong )?von chu( so huu)?\b",
     lambda m: f"no vay / von chu {m.group(2)} {float(m.group(3).replace(',', '.')) / 100:g} lan"),
]
# Common phrases in questions, used as typo-correction targets (besides the phrases taken from the parsing rules)
EXTRA_PHRASES = ["tai chinh", "tinh hinh", "doanh nghiep", "cong ty", "so sanh", "rui ro", "doanh thu", "loi nhuan",
                 "qua cac nam", "toan nganh", "hang ton kho", "phai thu", "dong tien", "tang truong", "suc khoe", "ty suat"]
PREFIX_PHRASES = {"inventor"}
# Raw dataset fields people ask about directly (phrase, field, file, label); checked after the 18 metrics, before generic amounts
# brand names people use instead of the registered name (accent-free) -> ticker; used only when the ticker is in the data
BRANDS = {
    "vinamilk": "VNM", "the gioi di dong": "MWG", "tgdd": "MWG", "dien may xanh": "MWG", "bach hoa xanh": "MWG",
    "petrolimex": "PLX", "vietjet": "VJC", "vietjet air": "VJC", "vietnam airlines": "HVN", "masan": "MSN",
    "sabeco": "SAB", "habeco": "BHN", "viettel post": "VTP", "hoa phat": "HPG", "hoa sen": "HSG", "nam kim": "NKG",
    "dam phu my": "DPM", "dam ca mau": "DCM", "pv gas": "GAS", "petrovietnam gas": "GAS", "pv power": "POW",
    "loc dau binh son": "BSR", "binh son": "BSR", "cang hang khong": "ACV", "kido": "KDC", "vinh hoan": "VHC",
    "dabaco": "DBC", "co dien lanh": "REE", "duc giang": "DGC", "gelex": "GEX", "petrosetco": "PET",
    "gemadept": "GMD", "phu nhuan": "PNJ", "thanh thanh cong": "SBT", "pv drilling": "PVD", "pv trans": "PVT",
    "an phat": "AAA", "nhua binh minh": "BMP", "nhua tien phong": "NTP", "vinatex": "VGT", "dhg pharma": "DHG",
    "traphaco": "TRA", "imexpharm": "IMP", "coteccons": "CTD", "hoa binh": "HBC", "vincom retail": "VRE",
}

RAW_FIELDS = [
    (r"tien mat|tien va tuong duong tien|tien va cac khoan tuong duong", "cash_and_cash_equivalents_vnd_mn", "balance_sheet.csv", "Tiền và tương đương tiền"),
    (r"(no )?vay ngan han|no vay ngan han", "short_term_debt_vnd_mn", "balance_sheet.csv", "Vay ngắn hạn"),
    (r"(no )?vay dai han|no vay dai han", "long_term_debt_vnd_mn", "balance_sheet.csv", "Vay dài hạn"),
    (r"no ngan han|no phai tra ngan han", "total_current_liabilities_vnd_mn", "balance_sheet.csv", "Nợ ngắn hạn"),
    (r"tai san ngan han", "total_current_assets_vnd_mn", "balance_sheet.csv", "Tài sản ngắn hạn"),
    (r"tong no phai tra|no phai tra", "total_liabilities_vnd_mn", "balance_sheet.csv", "Tổng nợ phải trả"),
    (r"phai tra (nguoi ban|nha cung cap)|phai tra", "accounts_payable_vnd_mn", "balance_sheet.csv", "Phải trả người bán"),
    (r"von chu so huu|von chu|tong von chu", "total_equity_vnd_mn", "balance_sheet.csv", "Vốn chủ sở hữu"),
    (r"tai san co dinh", "property_plant_equipment_net_vnd_mn", "balance_sheet.csv", "Tài sản cố định (ròng)"),
    (r"loi nhuan gop", "gross_profit_vnd_mn", "income_statement.csv", "Lợi nhuận gộp"),
    (r"loi nhuan (tu )?hoat dong( kinh doanh)?|loi nhuan thuan", "operating_profit_vnd_mn", "income_statement.csv", "Lợi nhuận hoạt động"),
    (r"loi nhuan truoc thue", "profit_before_tax_vnd_mn", "income_statement.csv", "Lợi nhuận trước thuế"),
    (r"chi phi lai vay|lai vay", "interest_expense_vnd_mn", "income_statement.csv", "Chi phí lãi vay"),
    (r"chi phi ban hang", "selling_expense_vnd_mn", "income_statement.csv", "Chi phí bán hàng"),
    (r"chi phi quan ly", "administrative_expense_vnd_mn", "income_statement.csv", "Chi phí quản lý"),
    (r"thue thu nhap|chi phi thue", "income_tax_expense_vnd_mn", "income_statement.csv", "Chi phí thuế thu nhập"),
    (r"khau hao", "depreciation_amortization_vnd_mn", "income_statement.csv", "Khấu hao"),
    (r"co tuc", "dividends_paid_vnd_mn", "cashflow.csv", "Cổ tức đã trả"),
    (r"capex|chi dau tu tai san|chi mua sam tai san|dau tu tai san co dinh", "capital_expenditure_vnd_mn", "cashflow.csv", "Capex"),
    (r"dong tien (tu )?(hoat dong )?dau tu", "net_cash_from_investing_activities_vnd_mn", "cashflow.csv", "Dòng tiền đầu tư"),
    (r"dong tien (tu )?(hoat dong )?tai chinh", "net_cash_from_financing_activities_vnd_mn", "cashflow.csv", "Dòng tiền tài chính"),
    (r"dong tien (tu )?(hoat dong )?kinh doanh|dong tien hoat dong|dong tien", "net_cash_from_operating_activities_vnd_mn", "cashflow.csv", "CFO"),
    (r"lai suat vay|lai suat", "average_borrowing_rate_pct", "financial_notes.csv", "Lãi suất vay bình quân"),
    (r"xuat khau", "export_revenue_pct", "financial_notes.csv", "Tỷ trọng doanh thu xuất khẩu"),
    (r"khach hang lon|tap trung khach hang", "major_customer_concentration_pct", "financial_notes.csv", "Tỷ trọng khách hàng lớn"),
    (r"no den han|dao han", "debt_maturing_within_12m_pct", "financial_notes.csv", "Nợ vay đáo hạn trong 12 tháng"),
]
LABEL.update({f: lab for _, f, _, lab in RAW_FIELDS})
W_WHY = r"vi sao|tai sao|giai thich|ly do|co van de|van de gi|nguy co|bat thuong|co on|co tot|dang lo|phuc hoi|lam an|gian lan|the nao|ra sao|co sao"
W_IMPROVE = r"cai thien|tien bo|tot len|khoi sac"
W_WORSEN = r"xau di|di xuong|suy yeu|te di"
W_ADVICE = r"(nen|co nen) (dau tu|mua|ban|rot von|cho vay)|nen cho (\w+ ){1,3}vay|dau tu vao (cong ty|doanh nghiep) nao|de (dau tu|mua|cho vay|rot von)|khuyen nghi|mua co phieu"
W_NODATA = r"\bceo\b|giam doc|chu tich|lanh dao|nhan su|so nhan vien|gia co phieu|thi gia|von hoa|\bebitda\b|\beps\b|\bp/?e\b"   # the base rules match prefixes on purpose (inventory, inventories): not treated as typos


def _dist(a: str, b: str) -> int:
    """Damerau-Levenshtein distance (insert, delete, substitute, swap two adjacent characters)."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            c = a[i - 1] != b[j - 1]
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


_CONFUSE = [set("drgv"), set("sx"), set("ln"), set("ck"), set("ct")]


def _word_ok(u: str, v: str) -> bool:
    """Each word of the phrase: at most 1 character off and the first letter matches (or is a commonly confused pair: d/r/gi/v, s/x, l/n, c/k, c/t...)."""
    if u == v:
        return True
    if _dist(u, v) > 1:
        return False
    return u[0] == v[0] or any(u[0] in g and v[0] in g for g in _CONFUSE)


def _phrases_from(patterns) -> list[str]:
    out = []
    for p in patterns:
        if "(?" in p:
            continue
        for alt in (re.sub(r"\\b|\\s\*|\(|\)|\?", " ", p) + "|" + re.sub(r"\\b|\\s\*|\(|\)", " ", re.sub(r"\([^()]*\)\?", "", p))).split("|"):
            alt = re.sub(r"\s+", " ", alt).strip()
            if re.fullmatch(r"[a-z ]+", alt) and len(alt.replace(" ", "")) >= 5:
                out.append(alt)
    return out


def reason_parts(text: str) -> list[str]:
    """Engine alert_reason -> Vietnamese bullet points (same content, numbers rewritten in Vietnamese format)."""
    body = re.sub(r"^[A-Z_]+ \([A-Z]+\): ", "", str(text)).rstrip(".")
    parts, depth, cur = [], 0, ""
    for ch in body:
        depth += ch == "("
        depth -= ch == ")"
        if ch == ";" and depth == 0:
            parts.append(cur.strip()); cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur.strip())
    out = []
    for p in parts:
        p = re.sub(r"(\d),(\d{3})(?!\d)", r"\1§\2", p)
        p = re.sub(r"(\d)\.(\d)", r"\1,\2", p).replace("§", ".")
        p = re.sub(r"(\d)x\b", r"\1×", p).replace("tr.VND", "triệu VND").replace(" vs ", " so với ")
        p = re.sub(r"(?<![\w.])-(?=\d)", "−", p)
        out.append(p[:1].upper() + p[1:])
    return out


def reason_text(text: str) -> str:
    return "; ".join(reason_parts(text))


def vn(v, d=0, plus=False):
    if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
        return "N/A"
    s = f"{abs(float(v)):,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    neg = float(v) < 0 and s.strip("0,.") != ""
    return ("−" if neg else ("+" if plus and v > 0 else "")) + s


def fmt(col, v, ni=None):
    if col == "cfo_to_net_income_x" and ni is not None and ni <= 0:
        return "N/M"
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "N/A"
    if col.endswith("_pct"):
        return vn(v, 2) + "%"
    if col.endswith("_x"):
        return vn(v, 2) + "×"
    if col.endswith("_days"):
        return vn(v, 1) + " ngày"
    return vn(v, 0) + " triệu VND"


class Asker:
    def __init__(self, eng: QAEngine, out: pd.DataFrame):
        self.eng, self.out = eng, out
        num = [c for c in eng.base.columns if c not in M.KEY and c not in eng.m.columns and pd.api.types.is_numeric_dtype(eng.base[c])]
        self.m = eng.m.merge(eng.base[M.KEY + num], on=M.KEY, how="left")
        self.years = sorted(int(y) for y in self.m.fiscal_year.unique())
        info = eng.raw["company"]
        self.ids = list(info.company_id)
        self.ticker = {str(t).upper(): c for c, t in zip(info.company_id, info.get("ticker_simulated", pd.Series(dtype=str)))}
        self.alias = {}
        for c, name in zip(info.company_id, info.company_name):
            words = [w for w in norm(name).split() if w not in NAME_STOP]
            if words:
                self.alias[" ".join(words)] = c
        for brand, tk in BRANDS.items():
            if tk in set(info.company_id):
                self.alias.setdefault(brand, tk)
        pats = ([p for p, _ in METRIC_PATTERNS] + [p for p, _ in QUANTITY_PATTERNS] + [p for p, _ in SYNONYMS] + [p for p, *_ in RAW_FIELDS]
                + [W_COMPARE, W_TREND, W_RANK_HI, W_RANK_LO, W_RISK, W_HEALTHY, W_CHANGE, W_GROWTH])
        ph = list(self.alias) + EXTRA_PHRASES + _phrases_from(pats)
        self.phrases = sorted({p for p in ph if len(p.replace(" ", "")) >= 5}, key=lambda p: -len(p))

    # ---------------- parsing ----------------
    def fix_typos(self, t: str):
        """Fix typos on the accent-free question: a phrase is corrected only when it almost matches a known phrase
        (company name, metric name, keyword). Returns the corrected question and a list of (original, corrected)."""
        for pat, rep in RATIO_REWRITE:
            t = re.sub(pat, rep, t)
        for pat, rep in SYNONYMS:
            t = re.sub(r"\b(?:" + pat + r")\b", rep, t)
        words = t.split()
        known = set(self.phrases)
        fixed, i, out = [], 0, []
        maxn = max(p.count(" ") + 1 for p in self.phrases)
        while i < len(words):
            done = False
            exact = next((k for k in range(maxn, 0, -1) if " ".join(words[i:i + k]) in known and len(words[i:i + k]) == k), 0)
            if exact:   # correctly spelled phrase: keep it, so its tail is not 'corrected' by mistake
                out.extend(words[i:i + exact]); i += exact
                continue
            if not re.search(r"\d", words[i]):
                best = None
                for p in self.phrases:
                    n = p.count(" ") + 1
                    for k in {max(1, n - 1), n, n + 1}:
                        win = words[i:i + k]
                        if len(win) < k or any(re.search(r"\d", w) for w in win):
                            continue
                        s = " ".join(win)
                        if s in known:
                            continue
                        a, b = s.replace(" ", ""), p.replace(" ", "")
                        if abs(len(a) - len(b)) > 2 or a[0] != b[0] or (b in PREFIX_PHRASES and a.startswith(b)):
                            continue
                        dd = _dist(a, b)
                        lim = (1 if len(b) <= 10 else 2) if k == n else 0
                        if k == n and dd > 0 and not all(_word_ok(u, v) for u, v in zip(win, p.split())):
                            continue
                        if 0 < dd <= lim or (dd == 0 and s != p):
                            cand = (dd, -len(b), k, p, s)
                            if best is None or cand < best:
                                best = cand
                if best:
                    dd, _, k, p, s = best
                    out.append(p); fixed.append((s, p)); i += k; done = True
            if not done:
                out.append(words[i]); i += 1
        t2 = " ".join(out)
        for pat, rep in SYNONYMS:
            t2 = re.sub(r"\b(?:" + pat + r")\b", rep, t2)
        return t2, fixed

    def companies(self, text, t=None):
        t, hits = (t if t is not None else norm(text)), []
        for mt in re.finditer(r"\bc\s?0*(\d{1,3})\b", t):
            c = f"C{int(mt.group(1)):03d}"
            if c in self.ids:
                hits.append((mt.start(), c))
        for mt in re.finditer(r"\b[A-Za-z]{3}\b", str(text)):
            if mt.group(0).upper() in self.ticker:
                pos = t.find(mt.group(0).lower())
                hits.append((pos if pos >= 0 else mt.start(), self.ticker[mt.group(0).upper()]))
        for a, c in self.alias.items():
            for mt in re.finditer(r"\b" + re.escape(a) + r"\b", t):
                hits.append((mt.start(), c))
        out = []
        for _, c in sorted(hits):
            if c not in out:
                out.append(c)
        return out

    def row(self, cid, y):
        r = self.m[(self.m.company_id == cid) & (self.m.fiscal_year == y)]
        return r.iloc[0] if len(r) else None

    def orow(self, cid, y):
        r = self.out[(self.out.company_id == cid) & (self.out.fiscal_year == y)]
        return r.iloc[0] if len(r) else None

    def peer_med(self, col, y):
        s = self.m[self.m.fiscal_year == y]
        if col == "cfo_to_net_income_x":
            s = s[s.net_income_vnd_mn > 0]
        return s[col].median()

    def name(self, c):
        return f"{c} ({self.eng.names[c]})"

    # ---------------- answering ----------------
    def ask(self, text: str) -> dict:
        t0 = norm(text)
        if not t0.strip():
            return self.help("Chưa có câu hỏi.")
        t1 = re.sub(r"\s*/\s*", " / ", re.sub(r"[^\w/%.,\s]|(?<!\d)[.,]|[.,](?!\d)", " ", t0))
        t, fixed = self.fix_typos(re.sub(r"\s+", " ", t1).strip())
        res = self._ask(text, t)
        if fixed:
            shown = [f"“{a}” là {self.name(self.alias[b]).replace(' JSC', '')}" if b in self.alias else f"“{a}” là “{b}”" for a, b in fixed]
            res["notes"] = ["Đã hiểu " + "; ".join(shown) + " (tự sửa lỗi gõ)."] + list(res.get("notes", []))
        return res

    def _ask(self, original: str, t: str) -> dict:
        text = t
        yrs_all = [int(y) for y in re.findall(r"(?<![<>])\b(20\d\d)\b(?![.,]\d)(?!\s*(?:ty|trieu|ngay|%|lan|dong|vnd))", t)]
        unknown = [f"C{int(x):03d}" for x in re.findall(r"\bc\s?0*(\d{1,3})\b", t) if f"C{int(x):03d}" not in self.ids]
        if unknown:
            return self.out_of_scope(f"Bộ dữ liệu không có doanh nghiệp {', '.join(unknown)}",
                                     [f"Bộ dữ liệu có {len(self.ids)} doanh nghiệp, mã {self.ids[0]}–{self.ids[-1]}."], table=self.need_names([])["table"])
        bad = [y for y in yrs_all if y not in self.years]
        if bad:
            return self.out_of_scope(f"Bộ dữ liệu chỉ có các năm {self.years[0]}–{self.years[-1]}; không có năm {', '.join(map(str, sorted(set(bad))))}.",
                                     ["Hệ thống không dự báo và không tự sinh số; chỉ phân tích số liệu có trong bộ dữ liệu."])
        yrs = sorted(set(yrs_all))
        note = []
        y = yrs[-1] if yrs else self.years[-1]
        if not yrs:
            note.append(f"Câu hỏi không ghi năm nên dùng năm gần nhất có dữ liệu ({y}).")
        cids = self.companies(original, t)
        mtr = detect_metric(text)
        if mtr is None and re.search(r"tang truong doanh thu|toc do tang doanh thu", t):
            mtr = "revenue_growth_pct"
        qty = detect_quantities(text)
        if mtr is None:
            for pat, f, fl, _ in RAW_FIELDS:
                if re.search(r"\b(?:" + pat + r")\b", t):
                    qty = [(f, fl, f)] + [q for q in qty if q[0] != f]
                    break
        col = mtr or (qty[0][0] if qty else None)
        trend = bool(re.search(W_TREND, t)) or (len(yrs) >= 2 and not re.search(W_CHANGE, t) and len(cids) <= 1 and col is not None
                                                 and not re.search(W_GROWTH, t))

        # outside the dataset's scope
        if re.search(W_ADVICE, t):
            if len(cids) == 1:
                r = self.overview(cids[0], y, note)
                r["lines"].insert(0, "Hệ thống không đưa khuyến nghị đầu tư hay cho vay; dưới đây là đánh giá tài chính theo engine để tham khảo.")
                return r
            return self.advice(y, note)
        if re.search(W_NODATA, t):
            return self.nodata(t, cids, y, note)
        if re.search(r"du bao|tuong lai|nam sau|nam toi|sap toi", t):
            return self.out_of_scope("Hệ thống không dự báo",
                                     [f"Chỉ phân tích số liệu {self.years[0]}–{self.years[-1]} có trong bộ dữ liệu; không ngoại suy năm sau."])

        if len(cids) >= 2:
            if col:
                return self.compare_metric(cids, col, y, (yrs if len(yrs) >= 2 else self.years) if trend else None, note)
            return self.compare_overview(cids, y, note)
        if len(cids) == 1:
            cid = cids[0]
            if re.search(r"tru so|dia chi|thanh lap|quy mo|niem yet|nganh nghe|linh vuc|kiem toan|gioi thieu", t) and col is None:
                return self.profile(cid, y, note)
            if col is None and len(yrs) >= 2:
                return self.compare_years(cid, yrs, note)
            if col is None:
                return self.overview(cid, y, note, t=t)
            if re.search(r"vi sao|tai sao|giai thich|ly do|co van de|van de gi|nguy co|bat thuong|gian lan|co sao|dang lo|ket von|co dang|co bi|"
                         r"nhieu khong|cao khong|thap khong|co on|on khong", t) \
                    and not re.search(r"bao nhieu|tang hay giam|tang giam|so voi nam", t):
                return self.overview(cid, y, note, focus=col, t=t)
            if trend:
                return self.trend(cid, col, yrs, note)
            return self.single(cid, text, t, mtr, qty, yrs, y, note)
        # no company mentioned
        if re.search(r"so sanh|\bvs\b|\bso voi\b", t) and not col:
            return self.need_names(note)
        loss = bool(re.search(r"(?<!\w)lỗ(?!\w)", original.lower()) or re.search(r"\b(bi lo|thua lo|lam an lo|lo rong)\b", t))
        cm = re.search(r"(duoi|nho hon|thap hon|it hon|kem hon|<=?|tren|lon hon|cao hon|nhieu hon|vuot|>=?)\s*(-?\d+(?:[.,]\d+)?)\s*(ty|trieu|%|lan|ngay)?", t)
        if cm and re.fullmatch(r"20\d\d", cm.group(2)) and not cm.group(3):
            cm = None
        cfo_s = re.search(r"\b(cfo|dong tien)( \w+){0,3} (am|duong)\b", t)
        ni_s = "<" if loss else (">" if re.search(r"co lai|van lai|lai duong|loi nhuan sau thue duong|lnst duong|co loi nhuan", t) else None)
        if cfo_s and ni_s:
            return self.filter_two(y, "<" if cfo_s.group(3) == "am" else ">", ni_s, note)
        if col and re.search(r"tang manh|tang nhanh|tang nhieu|giam manh|giam nhanh|giam nhieu|bien dong manh", t):
            return self.growth_ranking(col, y, down=bool(re.search(r"giam", t)), note=note)
        if loss and (col is None or col == "net_income_vnd_mn"):
            return self.filter_list("net_income_vnd_mn", y, "<", 0.0, note)
        if ni_s == ">" and not cfo_s and (col is None or col == "net_income_vnd_mn"):   # "bao nhiêu doanh nghiệp có lãi" (how many companies are profitable)
            return self.filter_list("net_income_vnd_mn", y, ">", 0.0, note)
        if col and (cm or re.search(r"\bam\b|duoi 0", t)):
            if cm and cm.group(3) == "%" and col.endswith("_vnd_mn"):
                # condition in % but the metric is an amount: do not guess, ask back instead of filtering wrongly
                return self.help(f"Điều kiện tính theo % nhưng «{LABEL.get(col, col)}» là số tiền (triệu VND). Hãy hỏi theo "
                                 "tỷ lệ, ví dụ «doanh nghiệp nào có nợ vay / tổng tài sản trên 40%».")
            if cm:
                x = float(cm.group(2).replace(",", "."))
                x *= 1000 if cm.group(3) == "ty" and col.endswith("_vnd_mn") else 1
                op = "<" if cm.group(1).startswith(("duoi", "nho", "thap", "it", "kem", "<")) else ">"
            else:
                op, x = "<", 0.0
            return self.filter_list(col, y, op, x, note)
        sev = re.search(r"\b(critical|high|medium|low|high_risk|watch|recovering|healthy)\b|muc (nghiem trong|cao|trung binh|thap)", t)
        if sev and not col:
            return self.severity_list(sev, y, note)
        if not col and (re.search(W_IMPROVE, t) or re.search(W_WORSEN, t)):
            return self.change_ranking(yrs, y, worse=bool(re.search(W_WORSEN, t)), note=note)
        if col and (re.search(W_RANK_HI, t) or re.search(W_RANK_LO, t) or re.search(r"xep hang|sap xep|thu hang|bang xep", t)):
            return self.ranking(col, y, bool(re.search(W_RANK_LO, t)), t, note)
        if re.search(W_RISK, t) and not col:
            return self.risk_list(y, note, worst=True)
        if re.search(W_HEALTHY, t) and not col:
            return self.risk_list(y, note, worst=False)
        if col:
            return self.industry_metric(col, y, note, mean=bool(re.search(r"trung binh|binh quan nganh", t)))
        if re.search(r"tinh hinh|tong quan|nganh|suc khoe|toan bo|tat ca|doanh nghiep|cong ty|tai chinh|danh gia|the nao|ra sao|bao nhieu", t):
            return self.industry_overview(y, note)
        return self.help("Chưa nhận ra doanh nghiệp, chỉ tiêu hay nội dung cần hỏi.")

    # ----- out of scope -----
    def out_of_scope(self, title, lines, table=None, note=None):
        return {"intent": "OUT_OF_SCOPE", "title": title, "lines": lines, "table": table, "notes": note or [], "sources": "",
                "confidence": 0.0}

    def advice(self, y, note):
        r = self.risk_list(y, note, worst=False)
        r.update({"intent": "OUT_OF_SCOPE_ADVICE", "title": "Hệ thống không đưa khuyến nghị đầu tư",
                  "lines": [f"Dưới đây là xếp hạng sức khỏe tài chính năm {y} theo engine (lành mạnh trước) để tham khảo khi phân tích; "
                            "dữ liệu là giả lập, không phản ánh doanh nghiệp thật."], "confidence": 0.0})
        return r

    def nodata(self, t, cids, y, note):
        if re.search(r"ebitda", t):
            lines = ["EBITDA không thuộc 18 chỉ tiêu trong template nên hệ thống không tính."]
            for c in cids[:4]:
                r = self.row(c, y)
                lines.append(f"Số liệu gốc {c} năm {y}: lợi nhuận hoạt động {fmt('x_vnd_mn', r.operating_profit_vnd_mn)}; "
                             f"khấu hao {fmt('x_vnd_mn', r.depreciation_amortization_vnd_mn)} (income_statement.csv).")
            return self.out_of_scope("EBITDA: ngoài bộ chỉ tiêu của template", lines, note=note)
        return self.out_of_scope("Bộ dữ liệu không có thông tin này",
                                 ["Hệ thống chỉ trả lời từ 5 tệp dữ liệu của bộ dữ liệu (company_info, income_statement, balance_sheet, cashflow, "
                                  "financial_notes): không có lãnh đạo, nhân sự, giá hay vốn hóa cổ phiếu, EPS, P/E.",
                                  "Có thể hỏi về doanh thu, lợi nhuận, dòng tiền, phải thu, tồn kho, nợ vay, 18 chỉ tiêu và mức cảnh báo."])

    def profile(self, cid, y, note):
        info = self.eng.raw["company"].set_index("company_id").loc[cid]
        fields = [("Tên", "company_name"), ("Mã chứng khoán (giả lập)", "ticker_simulated"), ("Ngành", "industry"),
                  ("Phân ngành", "subindustry"), ("Trụ sở", "headquarters"), ("Năm thành lập", "founded_year"),
                  ("Quy mô", "company_size_band"), ("Niêm yết (giả lập)", "listing_status_simulated")]
        rows = [{"Thông tin": a, "Giá trị": str(info[b])} for a, b in fields if b in info.index]
        notes_ = self.eng.raw["notes"]
        op = notes_[(notes_.company_id == cid) & (notes_.fiscal_year == y)]
        if len(op) and "auditor_opinion_simulated" in op.columns:
            rows.append({"Thông tin": f"Ý kiến kiểm toán {y} (giả lập)", "Giá trị": str(op.auditor_opinion_simulated.iloc[0])})
        return {"intent": "COMPANY_PROFILE", "title": f"Thông tin {self.name(cid)}", "lines": [], "table": pd.DataFrame(rows),
                "notes": note, "sources": "nguồn: company_info.csv, financial_notes.csv", "confidence": 0.98}

    # ----- filter, count, change -----
    def filter_list(self, col, y, op, x, note):
        sub = self.m[self.m.fiscal_year == y][list(dict.fromkeys(["company_id", col, "net_income_vnd_mn"]))].dropna(subset=[col])
        if col == "cfo_to_net_income_x":
            sub = sub[sub.net_income_vnd_mn > 0]
        hit = sub[sub[col] < x] if op == "<" else sub[sub[col] > x]
        hit = hit.sort_values(col, ascending=op == "<")
        lab = LABEL.get(col, col)
        cond = (("âm" if op == "<" else "dương") if x == 0 else f"{'dưới' if op == '<' else 'trên'} {fmt(col, x)}")
        tab = pd.DataFrame({"Doanh nghiệp": [self.name(c) for c in hit.company_id], f"{lab} {y}": [fmt(col, v) for v in hit[col]]})
        title = (f"{lab} {cond} năm {y}: " + (", ".join(hit.company_id) if len(hit) else "không có doanh nghiệp nào")
                 + f" ({len(hit)}/{len(sub)})")
        if col == "net_income_vnd_mn" and op == "<" and x == 0:
            title = f"Doanh nghiệp lỗ (LNST âm) năm {y}: " + (", ".join(hit.company_id) if len(hit) else "không có") + f" ({len(hit)}/{len(sub)})"
        f = M.FORMULAS.get(col)
        return {"intent": "FILTER", "title": title, "lines": [f"Công thức: {f[0]}."] if f else [], "table": tab if len(hit) else None,
                "notes": note, "sources": "nguồn: " + (", ".join(f[1]) if f else col), "confidence": 0.95}

    def filter_two(self, y, cfo_op, ni_op, note):
        sub = self.m[self.m.fiscal_year == y][["company_id", "net_cash_from_operating_activities_vnd_mn", "net_income_vnd_mn"]]
        c, n = sub.net_cash_from_operating_activities_vnd_mn, sub.net_income_vnd_mn
        hit = sub[((c < 0) if cfo_op == "<" else (c > 0)) & ((n < 0) if ni_op == "<" else (n > 0))]
        desc = f"CFO {'âm' if cfo_op == '<' else 'dương'} và LNST {'âm (lỗ)' if ni_op == '<' else 'dương (có lãi)'}"
        tab = pd.DataFrame({"Doanh nghiệp": [self.name(x) for x in hit.company_id],
                            f"CFO {y}": [fmt("x_vnd_mn", v) for v in hit.net_cash_from_operating_activities_vnd_mn],
                            f"LNST {y}": [fmt("x_vnd_mn", v) for v in hit.net_income_vnd_mn]})
        return {"intent": "FILTER", "title": f"{desc} năm {y}: " + (", ".join(hit.company_id) if len(hit) else "không có doanh nghiệp nào")
                + f" ({len(hit)}/{len(sub)})", "lines": [], "table": tab if len(hit) else None, "notes": note,
                "sources": "nguồn: cashflow.csv:net_cash_from_operating_activities_vnd_mn; income_statement.csv:net_income_vnd_mn", "confidence": 0.95}

    def growth_ranking(self, col, y, down, note):
        if y - 1 not in self.years:
            return self.out_of_scope(f"Không có năm {y - 1} để tính thay đổi", ["Chọn năm từ " + str(self.years[1]) + " trở đi."])
        a = self.m[self.m.fiscal_year == y - 1].set_index("company_id")[col]
        b = self.m[self.m.fiscal_year == y].set_index("company_id")[col]
        pts = not col.endswith("_vnd_mn")
        d = (b - a) if pts else (b - a) / a.abs() * 100
        d = d.dropna().sort_values(ascending=down)
        lab = LABEL.get(col, col)
        unit = (" điểm %" if col.endswith("_pct") else "") if pts else "%"
        tab = pd.DataFrame({"Doanh nghiệp": [self.name(c) for c in d.index], f"{lab} {y - 1}": [fmt(col, a[c]) for c in d.index],
                            f"{lab} {y}": [fmt(col, b[c]) for c in d.index], "Thay đổi": [vn(v, 2, plus=True) + unit for v in d]})
        top = d.index[0]
        return {"intent": "GROWTH_RANKING", "title": f"{lab} {'giảm' if down else 'tăng'} mạnh nhất năm {y}: {top} ({vn(d.iloc[0], 2, plus=True)}{unit})",
                "lines": [f"So {y} với {y - 1}; " + ("thay đổi theo điểm." if pts else "tăng trưởng = (năm nay − năm trước) / |năm trước|.")],
                "table": tab, "notes": note, "sources": "", "confidence": 0.95}

    def severity_list(self, mt, y, note):
        word = mt.group(1) or {"nghiem trong": "critical", "cao": "high", "trung binh": "medium", "thap": "low"}[mt.group(2)]
        key = word.upper()
        o = self.out[self.out.fiscal_year == y].sort_values("priority_rank")
        colname = "predicted_overall_health" if key in HEALTH_VI else "predicted_severity"
        hit = o[o[colname] == key]
        tab = pd.DataFrame({"Hạng ưu tiên": hit.priority_rank.astype(int), "Doanh nghiệp": [self.name(c) for c in hit.company_id],
                            "Mức": hit.predicted_severity, "Sức khỏe": hit.predicted_overall_health, "Kịch bản": hit.predicted_primary_scenario})
        vi = SEV_VI.get(key) or HEALTH_VI.get(key, "")
        return {"intent": "SEVERITY_COUNT", "title": f"Năm {y} có {len(hit)}/{len(o)} doanh nghiệp {key} ({vi})"
                + (": " + ", ".join(hit.company_id) if len(hit) else ""), "lines": [], "table": tab if len(hit) else None,
                "notes": note, "sources": "alerts_output.csv (kết quả engine)", "confidence": 0.9}

    def change_ranking(self, yrs, y, worse, note):
        y0 = yrs[0] if len(yrs) >= 2 else self.years[0]
        a = self.out[self.out.fiscal_year == y0].set_index("company_id")
        b = self.out[self.out.fiscal_year == y].set_index("company_id")
        d = (b.risk_score - a.risk_score).sort_values(ascending=not worse)
        tab = pd.DataFrame({"Doanh nghiệp": [self.name(c) for c in d.index],
                            f"Mức {y0}": [a.loc[c, "predicted_severity"] for c in d.index], f"Mức {y}": [b.loc[c, "predicted_severity"] for c in d.index],
                            f"risk_score {y0}": [vn(a.loc[c, "risk_score"], 2) for c in d.index],
                            f"risk_score {y}": [vn(b.loc[c, "risk_score"], 2) for c in d.index], "Thay đổi": [vn(v, 2, plus=True) for v in d]})
        top = d.index[0]
        return {"intent": "CHANGE_RANKING", "title": f"{'Xấu đi' if worse else 'Cải thiện'} nhiều nhất {y0}–{y}: {top} "
                f"(risk_score {vn(a.loc[top, 'risk_score'], 2)} → {vn(b.loc[top, 'risk_score'], 2)})",
                "lines": [f"Đo bằng thay đổi risk_score của engine giữa {y0} và {y} (risk_score giảm là cải thiện)."],
                "table": tab, "notes": [n for n in note if "không ghi năm" not in n], "sources": "alerts_output.csv", "confidence": 0.9}

    def compare_years(self, cid, yrs, note):
        ya, yb = yrs[0], yrs[-1]
        ra, rb, oa, ob = self.row(cid, ya), self.row(cid, yb), self.orow(cid, ya), self.orow(cid, yb)
        rows = [{"Chỉ tiêu": "Mức cảnh báo", str(ya): oa.predicted_severity, str(yb): ob.predicted_severity, "Tốt hơn": ""},
                {"Chỉ tiêu": "Sức khỏe", str(ya): oa.predicted_overall_health, str(yb): ob.predicted_overall_health, "Tốt hơn": ""},
                {"Chỉ tiêu": "risk_score", str(ya): vn(oa.risk_score, 2), str(yb): vn(ob.risk_score, 2), "Tốt hơn": ""}]
        better = {ya: 0, yb: 0}
        for col, lab, _d in KEY_METRICS:
            w = self.better(col, ra[col], rb[col], ra, rb)
            if w:
                better[ya if w == "a" else yb] += 1
            rows.append({"Chỉ tiêu": lab, str(ya): fmt(col, ra[col], ra.net_income_vnd_mn), str(yb): fmt(col, rb[col], rb.net_income_vnd_mn),
                         "Tốt hơn": (str(ya) if w == "a" else str(yb)) if w else "—"})
        lines = [f"{cid}: mức cảnh báo {oa.predicted_severity} ({ya}) → {ob.predicted_severity} ({yb}); risk_score "
                 f"{vn(oa.risk_score, 2)} → {vn(ob.risk_score, 2)}.",
                 f"Trên {len(KEY_METRICS)} chỉ tiêu: năm {yb} tốt hơn ở {better[yb]}, năm {ya} tốt hơn ở {better[ya]}."]
        if ob.predicted_severity != "LOW":
            lines.append(f"Căn cứ cảnh báo {yb}: " + reason_text(ob.alert_reason) + ".")
        return {"intent": "COMPANY_YEARS", "title": f"So sánh {self.name(cid)} năm {ya} và {yb}", "lines": lines,
                "table": pd.DataFrame(rows), "notes": note, "sources": "nguồn: income_statement.csv, balance_sheet.csv, cashflow.csv",
                "confidence": float(min(oa.confidence, ob.confidence))}

    def need_names(self, note):
        info = self.eng.raw["company"]
        tab = pd.DataFrame({"Mã": info.company_id, "Mã chứng khoán": info.get("ticker_simulated", ""),
                            "Tên doanh nghiệp": info.company_name})
        return {"intent": "COMPARE_NEED_NAMES", "title": "Câu so sánh cần ghi ít nhất hai doanh nghiệp",
                "lines": ["Ghi mã, tên hoặc mã chứng khoán của các doanh nghiệp cần so sánh, ví dụ “so sánh tình hình tài chính "
                          "C001 và C012” hoặc “so sánh Tân Khải với Đại Thành năm 2024”. Danh sách doanh nghiệp trong bộ dữ liệu:"],
                "table": tab, "notes": [], "sources": "company_info.csv", "confidence": 0.0}

    def help(self, why):
        return {"intent": "HELP", "title": why,
                "lines": ["Ghi mã (C001–C012), tên (ví dụ Tân Khải, Đại Thành) hoặc mã chứng khoán (TKB, DTM) và chỉ tiêu cần hỏi. Ví dụ:",
                          "• So sánh tình hình tài chính C001 và C012 năm 2025",
                          "• Tình hình tài chính của Đại Thành",
                          "• DSO của C003 năm 2024 · Biên gộp C006 qua các năm",
                          "• Doanh nghiệp nào rủi ro nhất năm 2025 · ROE cao nhất năm 2024"],
                "table": None, "notes": [], "sources": "", "confidence": 0.0}

    # ----- one company -----
    def overview(self, cid, y, note, focus=None, t=""):
        r, o = self.row(cid, y), self.orow(cid, y)
        rows = []
        for col, lab, d in KEY_METRICS:
            v, med = r[col], self.peer_med(col, y)
            if col == "cfo_to_net_income_x" and r.net_income_vnd_mn <= 0:
                cmp_ = "không so (LNST ≤ 0)"
            elif pd.isna(v) or pd.isna(med):
                cmp_ = "—"
            else:
                cmp_ = "tốt hơn trung vị" if (v - med) * d > 0 else ("kém hơn trung vị" if (v - med) * d < 0 else "bằng trung vị")
            rows.append({"Chỉ tiêu": lab, f"{cid} {y}": fmt(col, v, r.net_income_vnd_mn), f"Trung vị ngành {y}": fmt(col, med),
                         "Đánh giá": cmp_})
        tab = pd.DataFrame(rows)
        good = int((tab["Đánh giá"] == "tốt hơn trung vị").sum())
        bad = int((tab["Đánh giá"] == "kém hơn trung vị").sum())
        reason = reason_text(o.alert_reason)
        lines = [f"Năm {y}, {self.name(cid)} ở mức cảnh báo {o.predicted_severity} ({SEV_VI[o.predicted_severity]}), "
                 f"kịch bản {o.predicted_primary_scenario}, sức khỏe {o.predicted_overall_health} "
                 f"({HEALTH_VI.get(o.predicted_overall_health, '')}), risk_score {vn(o.risk_score, 2)}, "
                 f"hạng ưu tiên {int(o.priority_rank)}/{len(self.ids)}.",
                 f"So với trung vị ngành: tốt hơn ở {good}/{len(tab)} chỉ tiêu, kém hơn ở {bad}/{len(tab)}.",
                 f"Căn cứ của engine: {reason}."]
        if focus:
            med = self.peer_med(focus, y)
            lines.insert(0, f"Riêng {LABEL.get(focus, focus)} năm {y}: {fmt(focus, r[focus], r.net_income_vnd_mn)}"
                         + (f" (trung vị ngành {fmt(focus, med)})." if pd.notna(med) and focus in M.FORMULAS else "."))
        if re.search(r"gian lan|lam gia|thao tung", t):
            lines.append("Hệ thống chỉ phát hiện tín hiệu bất thường trên số liệu; không kết luận gian lận. Kết luận cần kiểm toán và thông tin ngoài bộ dữ liệu.")
        return {"intent": "COMPANY_OVERVIEW", "title": f"Tình hình tài chính {cid} năm {y}: {o.predicted_severity} · "
                f"{o.predicted_overall_health}", "lines": lines, "table": tab,
                "notes": note + ["Đánh giá dựa trên dữ liệu giả lập; đây là tín hiệu hỗ trợ phân tích, không phải kết luận kiểm toán hay khuyến nghị đầu tư."],
                "sources": f"evidence: {o.evidence_fields}", "confidence": float(o.confidence)}

    def single(self, cid, text, t, mtr, qty, yrs, y, note):
        eng = self.eng

        def src(metric):
            fl = M.FORMULAS[metric][1]
            return ";".join(dict.fromkeys(x.split(":")[0] for x in fl)), ";".join(x.split(":")[1] for x in fl)

        def mk(qt, yv, files, fields):
            return SimpleNamespace(question_text_vi=text, question_type=qt, target_company_id=cid, target_fiscal_year=yv,
                                   source_files=files, source_fields=fields)
        yoy = bool(re.search(r"so voi nam (ngoai|truoc)|tang hay giam|tang giam|nam ngoai", t)) and len(yrs) <= 1 and y - 1 in self.years
        if yoy and mtr:
            yrs = [y - 1, y]
        growth_q = (bool(re.search(W_GROWTH, t)) or yoy) and bool(qty)
        if mtr and (re.search(W_CHANGE, t) or yoy) and len(yrs) >= 2:
            qt = "CHANGE_CALCULATION"; q = mk(qt, ";".join(map(str, yrs)), *src(mtr))
        elif growth_q and not mtr:
            if y - 1 not in self.years:
                return self.na(cid, y, "Tăng trưởng " + LABEL.get(qty[0][0], qty[0][0]).lower(), note, True)
            qt = "GROWTH_CALCULATION"; q = mk(qt, str(y), qty[0][1], qty[0][2])
        elif mtr:
            v = eng.val(eng.m, cid, y, mtr)
            if np.isnan(v):
                return self.na(cid, y, LABEL.get(mtr, mtr), note, M.FORMULAS[mtr][2])
            qt = "RATIO_CALCULATION"; q = mk(qt, str(y), *src(mtr))
        else:
            c0, files, fields = qty[0]
            qt = "RATIO_CALCULATION" if c0 == "total_debt_vnd_mn" else "DIRECT_VALUE"
            if c0 == "total_debt_vnd_mn":
                files, fields = src("total_debt_vnd_mn")
            q = mk(qt, str(y), files, fields)
        ans, files, fields, expl, conf = eng.answer(q)
        col = mtr or (qty[0][0] if qty else None)
        shown = ans
        if col == "cfo_to_net_income_x" and self.row(cid, y).net_income_vnd_mn <= 0:
            shown = f"N/M (LNST ≤ 0; giá trị tính thô {ans})"
        elif re.fullmatch(r"-?\d+(\.\d+)?", str(ans)):
            d = len(str(ans).split(".")[1]) if "." in str(ans) else 0
            if qt == "GROWTH_CALCULATION":
                unit = "%"
            elif qt == "CHANGE_CALCULATION":
                unit = " điểm %" if col.endswith("_pct") else ""
            elif col.endswith("_pct"):
                unit = "%"
            elif col.endswith("_x"):
                unit = "×"
            elif col.endswith("_days"):
                unit = " ngày"
            else:
                unit = " triệu VND"
            shown = vn(float(ans), d, plus=qt in ("GROWTH_CALCULATION", "CHANGE_CALCULATION")) + unit
        med = self.peer_med(col, y) if col in self.m.columns and qt in ("RATIO_CALCULATION", "DIRECT_VALUE") else np.nan
        lines = [f"Cách tính: {expl}"]
        if "cashflow.csv" in str(files) and qt == "DIRECT_VALUE" and re.match(r"-", str(ans)):
            lines.append("Số âm là dòng tiền chi ra, theo quy ước báo cáo lưu chuyển tiền tệ.")
        if not np.isnan(med) and qt == "RATIO_CALCULATION" and col != "total_debt_vnd_mn":
            lines.append(f"Trung vị ngành năm {y}: {fmt(col, med)}.")
        return {"intent": qt, "title": f"{LABEL.get(col, col)} của {cid} năm {y if qt != 'CHANGE_CALCULATION' else yrs[0]}"
                f"{'' if qt != 'CHANGE_CALCULATION' else '–' + str(yrs[-1])}: {shown}", "lines": lines, "table": None,
                "notes": note, "sources": f"nguồn: {files} › {fields}", "confidence": float(conf)}

    def na(self, cid, y, lab, note, need_prev):
        return {"intent": "NOT_AVAILABLE", "title": f"{lab} của {cid} năm {y}: N/A",
                "lines": ["Chỉ tiêu cần số liệu năm trước; bộ dữ liệu không có năm trước nên hệ thống để trống, không tự sinh số."
                          if need_prev else "Không đủ dữ liệu để tính."], "table": None, "notes": note, "sources": "", "confidence": 0.0}

    def trend(self, cid, col, yrs, note):
        ys = list(range(yrs[0], yrs[-1] + 1)) if len(yrs) >= 2 else self.years
        rows = []
        for yy in ys:
            r = self.row(cid, yy)
            rows.append({"Năm": str(yy), LABEL.get(col, col): fmt(col, r[col], r.net_income_vnd_mn),
                         "Trung vị ngành": fmt(col, self.peer_med(col, yy)) if col in M.FORMULAS else "—"})
        vals = [self.row(cid, yy)[col] for yy in ys]
        valid = [(yy, v) for yy, v in zip(ys, vals) if pd.notna(v)]
        line = ""
        if len(valid) >= 2:
            (y0, v0), (y1, v1) = valid[0], valid[-1]
            line = f"Từ {y0} đến {y1}: {fmt(col, v0)} → {fmt(col, v1)}."
        return {"intent": "TREND", "title": f"{LABEL.get(col, col)} của {cid} qua các năm", "lines": [line] if line else [],
                "table": pd.DataFrame(rows), "notes": [n for n in note if "không ghi năm" not in n] +
                (["Năm đầu để trống (N/A) nếu chỉ tiêu cần số năm trước."] if col in M.FORMULAS and M.FORMULAS[col][2] else []),
                "sources": "nguồn: " + ", ".join(dict.fromkeys(x.split(":")[0] for x in M.FORMULAS[col][1])) if col in M.FORMULAS else "",
                "confidence": 0.95}

    # ----- several companies -----
    def better(self, col, a, b, ra, rb):
        if col == "cfo_to_net_income_x":
            na, nb = ra.net_income_vnd_mn <= 0, rb.net_income_vnd_mn <= 0
            if na and nb:
                return None
            if na != nb:
                return "b" if na else "a"
        if pd.isna(a) or pd.isna(b) or a == b:
            return None
        return "a" if (a - b) * DIRECTION.get(col, 1) > 0 else "b"

    def compare_overview(self, cids, y, note):
        cids = cids[:4]
        rs = {c: self.row(c, y) for c in cids}
        os_ = {c: self.orow(c, y) for c in cids}
        rows = [{"Chỉ tiêu": "Mức cảnh báo", **{c: os_[c].predicted_severity for c in cids}},
                {"Chỉ tiêu": "Sức khỏe", **{c: os_[c].predicted_overall_health for c in cids}},
                {"Chỉ tiêu": "Kịch bản", **{c: os_[c].predicted_primary_scenario for c in cids}},
                {"Chỉ tiêu": "risk_score", **{c: vn(os_[c].risk_score, 2) for c in cids}}]
        wins = {c: [] for c in cids}
        for col, lab, d in KEY_METRICS:
            rows.append({"Chỉ tiêu": lab, **{c: fmt(col, rs[c][col], rs[c].net_income_vnd_mn) for c in cids}})
            if len(cids) == 2:
                w = self.better(col, rs[cids[0]][col], rs[cids[1]][col], rs[cids[0]], rs[cids[1]])
                rows[-1]["Tốt hơn"] = (cids[0] if w == "a" else cids[1]) if w else "—"
                if w:
                    wins[cids[0] if w == "a" else cids[1]].append(lab)
            else:
                vals = [(c, rs[c][col]) for c in cids if pd.notna(rs[c][col]) and not
                        (col == "cfo_to_net_income_x" and rs[c].net_income_vnd_mn <= 0)]
                if vals:
                    best = max(vals, key=lambda x: x[1] * d)[0]
                    wins[best].append(lab)
        tab = pd.DataFrame(rows).fillna("")
        tab.columns = [f"{c} ({self.eng.names[c].replace(' JSC', '')})" if c in cids else c for c in tab.columns]
        lines = []
        sev_sorted = sorted(cids, key=lambda c: (SEV_N[os_[c].predicted_severity], os_[c].risk_score))
        lines.append("Mức cảnh báo năm " + str(y) + ": " + "; ".join(
            f"{c} {os_[c].predicted_severity} ({SEV_VI[os_[c].predicted_severity]}), hạng ưu tiên {int(os_[c].priority_rank)}"
            for c in cids) + ".")
        if len(cids) == 2:
            a, b = cids
            lines.append(f"Trên {len(KEY_METRICS)} chỉ tiêu: {a} tốt hơn ở {len(wins[a])} ({', '.join(wins[a]) or 'không có'}); "
                         f"{b} tốt hơn ở {len(wins[b])} ({', '.join(wins[b]) or 'không có'}).")
        else:
            lines.append("Số chỉ tiêu dẫn đầu: " + "; ".join(f"{c}: {len(wins[c])}" for c in cids) + ".")
        first, last = sev_sorted[0], sev_sorted[-1]
        if os_[first].predicted_severity != os_[last].predicted_severity or abs(os_[first].risk_score - os_[last].risk_score) > 0.05:
            lines.append(f"Kết luận theo engine: {first} có tình hình tài chính tốt hơn (mức {os_[first].predicted_severity}, "
                         f"risk_score {vn(os_[first].risk_score, 2)}); {last} cần xem xét trước "
                         f"(mức {os_[last].predicted_severity}, risk_score {vn(os_[last].risk_score, 2)}).")
        else:
            lines.append("Kết luận theo engine: hai doanh nghiệp cùng mức cảnh báo và risk_score gần nhau; khác biệt nằm ở từng chỉ tiêu trong bảng.")
        for c in cids:
            if os_[c].predicted_severity != "LOW":
                lines.append(f"Căn cứ cảnh báo {c}: " + reason_text(os_[c].alert_reason) + ".")
        return {"intent": "COMPARE_OVERVIEW", "title": "So sánh tình hình tài chính " + " và ".join(cids) + f" năm {y}",
                "lines": lines, "table": tab,
                "notes": note + ["Chỉ tiêu và mức cảnh báo lấy từ engine đã Verify; dữ liệu giả lập; không phải khuyến nghị đầu tư."],
                "sources": "nguồn: income_statement.csv, balance_sheet.csv, cashflow.csv, financial_notes.csv của " + ", ".join(cids),
                "confidence": float(min(os_[c].confidence for c in cids))}

    def compare_metric(self, cids, col, y, yrs, note):
        cids = cids[:6]
        if yrs and len(yrs) >= 2:
            ys = list(range(yrs[0], yrs[-1] + 1))
            rows = [{"Năm": str(yy), **{c: fmt(col, self.row(c, yy)[col], self.row(c, yy).net_income_vnd_mn) for c in cids}} for yy in ys]
            return {"intent": "COMPARE_TREND", "title": f"{LABEL.get(col, col)}: " + " và ".join(cids) + f" giai đoạn {ys[0]}–{ys[-1]}",
                    "lines": [], "table": pd.DataFrame(rows), "notes": note, "sources": "", "confidence": 0.95}
        rows, vals = [], []
        for c in cids:
            r = self.row(c, y)
            rows.append({"Doanh nghiệp": self.name(c), f"{LABEL.get(col, col)} {y}": fmt(col, r[col], r.net_income_vnd_mn)})
            if pd.notna(r[col]) and not (col == "cfo_to_net_income_x" and r.net_income_vnd_mn <= 0):
                vals.append((c, r[col]))
        med = self.peer_med(col, y) if col in self.m.columns else np.nan
        lines = []
        if len(vals) >= 2:
            d = DIRECTION.get(col, 1)
            best = max(vals, key=lambda x: x[1] * d)
            hi = max(vals, key=lambda x: x[1])
            lines.append(f"{hi[0]} cao nhất ({fmt(col, hi[1])})."
                         + (f" Với chỉ tiêu này, {'cao hơn' if d > 0 else 'thấp hơn'} là tốt hơn nên {best[0]} tốt hơn." if col in DIRECTION else ""))
        if pd.notna(med):
            lines.append(f"Trung vị ngành năm {y}: {fmt(col, med)}.")
        f = M.FORMULAS.get(col)
        if f:
            lines.append(f"Công thức: {f[0]}.")
        return {"intent": "COMPARE_METRIC", "title": f"So sánh {LABEL.get(col, col)} " + " và ".join(cids) + f" năm {y}",
                "lines": lines, "table": pd.DataFrame(rows), "notes": note,
                "sources": "nguồn: " + (", ".join(x for x in f[1]) if f else col), "confidence": 0.95}

    # ----- whole industry -----
    def ranking(self, col, y, low, t, note):
        sub = self.m[self.m.fiscal_year == y][list(dict.fromkeys(["company_id", col, "net_income_vnd_mn"]))].copy()
        if col == "cfo_to_net_income_x":
            sub = sub[sub.net_income_vnd_mn > 0]
        sub = sub.dropna(subset=[col]).sort_values(col, ascending=low)
        mm = re.search(r"(\d+)\s*(doanh nghiep|cong ty)", t)
        n = int(mm.group(1)) if mm else 1
        top = sub.head(n)
        tab = pd.DataFrame({"Hạng": range(1, len(sub) + 1), "Doanh nghiệp": [self.name(c) for c in sub.company_id],
                            LABEL.get(col, col): [fmt(col, v) for v in sub[col]]})
        return {"intent": "RANKING", "title": f"{LABEL.get(col, col)} {'thấp' if low else 'cao'} nhất năm {y}: " +
                ", ".join(f"{c} ({fmt(col, v)})" for c, v in zip(top.company_id, top[col])),
                "lines": [f"Xếp {len(sub)} doanh nghiệp theo {LABEL.get(col, col)} năm {y}, {'tăng' if low else 'giảm'} dần."],
                "table": tab, "notes": note + (["CFO/LNST chỉ xếp các doanh nghiệp có LNST > 0."] if col == "cfo_to_net_income_x" else []),
                "sources": "", "confidence": 0.95}

    def risk_list(self, y, note, worst=True):
        o = self.out[self.out.fiscal_year == y].sort_values("priority_rank", ascending=worst)
        tab = pd.DataFrame({"Hạng ưu tiên": o.priority_rank.astype(int), "Doanh nghiệp": [self.name(c) for c in o.company_id],
                            "Mức": o.predicted_severity, "Sức khỏe": o.predicted_overall_health, "Kịch bản": o.predicted_primary_scenario,
                            "risk_score": [vn(v, 2) for v in o.risk_score]})
        top = o.iloc[0]
        title = (f"Rủi ro nhất năm {y}: {top.company_id} ({top.predicted_severity}, risk_score {vn(top.risk_score, 2)})" if worst else
                 f"Lành mạnh nhất năm {y}: {top.company_id} ({top.predicted_overall_health}, risk_score {vn(top.risk_score, 2)})")
        lines = [f"Xếp theo mức cảnh báo rồi risk_score của engine. Số doanh nghiệp ở mức HIGH trở lên: "
                 f"{int((o.predicted_severity.map(SEV_N) >= 2).sum())}/{len(o)}."]
        if worst:
            lines.append(f"Căn cứ của {top.company_id}: " + reason_text(top.alert_reason) + ".")
        return {"intent": "RISK_RANKING" if worst else "HEALTH_RANKING", "title": title, "lines": lines, "table": tab,
                "notes": note, "sources": "", "confidence": 0.9}

    def industry_metric(self, col, y, note, mean=False):
        sub = self.m[self.m.fiscal_year == y][list(dict.fromkeys(["company_id", col, "net_income_vnd_mn"]))].dropna(subset=[col])
        if col == "cfo_to_net_income_x":
            sub = sub[sub.net_income_vnd_mn > 0]
        sub = sub.sort_values(col, ascending=False)
        med = sub[col].median()
        tab = pd.DataFrame({"Doanh nghiệp": [self.name(c) for c in sub.company_id], LABEL.get(col, col): [fmt(col, v) for v in sub[col]]})
        head = f"{LABEL.get(col, col)} toàn ngành năm {y}: "
        if mean:
            head += f"trung bình {fmt(col, sub[col].mean())}; trung vị {fmt(col, med)}"
        elif col.endswith("_vnd_mn"):
            head += f"tổng {fmt(col, sub[col].sum())}; trung vị {fmt(col, med)}"
        elif mean:
            head += f"trung bình {fmt(col, sub[col].mean())}; trung vị {fmt(col, med)}"
        else:
            head += f"trung vị {fmt(col, med)}"
        return {"intent": "INDUSTRY_METRIC", "title": head,
                "lines": [f"Cao nhất {sub.company_id.iloc[0]} ({fmt(col, sub[col].iloc[0])}); thấp nhất {sub.company_id.iloc[-1]} "
                          f"({fmt(col, sub[col].iloc[-1])}). Ghi mã doanh nghiệp để xem riêng một doanh nghiệp."],
                "table": tab, "notes": note, "sources": "", "confidence": 0.95}

    def industry_overview(self, y, note):
        o = self.out[self.out.fiscal_year == y].sort_values("priority_rank")
        counts = o.predicted_overall_health.value_counts()
        sc = o.predicted_severity.value_counts()
        lines = [f"Năm {y}, {len(o)} doanh nghiệp. Theo mức cảnh báo: " + "; ".join(f"{k} {int(sc.get(k, 0))}" for k in
                                                                           ["CRITICAL", "HIGH", "MEDIUM", "LOW"]) + ".",
                 "Theo sức khỏe: " + "; ".join(f"{h} {int(counts.get(h, 0))}" for h in ["HIGH_RISK", "WATCH", "RECOVERING", "HEALTHY"]) + ".",
                 f"Cảnh báo từ mức MEDIUM trở lên: {int((o.predicted_severity.map(SEV_N) >= 1).sum())}/{len(o)}. Ba doanh nghiệp cần xem "
                 "trước: " + ", ".join(f"{r.company_id} ({r.predicted_severity})" for r in o.head(3).itertuples()) + ".",
                 "Muốn xem một doanh nghiệp, ghi mã hoặc tên, ví dụ “tình hình tài chính C012” hoặc “so sánh C001 và C012”."]
        tab = pd.DataFrame({"Hạng ưu tiên": o.priority_rank.astype(int), "Doanh nghiệp": [self.name(c) for c in o.company_id],
                            "Mức": o.predicted_severity, "Sức khỏe": o.predicted_overall_health, "Kịch bản": o.predicted_primary_scenario})
        return {"intent": "INDUSTRY_OVERVIEW", "title": f"Tình hình tài chính toàn ngành năm {y}", "lines": lines, "table": tab,
                "notes": note, "sources": "", "confidence": 0.9}
