"""Download the raw material for the out-of-sample test on earlier years (fiscal 2016-2021).

Three public sources, one request per company and source, responses cached as received (never edited):

- Annual statements: VNDirect's public finance API (`api-finfo.vndirect.com.vn/v4/financial_statements`), VAS
  line items by item code, fiscal 2007 onward; plus its item dictionary (`financial_models`).
- Daily prices: VNDirect's public price API (`v4/stock_prices`), raw and adjusted, from 2016.
- HOSE notices: the exchange's own news API, per issuer (`api.hsx.vn/n/api/v1/1/news/relatedType/{id}/1`); the issuer
  id comes from `api.hsx.vn/l/api/v1/1/securities/stock?code=`.
- HNX / UPCoM notices: the disclosure list on hnx.vn (`ModuleIssuer/List/ThongTinCongBo`), both boards for every
  company, because a company may have moved between exchanges.

Every company is queried on every source; a company not found on a source gets an empty, recorded result. Requests
are sequential with a pause between them. The cache lives outside the repository (raw responses are large); only the
dataset built from it (`tools/build_history_dataset.py`) is committed.

Usage: python tools/fetch_history.py [cache_dir=../history_cache] [tickers_csv=datapack_real/data/company_info.csv]
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
from datetime import datetime, UTC
from pathlib import Path

import pandas as pd
import requests

try:  # hnx.vn serves an incomplete certificate chain; the OS trust store completes it (verification stays on)
    import truststore
    truststore.inject_into_ssl()
except ImportError:  # pragma: no cover
    truststore = None

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0"}
NEWS_FROM, NEWS_TO = "2017-01-01", "2026-11-30"
PAUSE = 0.35


def _get(url: str, **kw) -> requests.Response:
    for attempt in range(4):
        try:
            r = requests.get(url, headers=kw.pop("headers", UA), timeout=(10, 60), **kw)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(2 + 3 * attempt)


def _cached(path: Path, fetch) -> bytes:
    if path.is_file() and path.stat().st_size:
        return path.read_bytes()
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    time.sleep(PAUSE)
    return data


def vnd_statements(tk: str, cache: Path) -> bytes:
    url = "https://api-finfo.vndirect.com.vn/v4/financial_statements"
    q = {"q": f"code:{tk}~reportType:ANNUAL~modelType:1,2,3", "size": 20000}
    return _cached(cache / "vnd" / f"{tk}.json", lambda: _get(url, params=q).content)


def vnd_dictionary(tk: str, cache: Path) -> bytes:
    url = "https://api-finfo.vndirect.com.vn/v4/financial_models"
    q = {"q": f"codeList:{tk}~modelType:1,2,3", "size": 999, "sort": "displayOrder:asc"}
    return _cached(cache / "vnd_dict" / f"{tk}.json", lambda: _get(url, params=q).content)


def vnd_prices(tk: str, cache: Path) -> bytes:
    """Daily prices (raw and split/dividend-adjusted, thousand VND) from 2016, for the market variables of round 3."""
    url = "https://api-finfo.vndirect.com.vn/v4/stock_prices"
    q = {"sort": "date", "q": f"code:{tk}~date:gte:2016-01-01~date:lte:{NEWS_TO}", "size": 9999, "page": 1}
    return _cached(cache / "prices" / f"{tk}.json", lambda: _get(url, params=q).content)


def hose_issuer(tk: str, cache: Path) -> int | None:
    url = "https://api.hsx.vn/l/api/v1/1/securities/stock"
    raw = _cached(cache / "hose_issuer" / f"{tk}.json",
                  lambda: _get(url, params={"pageIndex": 1, "pageSize": 20, "code": tk}).content)
    hits = [x for x in json.loads(raw)["data"]["list"] if str(x.get("code", "")).upper() == tk]
    if hits:
        return int(hits[0]["id"])
    # A company that has left HOSE is no longer listed by code; its issuer id is still on any of its HOSE notices.
    for nid in SEED_NEWS.get(tk, [])[:3]:
        url = f"https://api.hsx.vn/n/api/v1/1/news/{nid}"
        d = json.loads(_cached(cache / "hose_issuer" / f"{tk}_news_{nid}.json", lambda: _get(url).content)).get("data") or {}
        if d.get("relatedType") == 1 and d.get("relatedId"):
            return int(d["relatedId"])
    return None


def _seed_news() -> dict[str, list[str]]:
    """HOSE notice ids already known per company (datapack_real/reference/risk_events.csv), to recover issuer ids."""
    f = ROOT / "datapack_real" / "reference" / "risk_events.csv"
    if not f.is_file():
        return {}
    ev = pd.read_csv(f, encoding="utf-8-sig", dtype=str)
    ev["nid"] = ev.source_url.fillna("").str.extract(r"api\.hsx\.vn/n/api/v1/1/news/(\d+)")[0]
    ev = ev.dropna(subset=["nid"])
    return {k: g.nid.tolist() for k, g in ev.groupby("company_id")}


SEED_NEWS = _seed_news()


def hose_news(tk: str, issuer: int, cache: Path) -> list[dict]:
    out, page = [], 1
    while True:
        url = f"https://api.hsx.vn/n/api/v1/1/news/relatedType/{issuer}/1"
        q = {"startDate": NEWS_FROM, "endDate": NEWS_TO, "pageIndex": page, "pageSize": 1000}
        j = json.loads(_cached(cache / "hose_news" / f"{tk}_{page}.json", lambda: _get(url, params=q).content))
        if j.get("success") is not True:
            raise ValueError(f"HOSE {tk}: unsuccessful response")
        lst, paging = j["data"]["list"], j["data"]["paging"]
        for it in lst:
            if it.get("relatedId") != issuer:
                raise ValueError(f"HOSE {tk}: issuer filter not respected")
            out.append({"company_id": tk, "source": "HOSE", "notice_id": str(it["id"]),
                        "date": datetime.fromtimestamp(it["postedDate"], UTC).date().isoformat(),
                        "title": html.unescape(it.get("title") or "").strip(),
                        "url": f"https://api.hsx.vn/n/api/v1/1/news/{it['id']}"})
        if page >= int(paging["totalPages"] or 0) or not lst:
            if len(out) != int(paging["totalCount"]):
                raise ValueError(f"HOSE {tk}: {len(out)} of {paging['totalCount']} notices")
            return out
        page += 1


ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", s))).strip()


def hnx_news(tk: str, board: str, cache: Path) -> list[dict]:
    """board: NY (HNX listed) or UC (UPCoM). One request returns the whole list (pNumRecord large)."""
    url = "https://www.hnx.vn/ModuleIssuer/List/ThongTinCongBo"
    f = lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%d/%m/%Y")  # noqa: E731
    form = {"pMarketCode": board, "pNumPage": 1, "pAction": 1, "pNhomTin": "", "pTieuDeTin": "", "pStockCode": tk,
            "pFromDate": f(NEWS_FROM), "pToDate": f(NEWS_TO), "pOrderBy": "", "pNumRecord": 5000}
    hdr = {**UA, "Referer": "https://www.hnx.vn", "X-Requested-With": "XMLHttpRequest"}

    def fetch() -> bytes:
        for attempt in range(4):
            try:
                r = requests.post(url, data=form, headers=hdr, timeout=(10, 90))
                r.raise_for_status()
                return r.content
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(2 + 3 * attempt)

    page = _cached(cache / "hnx_news" / f"{tk}_{board}.html", fetch).decode("utf-8-sig", "replace")
    out = []
    for row in ROW.findall(page):
        cells = [_text(c) for c in CELL.findall(row)]
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})", cells[1]) if len(cells) >= 3 else None
        if not m:
            continue
        nid = re.search(r"(\d{5,})", row)
        out.append({"company_id": tk, "source": "HNX" if board == "NY" else "UPCOM",
                    "notice_id": nid.group(1) if nid else "", "date": f"{m[3]}-{m[2]}-{m[1]}", "title": cells[2],
                    "url": ("https://www.hnx.vn/ModuleArticles/ArticlesCPEtfs/PopupTinCongBoDetail?pArticlesID="
                            + nid.group(1)) if nid else ""})
    declared = re.search(r"Tổng số\s*([\d.,]+)\s*bản ghi", html.unescape(page))
    if declared and int(re.sub(r"\D", "", declared.group(1))) != len(out):
        raise ValueError(f"HNX {tk} {board}: parsed {len(out)} of {declared.group(1)} rows")
    return out


def main() -> None:
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "history_cache"
    src = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "datapack_real" / "data" / "company_info.csv"
    tickers = pd.read_csv(src, encoding="utf-8-sig").company_id.astype(str).str.upper().tolist()
    tag = sys.argv[3] if len(sys.argv) > 3 else ""   # e.g. "round4": writes notices_round4.csv, fetch_log_round4.json
    sfx = f"_{tag}" if tag else ""
    cache.mkdir(parents=True, exist_ok=True)
    notices, log = [], []
    for i, tk in enumerate(tickers, 1):
        rec = {"company_id": tk}
        try:
            vnd_statements(tk, cache)
            vnd_dictionary(tk, cache)
            vnd_prices(tk, cache)
            rec["vnd"] = "ok"
        except Exception as e:  # recorded, not hidden
            rec["vnd"] = f"error: {e}"
        try:
            issuer = hose_issuer(tk, cache)
            rec["hose_issuer"] = issuer
            if issuer:
                n = hose_news(tk, issuer, cache)
                notices += n
                rec["hose_notices"] = len(n)
        except Exception as e:
            rec["hose"] = f"error: {e}"
        for board in ("NY", "UC"):
            try:
                n = hnx_news(tk, board, cache)
                notices += n
                rec[f"hnx_{board}"] = len(n)
            except Exception as e:
                rec[f"hnx_{board}"] = f"error: {e}"
        log.append(rec)
        if i % 20 == 0 or i == len(tickers):
            print(f"{i}/{len(tickers)} companies", flush=True)
    pd.DataFrame(notices).drop_duplicates(["source", "notice_id", "company_id", "date", "title"]).to_csv(
        cache / f"notices{sfx}.csv", index=False, encoding="utf-8-sig")
    (cache / f"fetch_log{sfx}.json").write_text(json.dumps(
        {"fetched_utc": datetime.now(UTC).isoformat(timespec="seconds"), "news_window": [NEWS_FROM, NEWS_TO],
         "companies": log}, ensure_ascii=False, indent=1), encoding="utf-8")
    errs = [r for r in log if any(str(v).startswith("error") for v in r.values())]
    print(f"notices: {len(notices)}; companies with an error: {len(errs)}; cache: {cache}")


if __name__ == "__main__":
    main()
