"""Round 4 company universe: every stock listed on HOSE/HNX/UPCoM (and those delisted), non-financial, from VNDirect's
public finance API. Writes <cache>/universe.csv; the plan is in docs/preregistration-round4.md.

    python tools/universe.py [cache]

Industry: VNDirect ICB level 3, renamed to the industry names of datapack_real/ where the two classifications agree
for most of the 279 companies already there. Financials and real estate (ICB 8000) are excluded, as in datapack_real/.
Delisted companies have no ICB code in the feed; they are excluded by name when the name says bank, securities,
insurance, fund, finance or real estate.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

import fetch_history as FH  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
API = "https://api-finfo.vndirect.com.vn/v4"
FIN_NAME = re.compile(r"ngan hang|chung khoan|bao hiem|quy dau tu|tai chinh|bat dong san|dia oc|nha dat|invest(?:ment)? fund",
                      re.I)


def _fold(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def fetch_lists(cache: Path) -> tuple[list[dict], list[dict]]:
    out = []
    for status in ("LISTED", "DELISTED"):
        raw = FH._cached(cache / "universe" / f"stocks_{status}.json", lambda s=status: FH._get(
            f"{API}/stocks", params={"q": f"type:STOCK~status:{s}", "size": 5000}).content)
        out += json.loads(raw)["data"]
    raw = FH._cached(cache / "universe" / "icb3.json", lambda: FH._get(
        f"{API}/industry_classification", params={"q": "industryLevel:3", "size": 500}).content)
    return out, json.loads(raw)["data"]


def build(cache: Path) -> pd.DataFrame:
    stocks, icb = fetch_lists(cache)
    icb_of = {}
    for g in icb:
        for c in str(g.get("codeList", "")).split(","):
            if c.strip():
                icb_of[c.strip().upper()] = (str(g["industryCode"]), str(g.get("vietnameseName", "")).strip())
    known = pd.read_csv(ROOT / "datapack_real" / "data" / "company_info.csv", encoding="utf-8-sig")
    known_ind = dict(zip(known.company_id, known.industry))
    votes: dict[str, Counter] = {}
    for tk, ind in known_ind.items():
        if tk in icb_of:
            votes.setdefault(icb_of[tk][1], Counter())[ind] += 1
    rename = {k: v.most_common(1)[0][0] for k, v in votes.items()}
    rows = []
    for s in stocks:
        tk = str(s["code"]).upper()
        code, name = icb_of.get(tk, ("", ""))
        listed = s.get("status") == "listed"
        if tk in known_ind:
            why = "in datapack_real"
        elif code.startswith("8") or (not code and FIN_NAME.search(_fold(s.get("companyName", "")))):
            why = "financial or real estate"
        elif listed and not code:
            why = "no industry code"
        else:
            why = ""
        rows.append({"company_id": tk, "company_name": str(s.get("companyName", "")).strip(), "floor": s.get("floor"),
                     "status": s.get("status"), "listed_date": s.get("listedDate"), "delisted_date": s.get("delistedDate"),
                     "icb3_code": code, "icb3_name": name,
                     "industry": known_ind.get(tk) or rename.get(name) or name or "Khác",
                     "in_round4": int(why == ""), "excluded_because": why})
    u = pd.DataFrame(rows).drop_duplicates("company_id").sort_values("company_id")
    u.to_csv(cache / "universe.csv", index=False, encoding="utf-8-sig")
    return u


def main() -> None:
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "history_cache"
    u = build(cache)
    print(u.groupby(["status", "excluded_because"]).size().to_string())
    print(u[u.in_round4 == 1].groupby(["status", "floor"]).size().to_string())


if __name__ == "__main__":
    main()
