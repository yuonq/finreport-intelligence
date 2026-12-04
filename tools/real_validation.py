"""Out-of-sample validation on real companies: does the engine flag a company-year before the exchange does?

Data: `datapack_real/` (see tools/build_real_dataset.py). Thresholds are the ones in finreport/signals.py, frozen:
nothing here is tuned on these labels.

Target: `risk_label_12m` = 1 when an eligible exchange notice (warning, control, restricted trading, delisting,
suspension) was announced in the 12 months after the fiscal-year statements were published. The engine sees only
the statements of that fiscal year and earlier, so every alert is made before the outcome.

Peer groups: the engine compares each company with the median of the dataset it is given. Decided before looking at
results: the headline run gives the engine one industry at a time (VSIC level-3 industries with >= 8 companies; the
rest pooled as "other"), the "pooled" run gives it all 279 companies at once.

Reported: precision / recall / F1 / lift at three alert levels (>= MEDIUM, >= HIGH, CRITICAL), ROC AUC of risk_score,
simple baselines on the same rows (net loss, negative CFO, either), 95 % intervals from a company-level bootstrap,
recall by event type, and the same numbers on rows that pass the source's accounting-quality checks.

Usage: python tools/real_validation.py [datapack_real] [outputs]
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

from finreport import pipeline as P
from finreport import signals as S

KEY = ["company_id", "fiscal_year"]
SEV = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
LEVELS = {"medium_plus": 1, "high_plus": 2, "critical": 3}
MIN_GROUP = 8
FILES = ["company_info.csv", "income_statement.csv", "balance_sheet.csv", "cashflow.csv", "financial_notes.csv"]


# ---------------------------------------------------------------- running the engine
def _run(root: Path, th: dict | None = None) -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        out, audit, _val, f, *_ = P.run(root, th)
    cols = KEY + ["predicted_severity", "predicted_primary_scenario", "risk_score", "alert_tags", "alert_reason_en"]
    out = out[cols].merge(audit[KEY + ["data_quality"]], on=KEY)
    return out.merge(f[KEY + ["net_income_vnd_mn", "cfo_vnd_mn"]], on=KEY)


def peer_groups(company: pd.DataFrame, min_group: int = MIN_GROUP) -> pd.Series:
    return S.peer_groups(company, min_group)


def run_engine(dp: Path, mode: str, th: dict | None = None) -> pd.DataFrame:
    if mode == "pooled":
        return _run(dp, th).assign(peer_group="all")
    company = pd.read_csv(dp / "data" / "company_info.csv", encoding="utf-8-sig")
    company["peer_group"] = peer_groups(company)
    frames = {f: pd.read_csv(dp / "data" / f, encoding="utf-8-sig") for f in FILES}
    parts = []
    with tempfile.TemporaryDirectory(prefix="finreport_real_") as tmp:
        for i, (grp, ids) in enumerate(company.groupby("peer_group").company_id):
            d = Path(tmp) / f"g{i:02d}" / "data"
            d.mkdir(parents=True)
            for f, df in frames.items():
                df[df.company_id.isin(ids)].to_csv(d / f, index=False, encoding="utf-8-sig")
            parts.append(_run(d.parent, th).assign(peer_group=grp))
            shutil.rmtree(d.parent)
    return pd.concat(parts, ignore_index=True)


# ---------------------------------------------------------------- scoring
def prf(pred: np.ndarray, y: np.ndarray) -> dict:
    pred, y = np.asarray(pred, bool), np.asarray(y, bool)
    tp, fp, fn = int((pred & y).sum()), int((pred & ~y).sum()), int((~pred & y).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    base = y.mean() if len(y) else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "flagged_share": round(float(pred.mean()), 3),
            "precision": round(p, 3), "recall": round(r, 3),
            "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0,
            "lift": round(p / base, 2) if base else None}


def auc(score: np.ndarray, y: np.ndarray) -> float | None:
    """ROC AUC via the rank-sum (Mann-Whitney) formula; ties get average ranks."""
    y = np.asarray(y, bool)
    n1, n0 = int(y.sum()), int((~y).sum())
    if not n1 or not n0:
        return None
    ranks = pd.Series(score).rank(method="average").to_numpy()
    return round(float((ranks[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)), 3)


def predictors(df: pd.DataFrame) -> dict[str, np.ndarray]:
    lvl = df.predicted_severity.map(SEV).to_numpy()
    pred = {f"engine_{k}": lvl >= v for k, v in LEVELS.items()}
    pred["baseline_net_loss"] = (df.net_income_vnd_mn < 0).to_numpy()
    pred["baseline_cfo_negative"] = (df.cfo_vnd_mn < 0).to_numpy()
    pred["baseline_loss_or_cfo_negative"] = pred["baseline_net_loss"] | pred["baseline_cfo_negative"]
    return pred


def score_block(df: pd.DataFrame) -> dict:
    y = df.risk_label_12m.to_numpy().astype(bool)
    res = {"rows": int(len(df)), "positives": int(y.sum()), "base_rate": round(float(y.mean()), 3),
           "auc_risk_score": auc(df.risk_score.to_numpy(), y)}
    res.update({k: prf(v, y) for k, v in predictors(df).items()})
    # ranking view: the 10 % of company-years with the highest risk_score (what a reviewer would read first)
    top = df.risk_score.rank(method="first", ascending=False).to_numpy() <= max(1, round(0.10 * len(df)))
    res["engine_top_decile_risk_score"] = prf(top, y)
    return res


def bootstrap(df: pd.DataFrame, reps: int = 1000, seed: int = 20261204) -> dict:
    """95 % intervals, resampling companies (all of a company's years together) to respect clustering."""
    rng = np.random.default_rng(seed)
    groups = {c: g for c, g in df.groupby("company_id")}
    ids = np.array(list(groups))
    keys = ["engine_medium_plus", "engine_high_plus", "engine_critical", "baseline_loss_or_cfo_negative"]
    acc = {f"{k}_{m}": [] for k in keys for m in ("precision", "recall")}
    acc["auc_risk_score"] = []
    for _ in range(reps):
        s = pd.concat([groups[c] for c in rng.choice(ids, len(ids), replace=True)], ignore_index=True)
        y = s.risk_label_12m.to_numpy().astype(bool)
        pr = predictors(s)
        for k in keys:
            m = prf(pr[k], y)
            acc[f"{k}_precision"].append(m["precision"])
            acc[f"{k}_recall"].append(m["recall"])
        a = auc(s.risk_score.to_numpy(), y)
        if a is not None:
            acc["auc_risk_score"].append(a)
    return {k: [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]
            for k, v in acc.items() if v}


def by_event_type(df: pd.DataFrame) -> dict:
    pos = df[df.risk_label_12m == 1]
    out = {}
    for t, g in pos.groupby(pos.event_type.fillna("UNKNOWN")):
        lvl = g.predicted_severity.map(SEV)
        out[t] = {"positives": int(len(g)), "recall_medium_plus": round(float((lvl >= 1).mean()), 3),
                  "recall_high_plus": round(float((lvl >= 2).mean()), 3)}
    return out


def evaluate(dp: Path, mode: str, th: dict | None = None) -> tuple[dict, pd.DataFrame]:
    out = run_engine(dp, mode, th)
    ref = dp / "reference"
    lab = pd.read_csv(ref / "risk_labels.csv", encoding="utf-8-sig")
    events = pd.read_csv(ref / "risk_events.csv", encoding="utf-8-sig")
    aq = pd.read_csv(ref / "accounting_quality.csv", encoding="utf-8-sig")
    df = out.merge(lab, on=KEY, how="inner").merge(aq, on=KEY, how="left")
    df = df.merge(events[["event_id", "event_type", "announcement_date", "title", "source_url"]],
                  left_on="first_event_id", right_on="event_id", how="left").drop(columns="event_id")
    res = {"all": score_block(df),
           "accounting_quality_pass": score_block(df[df.accounting_quality_status == "PASS"]),
           "by_year": {int(y): score_block(g) for y, g in df.groupby("fiscal_year")},
           "by_event_type": by_event_type(df),
           "bootstrap_95ci": bootstrap(df),
           "severity_counts": df.predicted_severity.value_counts().to_dict(),
           "positive_rate_by_severity": {s: round(float(g.risk_label_12m.mean()), 3)
                                         for s, g in df.groupby("predicted_severity")}}
    return res, df


def main() -> None:
    dp = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "datapack_real"
    outdir = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "outputs"
    t0 = time.perf_counter()
    res = {}
    res["industry"], cases = evaluate(dp, "industry")
    res["pooled"], _ = evaluate(dp, "pooled")
    # re-calibrated profile for listed Vietnamese companies (signals.TH_VN, fitted on fiscal 2023-2024 by
    # tools/real_calibration.py): reported on all years here; the honest train/test numbers are in real_calibration.json
    res["vn_profile"], vn = evaluate(dp, "industry", S.TH_VN)
    cases = cases.merge(vn[KEY + ["predicted_severity", "predicted_primary_scenario", "risk_score"]].rename(
        columns=lambda c: c if c in KEY else f"vn_{c}"), on=KEY)
    build = json.loads((dp / "metadata" / "build_report.json").read_text(encoding="utf-8"))
    report = {"dataset": {"companies": build["companies_kept"], "company_years": build["company_years"],
                          "source": build["source"]},
              "method": "thresholds frozen (finreport/signals.py); label = eligible exchange notice within 12 months "
                        "after the statements were published; headline peer groups = one industry at a time "
                        f"(>= {MIN_GROUP} companies, rest pooled); company-level bootstrap, 1000 reps",
              "vn_profile_thresholds": {k: S.TH_VN[k] for k in ("icr", "debt_mat", "high_da", "risk_high",
                                                                 "accum_loss", "level_rules")},
              "seconds": None, **res}
    report["seconds"] = round(time.perf_counter() - t0, 1)
    (outdir / "real_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    keep = KEY + ["peer_group", "risk_label_12m", "event_type", "announcement_date", "title", "source_url",
                  "predicted_severity", "predicted_primary_scenario", "risk_score", "alert_tags",
                  "vn_predicted_severity", "vn_predicted_primary_scenario", "vn_risk_score",
                  "accounting_quality_status", "alert_reason_en"]
    cases[keep].sort_values(KEY).to_csv(outdir / "real_validation_cases.csv", index=False, encoding="utf-8-sig")

    for mode in ("industry", "pooled", "vn_profile"):
        a = res[mode]["all"]
        print(f"[{mode}] rows {a['rows']} positives {a['positives']} base {a['base_rate']} AUC {a['auc_risk_score']}")
        for k in [*(f"engine_{x}" for x in LEVELS), "engine_top_decile_risk_score", "baseline_net_loss", "baseline_cfo_negative",
                  "baseline_loss_or_cfo_negative"]:
            m = a[k]
            print(f"  {k:32s} flagged {m['flagged_share']:.2f}  P {m['precision']:.3f}  R {m['recall']:.3f}  "
                  f"F1 {m['f1']:.3f}  lift {m['lift']}")
    print(f"written to {outdir / 'real_validation.json'} ({report['seconds']} s)")


if __name__ == "__main__":
    main()
