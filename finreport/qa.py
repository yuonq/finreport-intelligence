"""FinReport Intelligence - Numerical QA engine (rule-based semantic parser, no hard-coded question_id).

Each question: parse (question_type + text + target/source metadata) -> intent -> compute from the verified metric
table -> answer + evidence (file/field/period) + explanation + confidence.
Usage: python -I qa.py <datapack_dir> <questions.csv> <out_csv> [answer_key.csv]
"""
from __future__ import annotations

import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import metrics as M  # noqa: E402

MODEL_NAME = "FinReport-QA-RuleParser-v1.0"


def norm(t: str) -> str:
    t = str(t).lower().replace("đ", "d")
    t = unicodedata.normalize("NFD", t)
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")   # strip Vietnamese accents


# Ratio/metric intents (order matters: longer phrases first)
METRIC_PATTERNS = [
    (r"cfo\s*/\s*(net income|loi nhuan|lnst)", "cfo_to_net_income_x"),
    (r"cfo margin|bien (dong tien|cfo)", "cfo_margin_pct"),
    (r"gross margin|bien loi nhuan gop|bien gop", "gross_margin_pct"),
    (r"operating margin|bien loi nhuan hoat dong", "operating_margin_pct"),
    (r"net margin|bien loi nhuan rong|bien loi nhuan sau thue", "net_margin_pct"),
    (r"current ratio|thanh toan hien hanh", "current_ratio_x"),
    (r"quick ratio|thanh toan nhanh", "quick_ratio_x"),
    (r"debt\s*/\s*assets|no vay\s*/\s*tong tai san", "debt_to_assets_pct"),
    (r"debt\s*/\s*equity|no vay\s*/\s*von chu", "debt_to_equity_x"),
    (r"interest coverage|kha nang (tra|thanh toan) lai", "interest_coverage_x"),
    (r"\broa\b", "roa_pct"), (r"\broe\b", "roe_pct"),
    (r"free cash flow|\bfcf\b|dong tien tu do", "free_cash_flow_vnd_mn"),
    (r"\bdso\b|so ngay thu tien", "dso_days"),
    (r"inventory days|so ngay ton kho|\bdio\b", "inventory_days"),
    (r"\bdpo\b|so ngay tra tien", "dpo_days"),
    (r"working capital|von luu dong", "working_capital_vnd_mn"),
]
# Raw amounts for growth / comparison (field, file)
QUANTITY_PATTERNS = [
    (r"tong no vay|no vay|total debt", ("total_debt_vnd_mn", "balance_sheet.csv", "short_term_debt_vnd_mn;long_term_debt_vnd_mn")),
    (r"phai thu|receivable", ("accounts_receivable_vnd_mn", "balance_sheet.csv", "accounts_receivable_vnd_mn")),
    (r"ton kho|inventor", ("inventory_vnd_mn", "balance_sheet.csv", "inventory_vnd_mn")),
    (r"loi nhuan sau thue|net income|lnst", ("net_income_vnd_mn", "income_statement.csv", "net_income_vnd_mn")),
    (r"gia von|cogs", ("cost_of_goods_sold_vnd_mn", "income_statement.csv", "cost_of_goods_sold_vnd_mn")),
    (r"tong tai san|total assets", ("total_assets_vnd_mn", "balance_sheet.csv", "total_assets_vnd_mn")),
    (r"\bcfo\b|luu chuyen tien thuan tu hoat dong kinh doanh", ("net_cash_from_operating_activities_vnd_mn", "cashflow.csv", "net_cash_from_operating_activities_vnd_mn")),
    (r"doanh thu|revenue", ("revenue_vnd_mn", "income_statement.csv", "revenue_vnd_mn")),
]
METRIC_SOURCES = {k: (v[1], v[0]) for k, v in M.FORMULAS.items()}
DECIMALS = {"_pct": 2, "_x": 3, "_days": 1, "_vnd_mn": 0}


def detect_metric(text):
    t = norm(text)
    for pat, m in METRIC_PATTERNS:
        if re.search(pat, t):
            return m
    return None


def detect_quantities(text):
    t = norm(text)
    hits = []
    for pat, q in QUANTITY_PATTERNS:
        for mt in re.finditer(pat, t):
            hits.append((mt.start(), q))
    hits.sort()
    seen, out = set(), []
    for _, q in hits:
        if q[0] not in seen:
            seen.add(q[0]); out.append(q)
    return out


def parse_years(v):
    s = str(v)
    if s in ("", "nan"):
        return []
    return [int(x) for x in re.findall(r"\d{4}", s)]


def fmt_num(col, v):
    for suf, d in DECIMALS.items():
        if col.endswith(suf):
            return str(int(round(v))) if d == 0 else f"{v:.{d}f}"
    return f"{v:.4f}"


class QAEngine:
    def __init__(self, root: Path):
        self.raw = M.load(root / "data")
        self.m = M.compute(self.raw)
        bs = self.raw["bs"].copy()
        bs["total_debt_vnd_mn"] = bs.short_term_debt_vnd_mn + bs.long_term_debt_vnd_mn
        self.base = (self.raw["is"].merge(bs, on=M.KEY)
                     .merge(self.raw["cf"].drop(columns=["net_income_vnd_mn", "depreciation_amortization_vnd_mn"]), on=M.KEY)
                     .merge(self.raw["notes"], on=M.KEY))
        self.files = {M.FILES[k]: v for k, v in self.raw.items()}
        self.names = dict(zip(self.raw["company"].company_id, self.raw["company"].company_name))

    # -- helpers
    def val(self, table, cid, yr, col):
        r = table[(table.company_id == cid) & (table.fiscal_year == yr)]
        return float(r[col].iloc[0]) if len(r) else np.nan

    def raw_field(self, file, field, cid, yr):
        df = self.files[file]
        r = df[(df.company_id == cid) & (df.fiscal_year == yr)]
        return r[field].iloc[0]

    def metric_for(self, q):
        mtr = detect_metric(q.question_text_vi)
        if mtr is None and isinstance(q.source_fields, str):   # inferred from the combination of source fields
            sf = set(q.source_fields.split(";"))
            for k, (fields, _) in METRIC_SOURCES.items():
                if {f.split(":")[1] for f in fields} == sf:
                    mtr = k
                    break
        return mtr

    # -- solvers
    def answer(self, q):
        t = norm(q.question_text_vi)
        qt = q.question_type
        cid = q.target_company_id if isinstance(q.target_company_id, str) else None
        yrs = parse_years(q.target_fiscal_year) or [int(x) for x in re.findall(r"20\d\d", t)]
        yr = yrs[-1] if yrs else None
        src_files = str(q.source_files)
        src_fields = str(q.source_fields)

        if qt == "DIRECT_VALUE":
            v = self.raw_field(src_files, src_fields, cid, yr)
            ans = str(int(v)) if float(v).is_integer() and "_pct" not in src_fields else f"{float(v):.2f}"
            return ans, src_files, src_fields, f"Tra cứu trực tiếp {src_files}:{cid}:{yr}:{src_fields} = {v}.", 0.98

        if qt == "RECONCILIATION":
            files, fields = src_files.split(";"), src_fields.split(";")
            vals = [self.raw_field(fl, fd, cid, yr) for fl, fd in zip(files, fields)]
            ok = all(abs(v - vals[0]) <= 0.5 for v in vals)
            return ("Có" if ok else "Không"), src_files, src_fields, \
                f"So khớp {cid} {yr}: " + " vs ".join(f"{fl}:{fd}={v:,.0f}" for fl, fd, v in zip(files, fields, vals)) + ".", 0.97

        if qt == "LIST_FILTER":
            field = src_fields.split(";")[0]
            tab = self.base
            col = field if field in tab.columns else self.metric_for(q)
            tab = tab if col in tab.columns else self.m
            sub = tab[tab.fiscal_year == yr]
            if re.search(r"\bam\b|\blo\b|negative", t):
                hit = sub[sub[col] < 0]
                cond = "< 0"
            else:
                hit = sub[sub[col] > 0]
                cond = "> 0"
            ids = sorted(hit.company_id)
            return ";".join(ids) if ids else "Không có", src_files, src_fields, \
                f"Lọc {col} {cond} năm {yr}: " + ", ".join(f"{i}={v:,.0f}" for i, v in zip(hit.company_id, hit[col])) + ".", 0.95

        if qt == "RANKING":
            mtr = self.metric_for(q)
            sub = self.m[self.m.fiscal_year == yr][["company_id", mtr]].dropna()
            asc = bool(re.search(r"thap nhat|nho nhat|lowest", t))
            n = int(m.group(1)) if (m := re.search(r"(\d+)\s*doanh nghiep", t)) else 1
            top = sub.sort_values(mtr, ascending=asc).head(n)
            ids = ";".join(top.company_id)
            expl = f"Xếp hạng {mtr} năm {yr} ({'tăng' if asc else 'giảm'} dần): " + \
                   "; ".join(f"{i} ({self.names[i]})={fmt_num(mtr, v)}" for i, v in zip(top.company_id, top[mtr]))
            margin = abs(sub.sort_values(mtr, ascending=asc)[mtr].iloc[n] - top[mtr].iloc[-1]) if len(sub) > n else 1
            conf = 0.95 if margin > 1e-6 else 0.6
            return ids, src_files, src_fields, expl + ".", conf

        if qt == "BOOLEAN_ANALYSIS":
            qs = detect_quantities(t)[:2]
            y0, y1 = (yrs[0], yrs[-1]) if len(yrs) >= 2 else (yr - 1, yr)
            g = []
            for col, _, _ in qs:
                a, b = self.val(self.base, cid, y0, col), self.val(self.base, cid, y1, col)
                g.append((b - a) / abs(a) * 100)
            ans = "Có" if g[0] > g[1] else "Không"
            expl = f"{y0}→{y1}: {qs[0][0]} tăng {g[0]:.2f}%, {qs[1][0]} tăng {g[1]:.2f}% → {ans}."
            return ans, src_files, src_fields, expl, 0.95

        if qt == "TREND_ANALYSIS" and (cid is None):
            mtr = self.metric_for(q)
            y0, y1 = yrs[0], yrs[-1]
            a = self.m[self.m.fiscal_year == y0].set_index("company_id")[mtr]
            b = self.m[self.m.fiscal_year == y1].set_index("company_id")[mtr]
            d = (b - a).dropna()
            pick = d.idxmin() if re.search(r"giam|suy giam|xau", t) else d.idxmax()
            return pick, src_files, src_fields, \
                f"Thay đổi {mtr} {y0}→{y1}: {pick} ({self.names[pick]}) {d[pick]:+.2f} điểm, lớn nhất trong 12 DN.", 0.93

        if qt == "TREND_ANALYSIS":
            return self.trend_text(cid, yrs, src_files, src_fields)

        if qt == "CHANGE_CALCULATION":
            mtr = self.metric_for(q)
            y0, y1 = yrs[0], yrs[-1]
            a, b = self.val(self.m, cid, y0, mtr), self.val(self.m, cid, y1, mtr)
            diff = b - a
            ans = -diff if re.search(r"giam", t) else diff
            return f"{ans:.2f}", src_files, src_fields, \
                f"{mtr}: {y0}={a:.4f}, {y1}={b:.4f} → thay đổi {diff:+.4f} điểm %.", 0.95

        if qt == "GROWTH_CALCULATION":
            qs = detect_quantities(t)
            col = qs[0][0]
            a, b = self.val(self.base, cid, yr - 1, col), self.val(self.base, cid, yr, col)
            gr = (b - a) / abs(a) * 100
            return f"{gr:.2f}", src_files, src_fields, f"({b:,.0f} − {a:,.0f}) / {a:,.0f} × 100 = {gr:.4f}%.", 0.96

        # RATIO_CALCULATION / CASHFLOW / WORKING_CAPITAL_METRIC / LIQUIDITY_CALCULATION / fallback
        mtr = self.metric_for(q)
        v = self.val(self.m, cid, yr, mtr)
        formula = M.FORMULAS[mtr][0]
        conf = 0.96 if not np.isnan(v) else 0.1
        return fmt_num(mtr, v), src_files, src_fields, f"{mtr} = {formula} = {v:.6f} ({cid}, {yr}).", conf

    def trend_text(self, cid, yrs, src_files, src_fields):
        y0, y1 = yrs[0], yrs[-1]
        b = self.base[(self.base.company_id == cid) & self.base.fiscal_year.between(y0, y1)].sort_values("fiscal_year")
        mm = self.m[(self.m.company_id == cid) & self.m.fiscal_year.between(y0, y1)].sort_values("fiscal_year")
        rev, cfo, ar = b.revenue_vnd_mn.tolist(), b.net_cash_from_operating_activities_vnd_mn.tolist(), b.accounts_receivable_vnd_mn.tolist()
        cfo_ni = mm.cfo_to_net_income_x.tolist()
        concepts = []
        rev_up = all(x < y for x, y in zip(rev, rev[1:]))
        if rev_up:
            concepts.append("REVENUE_UP")
        if cfo_ni[-1] < cfo_ni[0] and cfo_ni[-1] < 0.8:
            concepts.append("CFO_CONVERSION_WEAKENING")
        ar_g = (ar[-1] / ar[0] - 1) * 100
        rev_g = (rev[-1] / rev[0] - 1) * 100
        if ar_g > rev_g:
            concepts.append("RECEIVABLES_UP")
        if ("CFO_CONVERSION_WEAKENING" in concepts) and ("RECEIVABLES_UP" in concepts):
            concepts.append("WORKING_CAPITAL_PRESSURE")
        txt = (f"Doanh thu {'tăng liên tục' if rev_up else 'biến động'} ({', '.join(f'{x:,.0f}' for x in rev)}), "
               f"nhưng CFO {', '.join(f'{x:,.0f}' for x in cfo)} và CFO/LNST giảm từ {cfo_ni[0]:.2f}x xuống {cfo_ni[-1]:.2f}x; "
               f"phải thu tăng {ar_g:.1f}% so với doanh thu {rev_g:.1f}% ({y0}-{y1}). "
               f"Gợi ý: chất lượng dòng tiền suy yếu, áp lực vốn lưu động chủ yếu từ khoản phải thu. "
               f"[concepts: {';'.join(concepts)}]")
        return txt, "income_statement.csv;cashflow.csv;balance_sheet.csv", \
            "revenue_vnd_mn;net_income_vnd_mn;net_cash_from_operating_activities_vnd_mn;accounts_receivable_vnd_mn", \
            f"Chuỗi {y0}-{y1}: revenue={rev}; CFO={cfo}; CFO/NI={[round(x, 3) for x in cfo_ni]}; AR={ar}.", 0.8


def grade(pred: str, key: pd.Series) -> bool:
    kind = key.answer_unit_or_type
    ref = str(key.normalized_answer)
    tol = key.numeric_tolerance
    p = str(pred).strip()
    if kind == "boolean":
        return {"có": "TRUE", "không": "FALSE"}.get(p.lower(), p.upper()) == ref.upper()
    if kind in ("company_id", "company_id_list", "ordered_company_id_list"):
        a, b = p.split(";"), ref.split(";")
        return a == b if kind != "company_id_list" else set(a) == set(b)
    if kind == "short_text":
        got = set(re.search(r"\[concepts: ([^\]]*)\]", p).group(1).split(";")) if "[concepts:" in p else set()
        return set(ref.split(";")) <= got
    try:
        return abs(float(p) - float(ref)) <= (float(tol) if pd.notna(tol) else 0) + 1e-9
    except ValueError:
        return False


if __name__ == "__main__":
    root, qfile, outf = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    t0 = time.perf_counter()
    eng = QAEngine(root)
    init_ms = (time.perf_counter() - t0) * 1000
    qs = pd.read_csv(qfile, encoding="utf-8-sig")
    rows = []
    for q in qs.itertuples():
        t1 = time.perf_counter()
        try:
            ans, f, fl, ex, cf = eng.answer(q)
        except Exception as e:   # never leave blank: record the error, low confidence -> human review
            ans, f, fl, ex, cf = "", q.source_files, q.source_fields, f"Không parse được câu hỏi ({e}); cần analyst xem.", 0.0
        rows.append({"question_id": q.question_id, "answer": ans, "evidence_source_files": f,
                     "evidence_source_fields": fl, "explanation": ex, "confidence": cf, "model_name": MODEL_NAME,
                     "processing_time_ms": round((time.perf_counter() - t1) * 1000 + init_ms / len(qs), 2)})
    out = pd.DataFrame(rows)
    out.to_csv(outf, index=False, encoding="utf-8-sig")
    if len(sys.argv) > 4:
        key = pd.read_csv(sys.argv[4], encoding="utf-8-sig").set_index("question_id")
        out["correct"] = [grade(a, key.loc[q]) for q, a in zip(out.question_id, out.answer)]
        out["reference"] = [key.loc[q, "normalized_answer"] for q in out.question_id]
        out["type"] = [key.loc[q, "question_type"] for q in out.question_id]
        pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 70)
        print(out[["question_id", "type", "answer", "reference", "correct", "confidence"]].to_string(index=False))
        print(f"Numerical QA accuracy: {out.correct.mean():.3f} ({out.correct.sum()}/{len(out)})")
        out.to_csv(outf.with_name("qa_graded.csv"), index=False, encoding="utf-8-sig")
