"""Round 3 (docs/preregistration-round3.md): build the panel, fit the scorecard on fiscal 2018-2021, freeze it, test
once on fiscal 2023-2025.

  python tools/round3.py panel [cache]   # features + labels -> outputs/round3_panel.csv
  python tools/round3.py fit             # training years only -> outputs/round3_model.json (frozen)
  python tools/round3.py test            # reads the frozen model, scores test years -> outputs/round3_test.json
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

import history_labels as HL  # noqa: E402
from finreport import pipeline as P
import real_validation as RV  # noqa: E402
import round3_features as F  # noqa: E402
import round3_model as M  # noqa: E402
from finreport import signals as S

OUT = ROOT / "outputs"
PANEL, MODEL, RESULT = OUT / "round3_panel.csv", OUT / "round3_model.json", OUT / "round3_test.json"
TRAIN, TEST = [2018, 2019, 2020, 2021], [2023, 2024, 2025]
KEY = ["company_id", "fiscal_year"]
ACC = ["wc_ta", "re_ta", "ebit_ta", "bve_tl", "ni_ta", "tl_ta", "cash_ta", "cfo_tl", "st_debt_share", "icr_capped",
       "log_assets", "sales_growth", "ni_ta_change", "loss_prev", "engine_risk_score"]
MKT = ["exret_12m", "vol_12m", "log_mcap", "log_price", "naive_dd", "zero_volume_share"]
NOT = list(F.NOTICE_RULES)
FEATURES = ACC + MKT + ["mkt_missing"] + NOT
LAMBDAS = [float(x) for x in np.logspace(-4, -1, 13)]
REPS, SEED = 1000, 20261204


def _engine(dp: Path) -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        out = P.run(dp, S.TH_VN)[0]
    return out[KEY + ["risk_score"]].rename(columns={"risk_score": "engine_risk_score"})


def build_panel(cache: Path) -> pd.DataFrame:
    hist, real = ROOT / "datapack_history", ROOT / "datapack_real"
    acc = pd.concat([F.accounting(hist), F.accounting(real)], ignore_index=True)
    # growth features are computed within each source; FY2022 (first year of datapack_real) is neither a train nor a test year
    acc = acc.sort_values(KEY).drop_duplicates(KEY, keep="last")
    eng = pd.concat([_engine(hist), _engine(real)], ignore_index=True)
    bs = pd.concat([pd.read_csv(d / "data" / "balance_sheet.csv", encoding="utf-8-sig") for d in (hist, real)])
    inc = pd.concat([pd.read_csv(d / "data" / "income_statement.csv", encoding="utf-8-sig") for d in (hist, real)])
    notices = HL.read_notices(cache)
    years = list(range(2018, 2026))
    rows = acc[acc.fiscal_year.isin(years)][KEY]
    pub = HL.publication_dates(notices[notices.company_id.isin(rows.company_id)], years)
    rows = rows.merge(pub, on=KEY, how="left")
    rows["date_source"] = rows.date_source.fillna("DEADLINE")
    rows["prediction_date"] = rows.prediction_date.fillna(rows.fiscal_year.map(lambda y: f"{y + 1}-03-31"))
    lab, _ = HL.label(notices, rows)
    rows = rows.reset_index(drop=True)
    b = rows.merge(bs, on=KEY, how="left")
    shares = pd.Series(b.share_capital_vnd_mn.to_numpy() * 1e6 / F.PAR_VND, index=rows.index)
    debt = pd.Series((b.short_term_debt_vnd_mn + 0.5 * b.long_term_debt_vnd_mn).to_numpy(), index=rows.index)
    mkt = F.market(cache, rows, shares, debt)
    nf = F.notice_flags(notices, rows)
    nxt = inc[KEY + ["net_income_vnd_mn"]].assign(fiscal_year=lambda d: d.fiscal_year - 1).rename(
        columns={"net_income_vnd_mn": "ni_next"})
    p = (rows.merge(lab[KEY + ["risk_label_12m", "risk_label_24m", "label_window_end"]], on=KEY)
         .merge(acc, on=KEY).merge(eng, on=KEY, how="left").merge(mkt, on=KEY, how="left").merge(nf, on=KEY, how="left")
         .merge(inc[KEY + ["net_income_vnd_mn"]], on=KEY).merge(nxt, on=KEY, how="left"))
    p["loss_next_year"] = np.where(p.ni_next.notna(), (p.ni_next < 0).astype(float), np.nan)
    p["profitable"] = (p.net_income_vnd_mn >= 0).astype(int)
    p["primary_population"] = ((p.profitable == 1) & (p.under_status == 0)).astype(int)
    p["mkt_missing"] = p[MKT].isna().any(axis=1).astype(int)
    p.to_csv(PANEL, index=False, encoding="utf-8-sig")
    return p


def _design(p: pd.DataFrame, feats: list[str], stats: dict | None = None):
    X = p[feats].astype(float).copy()
    if stats is None:
        med = X.median()
        Xf = X.fillna(med)
        stats = {"median": med.to_dict(), "mean": Xf.mean().to_dict(), "sd": Xf.std().replace(0, 1).to_dict()}
    X = X.fillna(pd.Series(stats["median"]))
    X = (X - pd.Series(stats["mean"])) / pd.Series(stats["sd"])
    return X.to_numpy(), stats


def fit_model(p: pd.DataFrame, feats: list[str], label: str = "risk_label_12m", pop: str = "primary_population",
              rule: str = "one_se") -> dict:
    tr = p[p.fiscal_year.isin(TRAIN) & (p[pop] == 1) & p[label].notna()]
    X, stats = _design(tr, feats)
    y = tr[label].to_numpy().astype(float)
    lam, table, oof = M.cv_lambda(X, y, tr.company_id.to_numpy(), LAMBDAS)
    if rule == "min_cv":   # exploratory: the penalty with the lowest CV log-loss (not the registered one-SE rule)
        lam = min(table, key=lambda r: r["cv_logloss"])["lambda"]
        oof = M.cv_oof(X, y, tr.company_id.to_numpy(), lam)
    b, w = M.fit_l1_logit(X, y, lam)
    a, c = M.fit_platt(oof, y)
    return {"features": feats, "label": label, "population": pop, "rule": rule, "train_years": TRAIN, "rows": int(len(tr)),
            "positives": int(y.sum()), "lambda": lam, "cv": table, "intercept": b, "coef": dict(zip(feats, w.tolist())),
            "platt": [a, c], "scaler": stats}


def predict(model: dict, p: pd.DataFrame) -> np.ndarray:
    X, _ = _design(p, model["features"], model["scaler"])
    z = model["intercept"] + X @ np.array([model["coef"][f] for f in model["features"]])
    a, c = model["platt"]
    return 1 / (1 + np.exp(-(a * z + c)))


def points(model: dict, p: pd.DataFrame) -> pd.DataFrame:
    """Scorecard points per feature = coefficient x standardised value (log-odds units x 20, rounded)."""
    X, _ = _design(p, model["features"], model["scaler"])
    w = np.array([model["coef"][f] for f in model["features"]])
    pts = pd.DataFrame(np.round(X * w * 20), columns=model["features"], index=p.index)
    return pts.loc[:, [f for f in model["features"] if model["coef"][f] != 0]]


# ------------------------------------------------------------------ evaluation
def prec_at_k(df: pd.DataFrame, col: str, k: int, label: str) -> float:
    hits = [g.nlargest(k, col)[label].mean() for _, g in df.groupby("fiscal_year") if len(g) >= k]
    return round(float(np.mean(hits)), 3) if hits else float("nan")


def evaluate(df: pd.DataFrame, scores: dict[str, str], label: str = "risk_label_12m") -> dict:
    y = df[label].to_numpy().astype(bool)
    res = {"rows": int(len(df)), "positives": int(y.sum()), "base_rate": round(float(y.mean()), 4), "auc": {}, "precision_at_k": {}}
    for name, col in scores.items():
        res["auc"][name] = RV.auc(df[col].to_numpy(), y)
        res["precision_at_k"][name] = {k: prec_at_k(df, col, k, label) for k in (10, 20, 30)}
    rng = np.random.default_rng(SEED)
    groups = {c: g for c, g in df.groupby("company_id")}
    ids = np.array(list(groups))
    boot = {n: [] for n in scores}
    diff = {n: [] for n in scores if n != "scorecard"}
    for _ in range(REPS):
        s = pd.concat([groups[c] for c in rng.choice(ids, len(ids), replace=True)], ignore_index=True)
        ys = s[label].to_numpy().astype(bool)
        a = {n: RV.auc(s[c].to_numpy(), ys) for n, c in scores.items()}
        for n, v in a.items():
            if v is not None:
                boot[n].append(v)
        if a.get("scorecard") is not None:
            for n in diff:
                if a[n] is not None:
                    diff[n].append(a["scorecard"] - a[n])
    ci = lambda v: [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)] if v else None  # noqa: E731
    res["auc_ci"] = {n: ci(v) for n, v in boot.items()}
    res["auc_diff_scorecard_minus"] = {n: {"diff": round((res["auc"]["scorecard"] or 0) - (res["auc"][n] or 0), 3), "ci": ci(v)}
                                       for n, v in diff.items()}
    if "scorecard_p" in df:
        res["brier"] = round(M.brier(y.astype(float), df.scorecard_p.to_numpy()), 4)
        res["brier_base_rate"] = round(M.brier(y.astype(float), np.full(len(y), y.mean())), 4)
        res["reliability"] = M.reliability(y.astype(float), df.scorecard_p.to_numpy())
    return res


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "panel"
    if cmd == "panel":
        cache = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "history_cache"
        p = build_panel(cache)
        print(p.groupby("fiscal_year").agg(rows=("company_id", "size"), primary=("primary_population", "sum"),
                                           mkt_missing=("mkt_missing", "mean")).to_string())
        return
    p = pd.read_csv(PANEL, encoding="utf-8-sig")
    if cmd == "fit":
        m = fit_model(p, FEATURES)
        m["ablations"] = {name: fit_model(p, feats) for name, feats in
                          (("accounting", ACC), ("accounting+market", ACC + MKT + ["mkt_missing"]))}
        m["exploratory_min_cv"] = fit_model(p, FEATURES, rule="min_cv")
        MODEL.write_text(json.dumps(m, indent=1), encoding="utf-8")
        nz = {k: round(v, 3) for k, v in m["coef"].items() if v}
        print(f"train rows {m['rows']} positives {m['positives']} lambda {m['lambda']:.4g}; non-zero: {nz}")
        return
    m = json.loads(MODEL.read_text(encoding="utf-8"))
    t = p[p.fiscal_year.isin(TEST)].copy()
    t["scorecard_p"] = predict(m, t)
    for name, abl in m["ablations"].items():
        t[f"abl_{name}"] = predict(abl, t)
    t["exploratory_p"] = predict(m["exploratory_min_cv"], t)
    t["neg_altman_z2"] = -t.altman_z2
    base = {"scorecard": "scorecard_p", "engine_round2": "engine_risk_score", "altman_z2": "neg_altman_z2", "leverage_tl_ta": "tl_ta"}
    prim = t[t.primary_population == 1]
    res = {"registration": "docs/preregistration-round3.md", "model_lambda": m["lambda"],
           "non_zero": {k: v for k, v in m["coef"].items() if v},
           "primary_12m": evaluate(prim, base),
           "secondary": {
               "primary_24m": evaluate(prim, base, "risk_label_24m"),
               "next_year_loss_profitable": evaluate(t[(t.profitable == 1) & t.loss_next_year.notna()], base, "loss_next_year"),
               "exploratory_min_cv_12m": evaluate(prim.assign(scorecard_p=prim.exploratory_p), base),
               "exploratory_non_zero": {k: v for k, v in m["exploratory_min_cv"]["coef"].items() if v},
               "ablations_primary": {n: RV.auc(prim[f"abl_{n}"].to_numpy(), prim.risk_label_12m.to_numpy().astype(bool))
                                     for n in m["ablations"]},
               "by_year_primary": {int(y): evaluate(g, base) for y, g in prim.groupby("fiscal_year")}}}
    e = res["primary_12m"]
    lo = (e["auc_ci"]["scorecard"] or [0])[0]
    d2 = e["auc_diff_scorecard_minus"]["engine_round2"]
    res["decision"] = {"endpoint1_supported": bool(lo > 0.5),
                       "matches_or_beats_round2": bool(d2["diff"] >= 0),
                       "replace_severity_ladder_in_app": bool(lo > 0.5 and d2["diff"] >= 0)}
    RESULT.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    t.to_csv(OUT / "round3_test_cases.csv", index=False, encoding="utf-8-sig")
    print(json.dumps({"primary": {k: e[k] for k in ("rows", "positives", "auc", "auc_ci", "precision_at_k", "brier",
                                                     "brier_base_rate")},
                      "diff": e["auc_diff_scorecard_minus"], "decision": res["decision"]}, indent=1, default=float))


if __name__ == "__main__":
    main()
