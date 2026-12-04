"""Outcome labels for the pre-registered test on fiscal 2018-2021, from exchange notice titles.

Rules (frozen before any 2019-2022 notice was labelled; written and checked only on notices from 2023 onward against
the published labels of datapack_real/, see `validate`):

- A notice is *eligible* when its title says a stock is put on, kept on or moved into warning, control, restricted
  trading or suspension, or is delisted for cause, or is the company's own explanation / remediation letter about
  such a status (the published labels count those too).
- Not eligible: moving *out* of a status, the supervisory board ("ban kiểm soát", "kiểm soát viên", internal
  control), bonds / warrants / fund certificates, margin-lending lists, moving to another exchange, voluntary
  delisting, suspension for a technical reason (share split, merger, change of exchange), a notice that a stock
  "may be" delisted without a decision.
- Publication date of the fiscal-year statements: the first notice whose title announces the audited annual
  statements (or the annual report) for that year, posted after year-end; if none, 31 March of the next year
  (flagged `date_source = DEADLINE`).
  The HOSE issuer feed does not carry the statement filings themselves, so the explanation of the audited profit
  change, which is filed with them, is also accepted as the publication notice.
- `risk_label_12m` = 1 when an eligible notice is dated within [publication date, publication date + 12 months]
  (same-day exchange decisions count, as in the published labels);
  `risk_label_24m` likewise with 24 months.

Usage:
  python tools/history_labels.py validate [cache=../history_cache]       # rules vs published labels, 2023+
  python tools/history_labels.py build [cache] [dest=datapack_history]    # labels for fiscal 2018-2021
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RATED = [2018, 2019, 2020, 2021]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s).replace("Đ", "D").replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn").lower()).strip()


STATUS = [("DELISTING", r"huy (?:bo )?(?:niem yet|dang ky giao dich)"),
          ("SUSPENSION", r"(?:tam ngung|ngung|dinh chi|tam dung) giao dich"),
          ("RESTRICTED_TRADING", r"han che giao dich"),
          ("CONTROL", r"(?:dien|bi|sang|vao) (?:\w+ )?kiem soat|kiem soat doi voi co phieu|canh bao va kiem soat"),
          ("WARNING", r"canh bao")]
EXCLUDE = [r"ra khoi (?:dien|tinh trang)", r"thoat khoi dien", r"ban kiem soat", r"kiem soat vien",
           r"kiem soat noi bo", r"trai phieu|chung quyen|chung chi quy", r"ky quy", r"chuyen (?:san|niem yet|sang niem yet)",
           r"niem yet (?:tai|tren) (?:so giao dich|sgd|hose|hsx|hnx)", r"tu nguyen", r"tach co phieu|sap nhap|hop nhat",
           r"thuoc truong hop (?:bi )?huy", r"canh bao (?:gia mao|lua dao|mao danh)", r"hoan thanh viec khac phuc"]


def classify(title: str) -> str:
    """Return the status type of an eligible notice, or '' when the notice is not eligible."""
    t = fold(title)
    if any(re.search(p, t) for p in EXCLUDE):
        return ""
    for kind, pat in STATUS:
        if re.search(pat, t):
            return kind
    return ""


ANNUAL = re.compile(r"(?:bao cao tai chinh|bctc)[^0-9]{0,60}(?:nam|kiem toan)[^0-9]{0,30}(20\d\d)|bao cao thuong nien[^0-9]{0,20}(20\d\d)")
# Filed with the audited statements: the explanation of the audited profit change (required when profit moves >= 10 %)
ANNUAL_GAP = re.compile(r"giai trinh[^.]{0,80}(?:loi nhuan|ket qua kinh doanh|lnst|kqkd)[^.]{0,80}nam (20\d\d)[^.]{0,40}kiem toan"
                        r"|giai trinh[^.]{0,60}kiem toan[^.]{0,60}nam (20\d\d)|bao cao kiem toan[^.]{0,30}nam (20\d\d)")
NOT_PERIOD = re.compile(r"quy [1-4i]|ban nien|6 thang|giua nien|soat xet|cham nop|gia han|dinh chinh|hop dong kiem toan")
NOT_ANNUAL = re.compile(r"giai trinh")


def publication_dates(notices: pd.DataFrame, years: list[int]) -> pd.DataFrame:
    rows = []
    t = notices.assign(f=notices.title.map(fold))
    for tk, g in t.groupby("company_id"):
        for y in years:
            hit = []
            for _, r in g.iterrows():
                if r.date <= f"{y}-12-31" or r.date > f"{y + 1}-12-31" or NOT_PERIOD.search(r.f):
                    continue
                m = None if NOT_ANNUAL.search(r.f) else ANNUAL.search(r.f)
                if m and int(m.group(1) or m.group(2)) == y and "bao cao thuong nien" not in r.f:
                    hit.append(r.date)
                    continue
                m = ANNUAL_GAP.search(r.f)
                if m and int(next(x for x in m.groups() if x)) == y:
                    hit.append(r.date)
            d, src = (min(hit), "NOTICE") if hit else (f"{y + 1}-03-31", "DEADLINE")
            rows.append({"company_id": tk, "fiscal_year": y, "prediction_date": d, "date_source": src})
    return pd.DataFrame(rows)


def label(notices: pd.DataFrame, pub: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    ev = notices.assign(event_type=notices.title.map(classify))
    ev = ev[ev.event_type != ""].drop_duplicates(["company_id", "date", "title"])
    out = []
    for r in pub.itertuples():
        start = pd.Timestamp(r.prediction_date)
        e = ev[ev.company_id == r.company_id]
        d = pd.to_datetime(e.date)
        # same-day decisions count: the exchange often acts on the day the audited statements come out
        in12 = e[(d >= start) & (d <= start + pd.DateOffset(months=12))].sort_values("date")
        in24 = e[(d >= start) & (d <= start + pd.DateOffset(months=24))]
        out.append({"company_id": r.company_id, "fiscal_year": r.fiscal_year, "prediction_date": r.prediction_date,
                    "date_source": r.date_source,
                    "label_window_end": (start + pd.DateOffset(months=12)).date().isoformat(),
                    "risk_label_12m": int(len(in12) > 0), "risk_label_24m": int(len(in24) > 0),
                    "first_event_type": in12.event_type.iloc[0] if len(in12) else "",
                    "first_event_date": in12.date.iloc[0] if len(in12) else "",
                    "first_event_title": in12.title.iloc[0] if len(in12) else ""})
    return pd.DataFrame(out), ev


def read_notices(cache: Path) -> pd.DataFrame:
    return pd.read_csv(cache / "notices.csv", encoding="utf-8-sig", dtype=str).fillna("")


def validate(cache: Path) -> dict:
    """Score the frozen rules on fiscal 2023-2025 against the published labels (only notices from 2023 onward)."""
    n = read_notices(cache)
    n = n[n.date >= "2023-01-01"]
    pubd = pd.read_csv(ROOT / "datapack_real" / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    pubd = pubd[pubd.risk_label_12m.notna()]
    # (a) title rules alone: published publication dates, my eligibility rules
    mine, _ = label(n, pubd[["company_id", "fiscal_year", "prediction_date"]].assign(date_source="PUBLISHED"))
    m = pubd.merge(mine, on=["company_id", "fiscal_year"], suffixes=("_pub", "_mine"))
    m = m[m.label_window_end_mine <= "2026-11-12"]           # windows the published labels could close
    a, b = m.risk_label_12m_pub.astype(int), m.risk_label_12m_mine
    res = {"rows": int(len(m)), "agree": round(float((a == b).mean()), 4),
           "published_pos": int(a.sum()), "mine_pos": int(b.sum()), "both_pos": int(((a == 1) & (b == 1)).sum()),
           "kappa": _kappa(a, b),
           "only_published": m[(a == 1) & (b == 0)][["company_id", "fiscal_year", "first_event_id"]].to_dict("records"),
           "only_mine": m[(a == 0) & (b == 1)][["company_id", "fiscal_year", "first_event_title"]].to_dict("records")}
    # (b) publication dates derived from notices vs the published prediction_date
    pd_mine = publication_dates(n, [2023, 2024, 2025])
    j = pubd.merge(pd_mine, on=["company_id", "fiscal_year"], suffixes=("_pub", "_mine"))
    j = j[j.date_source == "NOTICE"]
    diff = (pd.to_datetime(j.prediction_date_mine) - pd.to_datetime(j.prediction_date_pub)).dt.days
    res["publication_date"] = {"found_from_notices": int(len(j)), "of": int(len(pubd)),
                               "within_7_days": round(float((diff.abs() <= 7).mean()), 3),
                               "median_abs_days": float(diff.abs().median())}
    return res


def _kappa(a: pd.Series, b: pd.Series) -> float:
    po = float((a == b).mean())
    pe = float(a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()))
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def build(cache: Path, dest: Path) -> dict:
    n = read_notices(cache)
    data = pd.read_csv(dest / "data" / "income_statement.csv", encoding="utf-8-sig")[["company_id", "fiscal_year"]]
    rated = data[data.fiscal_year.isin(RATED)]
    pub = publication_dates(n[n.company_id.isin(rated.company_id)], RATED)
    pub = rated.merge(pub, on=["company_id", "fiscal_year"], how="left")
    pub["date_source"] = pub.date_source.fillna("DEADLINE")
    pub["prediction_date"] = pub.prediction_date.fillna(pub.fiscal_year.map(lambda y: f"{y + 1}-03-31"))
    lab, ev = label(n, pub)
    ref = dest / "reference"
    ref.mkdir(parents=True, exist_ok=True)
    lab.to_csv(ref / "risk_labels.csv", index=False, encoding="utf-8-sig")
    ev.to_csv(ref / "risk_events.csv", index=False, encoding="utf-8-sig")
    rep = {"rows": int(len(lab)), "positives_12m": int(lab.risk_label_12m.sum()),
           "positives_24m": int(lab.risk_label_24m.sum()),
           "by_year": lab.groupby("fiscal_year").risk_label_12m.agg(["size", "sum"]).to_dict("index"),
           "publication_date_from_notice": round(float((lab.date_source == "NOTICE").mean()), 3)}
    (dest / "metadata" / "label_report.json").write_text(json.dumps(rep, indent=1, default=int), encoding="utf-8")
    return rep


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "validate"
    cache = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "history_cache"
    if cmd == "validate":
        print(json.dumps(validate(cache), ensure_ascii=False, indent=1, default=str))
    else:
        dest = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "datapack_history"
        print(json.dumps(build(cache, dest), indent=1, default=int))


if __name__ == "__main__":
    main()
