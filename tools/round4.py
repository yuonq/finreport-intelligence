"""Round 4 (docs/preregistration-round4.md): new companies.

  python tools/round4.py build [cache]   # datapack_universe/ (listed) + datapack_universe_all/ (+ delisted), labels
  python tools/round4.py engine          # Part A: frozen round-2 engine -> outputs/round4_engine{,_all}.json
  python tools/round4.py panel [cache]   # features of the new companies -> outputs/round4_panel.csv
  python tools/round4.py fit             # Part B: train on the 279 (round-3 panel, FY2018-2024) -> outputs/round4_model.json
  python tools/round4.py test            # score the new companies once -> outputs/round4_test.json
  python tools/round4.py scores          # frozen scorecard on datapack_real -> reference/scorecard_scores.csv (app)

Labels use tools/history_labels.py functions unchanged (that file is frozen; only the rated years and the notice file
differ, as registered). Statements use the datapack_history mapping (tools/build_history_dataset.py).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

import build_history_dataset as BH  # noqa: E402
import history_labels as HL  # noqa: E402
import history_test as HT  # noqa: E402
from finreport import metrics as MET
import round3 as R  # noqa: E402
import round3_features as F  # noqa: E402

OUT = ROOT / "outputs"
YEARS = list(range(2016, 2025))
RATED = list(range(2018, 2025))
KEY = ["company_id", "fiscal_year"]
DP = {"listed": ROOT / "datapack_universe", "all": ROOT / "datapack_universe_all"}
FLOOR = {"HOSE": "HOSE", "HNX": "HNX", "UPCOM": "UPCoM"}
PANEL, MODEL, RESULT = OUT / "round4_panel.csv", OUT / "round4_model.json", OUT / "round4_test.json"


def notices(cache: Path) -> pd.DataFrame:
    return pd.read_csv(cache / "notices_round4.csv", encoding="utf-8-sig", dtype=str).fillna("")


def company_info(u: pd.DataFrame) -> pd.DataFrame:
    tmpl = pd.read_csv(ROOT / "datapack_real" / "data" / "company_info.csv", encoding="utf-8-sig", nrows=0).columns
    c = pd.DataFrame({"company_id": u.company_id, "company_name": u.company_name, "ticker_simulated": u.company_id,
                      "industry": u.industry, "subindustry": u.icb3_name.fillna(""), "headquarters": "",
                      "founded_year": "",
                      "listing_status_simulated": np.where(u.status == "listed", u.floor.map(FLOOR), "DELISTED"),
                      "fiscal_year_end": "12-31", "reporting_currency": "VND", "statement_unit": "VND_million",
                      "company_size_band": "", "data_is_synthetic": "FALSE"})
    return c[list(tmpl)]


def label_rows(n: pd.DataFrame, data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Same steps as history_labels.build, for the registered years and notice file."""
    rated = data[data.fiscal_year.isin(RATED)][KEY]
    pub = HL.publication_dates(n[n.company_id.isin(rated.company_id)], RATED)
    pub = rated.merge(pub, on=KEY, how="left")
    pub["date_source"] = pub.date_source.fillna("DEADLINE")
    pub["prediction_date"] = pub.prediction_date.fillna(pub.fiscal_year.map(lambda y: f"{y + 1}-03-31"))
    return HL.label(n, pub)


def build(cache: Path) -> dict:
    u = pd.read_csv(cache / "universe.csv", encoding="utf-8-sig", dtype=str)
    u = u[u.in_round4 == "1"]
    n = notices(cache)
    rep = {}
    for name, dest in DP.items():
        uu = u if name == "all" else u[u.status == "listed"]
        rows, dropped = BH.build_rows(cache, uu.company_id.tolist(), YEARS)
        kept = sorted({r["company_id"] for r in rows["is"]})
        data = dest / "data"
        data.mkdir(parents=True, exist_ok=True)
        company_info(uu[uu.company_id.isin(kept)]).to_csv(data / "company_info.csv", index=False, encoding="utf-8-sig")
        for part, file in [("is", "income_statement.csv"), ("bs", "balance_sheet.csv"), ("cf", "cashflow.csv"),
                           ("notes", "financial_notes.csv")]:
            pd.DataFrame(rows[part]).sort_values(KEY).to_csv(data / file, index=False, encoding="utf-8-sig")
        inc = pd.read_csv(data / "income_statement.csv", encoding="utf-8-sig")
        lab, ev = label_rows(n, inc)
        ref, meta = dest / "reference", dest / "metadata"
        ref.mkdir(parents=True, exist_ok=True)
        meta.mkdir(parents=True, exist_ok=True)
        lab.to_csv(ref / "risk_labels.csv", index=False, encoding="utf-8-sig")
        ev[ev.company_id.isin(kept)].to_csv(ref / "risk_events.csv", index=False, encoding="utf-8-sig")
        v = MET.validate(MET.load(data))
        hard = v[v.check.str.startswith(("BS:", "CF: CFO", "IS:", "CF↔"))]
        r = {"source": "Public data: annual statements from VNDirect's public finance API (VAS line items); "
                       "exchange notices from HOSE/HNX.",
             "registration": "docs/preregistration-round4.md", "companies_listed_in_universe": int(len(uu)),
             "companies_kept": len(kept), "company_years": len(rows["is"]), "dropped": len(dropped),
             "rated_rows": int(len(lab)), "positives_12m": int(lab.risk_label_12m.sum()),
             "positives_24m": int(lab.risk_label_24m.sum()),
             "by_year": lab.groupby("fiscal_year").risk_label_12m.agg(["size", "sum"]).to_dict("index"),
             "publication_date_from_notice": round(float((lab.date_source == "NOTICE").mean()), 3),
             "hard_identity_checks": int(len(hard)), "hard_identity_failures": int((hard.status != "PASS").sum())}
        (meta / "build_report.json").write_text(json.dumps({**r, "dropped_list": dropped}, ensure_ascii=False,
                                                           indent=1, default=int), encoding="utf-8")
        rep[name] = r
    return rep


def engine() -> dict:
    res = {}
    for name, dp in DP.items():
        df = HT.scored(dp, HT.S.TH_VN)
        r = {"primary_12m": HT.endpoints(df), "intervals_12m": HT.intervals(df),
             "secondary": {"label_24m": HT.endpoints(df, "risk_label_24m"), "intervals_24m": HT.intervals(df, "risk_label_24m"),
                           "by_year": {int(y): HT.endpoints(g) for y, g in df.groupby("fiscal_year")},
                           "by_exchange": {str(x): HT.endpoints(g) for x, g in df.groupby("listing_status_simulated")
                                           if g.risk_label_12m.sum() >= 5}}}
        lo = (r["intervals_12m"].get("auc_profitable") or [None])[0]
        r["decision_endpoint_1"] = "SUPPORTED" if lo is not None and lo > 0.5 else "NOT SUPPORTED"
        res[name] = r
        sfx = "" if name == "listed" else "_all"
        (OUT / f"round4_engine{sfx}.json").write_text(json.dumps({"registration": "docs/preregistration-round4.md",
                                                                   "set": name, **r}, indent=1, default=float),
                                                       encoding="utf-8")
        df.to_csv(OUT / f"round4_engine{sfx}_cases.csv", index=False, encoding="utf-8-sig")
    return res


def build_panel(cache: Path) -> pd.DataFrame:
    n = notices(cache)
    parts = []
    for name, dp in DP.items():
        acc = F.accounting(dp)
        eng = R._engine(dp)
        bs = pd.read_csv(dp / "data" / "balance_sheet.csv", encoding="utf-8-sig")
        inc = pd.read_csv(dp / "data" / "income_statement.csv", encoding="utf-8-sig")
        co = pd.read_csv(dp / "data" / "company_info.csv", encoding="utf-8-sig")
        lab = pd.read_csv(dp / "reference" / "risk_labels.csv", encoding="utf-8-sig")
        rows = lab[KEY + ["prediction_date", "date_source"]].reset_index(drop=True)
        b = rows.merge(bs, on=KEY, how="left")
        shares = pd.Series(b.share_capital_vnd_mn.to_numpy() * 1e6 / F.PAR_VND, index=rows.index)
        debt = pd.Series((b.short_term_debt_vnd_mn + 0.5 * b.long_term_debt_vnd_mn).to_numpy(), index=rows.index)
        mkt = F.market(cache, rows, shares, debt)
        nf = F.notice_flags(n, rows)
        nxt = inc[KEY + ["net_income_vnd_mn"]].assign(fiscal_year=lambda d: d.fiscal_year - 1).rename(
            columns={"net_income_vnd_mn": "ni_next"})
        p = (rows.merge(lab[KEY + ["risk_label_12m", "risk_label_24m", "label_window_end"]], on=KEY)
             .merge(acc, on=KEY).merge(eng, on=KEY, how="left").merge(mkt, on=KEY, how="left")
             .merge(nf, on=KEY, how="left").merge(inc[KEY + ["net_income_vnd_mn"]], on=KEY)
             .merge(nxt, on=KEY, how="left").merge(co[["company_id", "listing_status_simulated"]], on="company_id"))
        p["set"] = name
        parts.append(p)
    p = pd.concat(parts, ignore_index=True)
    # FY2024's next year (2025) is not in the new statements: next-year loss is left empty there
    p["loss_next_year"] = np.where(p.ni_next.notna(), (p.ni_next < 0).astype(float), np.nan)
    p["profitable"] = (p.net_income_vnd_mn >= 0).astype(int)
    p["primary_population"] = ((p.profitable == 1) & (p.under_status == 0)).astype(int)
    p["mkt_missing"] = p[R.MKT].isna().any(axis=1).astype(int)
    p.to_csv(PANEL, index=False, encoding="utf-8-sig")
    return p


def fit() -> dict:
    R.TRAIN = RATED          # registered: the 279 companies, fiscal 2018-2024
    p = pd.read_csv(R.PANEL, encoding="utf-8-sig")
    m = R.fit_model(p, R.FEATURES, rule="min_cv")
    m["registration"] = "docs/preregistration-round4.md"
    m["ablations"] = {name: R.fit_model(p, feats, rule="min_cv") for name, feats in
                      (("accounting", R.ACC), ("accounting+market", R.ACC + R.MKT + ["mkt_missing"]))}
    MODEL.write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def test() -> dict:
    m = json.loads(MODEL.read_text(encoding="utf-8"))
    p = pd.read_csv(PANEL, encoding="utf-8-sig")
    p["scorecard_p"] = R.predict(m, p)
    for name, abl in m["ablations"].items():
        p[f"abl_{name}"] = R.predict(abl, p)
    p["neg_altman_z2"] = -p.altman_z2
    base = {"scorecard": "scorecard_p", "engine_round2": "engine_risk_score", "altman_z2": "neg_altman_z2",
            "leverage_tl_ta": "tl_ta"}
    lst = p[p.set == "listed"]
    prim = lst[lst.primary_population == 1]
    allp = p[(p.set == "all") & (p.primary_population == 1)]
    res = {"registration": "docs/preregistration-round4.md", "model_lambda": m["lambda"],
           "train_rows": m["rows"], "train_positives": m["positives"],
           "non_zero": {k: v for k, v in m["coef"].items() if v},
           "primary_12m": R.evaluate(prim, base),
           "secondary": {
               "with_delisted_12m": R.evaluate(allp, base),
               "primary_24m": R.evaluate(prim, base, "risk_label_24m"),
               "next_year_loss_profitable": R.evaluate(lst[(lst.profitable == 1) & lst.loss_next_year.notna()], base,
                                                       "loss_next_year"),
               "ablations_primary": {n: R.RV.auc(prim[f"abl_{n}"].to_numpy(), prim.risk_label_12m.to_numpy().astype(bool))
                                     for n in m["ablations"]},
               "by_exchange_primary": {str(x): R.evaluate(g, base) for x, g in prim.groupby("listing_status_simulated")
                                       if g.risk_label_12m.sum() >= 5},
               "by_year_primary": {int(y): R.evaluate(g, base) for y, g in prim.groupby("fiscal_year")}}}
    e = res["primary_12m"]
    lo = (e["auc_ci"]["scorecard"] or [0])[0]
    d = e["auc_diff_scorecard_minus"]["engine_round2"]["diff"]
    res["decision"] = {"auc_lower_bound_above_0_5": bool(lo > 0.5), "at_least_engine": bool(d >= 0),
                       "brier_below_base_rate": bool(e["brier"] < e["brier_base_rate"]),
                       "show_scorecard_in_app": bool(lo > 0.5 and d >= 0 and e["brier"] < e["brier_base_rate"])}
    RESULT.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    p.to_csv(OUT / "round4_test_cases.csv", index=False, encoding="utf-8-sig")
    return res


LABEL_VI = {"wc_ta": "Vốn lưu động / tổng tài sản", "ebit_ta": "EBIT / tổng tài sản", "cash_ta": "Tiền / tổng tài sản",
            "loss_prev": "Lỗ năm trước", "engine_risk_score": "Điểm rủi ro của engine", "log_price": "Thị giá cổ phiếu",
            "mkt_missing": "Thiếu dữ liệu giá", "audit_modified": "Ý kiến kiểm toán không chấp nhận toàn phần",
            "re_ta": "Lợi nhuận giữ lại / tổng tài sản", "bve_tl": "Vốn chủ / nợ", "ni_ta": "ROA", "tl_ta": "Nợ / tổng tài sản",
            "cfo_tl": "CFO / nợ", "st_debt_share": "Tỷ trọng nợ ngắn hạn", "icr_capped": "Khả năng trả lãi",
            "log_assets": "Quy mô tài sản", "sales_growth": "Tăng trưởng doanh thu", "ni_ta_change": "Thay đổi ROA",
            "exret_12m": "Lợi suất vượt trội 12 tháng", "vol_12m": "Biến động giá 12 tháng", "log_mcap": "Vốn hóa",
            "naive_dd": "Khoảng cách tới vỡ nợ", "zero_volume_share": "Tỷ lệ ngày không giao dịch",
            "late_filing": "Chậm nộp báo cáo", "profit_gap_explained": "Giải trình chênh lệch lợi nhuận",
            "auditor_change": "Đổi kiểm toán", "cfo_resign": "Kế toán trưởng/giám đốc tài chính từ nhiệm",
            "tax_penalty": "Bị phạt thuế"}


def scores() -> pd.DataFrame:
    """Frozen round-4 scorecard on the bundled real dataset (279 companies, fiscal 2022-2025), from the round-3 panel.
    Written to datapack_real/reference/scorecard_scores.csv; the app shows it next to the round-2 levels."""
    m = json.loads(MODEL.read_text(encoding="utf-8"))
    p = pd.read_csv(R.PANEL, encoding="utf-8-sig")
    p = p[p.fiscal_year.between(2022, 2025)].reset_index(drop=True)
    pts = R.points(m, p)
    out = p[KEY].copy()
    out["in_population"] = p.primary_population.astype(int)
    out["probability_12m"] = R.predict(m, p).round(4)
    for c in pts.columns:
        out[f"pts_{c}"] = pts[c].astype(int)
    out["top_factors"] = [" | ".join([f"{c}:{int(v):+d}" for c, v in row.sort_values(ascending=False).items() if v > 0][:3])
                          for _, row in pts.iterrows()]
    out.to_csv(ROOT / "datapack_real" / "reference" / "scorecard_scores.csv", index=False, encoding="utf-8-sig")
    meta = {"model": "outputs/round4_model.json", "registration": "docs/preregistration-round4.md",
            "results": "docs/round4-results.md", "population": "profitable and not under exchange status",
            "train": "279 companies, fiscal 2018-2024 (these rows were in training up to 2024)",
            "base_rate_train": round(m["positives"] / m["rows"], 4), "labels_vi": LABEL_VI}
    eng = OUT / "round4_engine.json"
    if eng.is_file():   # the evidence the app quotes when it tells users which signal to trust first
        a = json.loads(eng.read_text(encoding="utf-8"))["primary_12m"]
        meta["engine_new_companies"] = {"net_loss_precision": a["net_loss"]["precision"], "net_loss_recall": a["net_loss"]["recall"],
                                        "critical_precision": a["critical"]["precision"], "critical_recall": a["critical"]["recall"],
                                        "critical_flagged_share": a["critical"]["flagged_share"],
                                        "auc_profitable": a["auc_profitable"]}
    if RESULT.is_file():
        e = json.loads(RESULT.read_text(encoding="utf-8"))["primary_12m"]
        meta["test_new_companies"] = {"auc": e["auc"]["scorecard"], "auc_ci": e["auc_ci"]["scorecard"],
                                      "auc_engine": e["auc"]["engine_round2"], "rows": e["rows"], "positives": e["positives"]}
    (ROOT / "datapack_real" / "reference" / "scorecard_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    cache = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "history_cache"
    if cmd == "build":
        print(json.dumps(build(cache), indent=1, default=int))
    elif cmd == "engine":
        for name, r in engine().items():
            p, ci = r["primary_12m"], r["intervals_12m"]
            print(f"== {name}: n={p['rows']} pos={p['positives']} | AUC all {p['auc_all']} {ci.get('auc_all')} | "
                  f"profitable {p['auc_profitable']} {ci.get('auc_profitable')} ({p['profitable_positives']}/"
                  f"{p['profitable_rows']}) -> {r['decision_endpoint_1']} | CRITICAL F1 {p['critical']['f1']} vs net "
                  f"loss {p['net_loss']['f1']} {ci.get('f1_critical_minus_net_loss')}")
    elif cmd == "panel":
        p = build_panel(cache)
        print(p.groupby(["set", "fiscal_year"]).agg(rows=("company_id", "size"), primary=("primary_population", "sum"),
                                                    pos=("risk_label_12m", "sum"), mkt_missing=("mkt_missing", "mean"))
              .to_string())
    elif cmd == "fit":
        m = fit()
        print(f"train rows {m['rows']} positives {m['positives']} lambda {m['lambda']:.4g}; non-zero: "
              f"{ {k: round(v, 3) for k, v in m['coef'].items() if v} }")
    elif cmd == "scores":
        o = scores()
        print(o.groupby("fiscal_year").agg(rows=("company_id", "size"), pop=("in_population", "sum"),
                                           p_mean=("probability_12m", "mean")).to_string())
    elif cmd == "test":
        r = test()
        e = r["primary_12m"]
        print(json.dumps({k: e[k] for k in ("rows", "positives", "auc", "auc_ci", "auc_diff_scorecard_minus",
                                             "precision_at_k", "brier", "brier_base_rate")} | {"decision": r["decision"]},
                         indent=1, default=float))


if __name__ == "__main__":
    main()
