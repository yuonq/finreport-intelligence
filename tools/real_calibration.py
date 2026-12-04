"""Re-calibrate the engine for listed Vietnamese companies with a time split, then score it on years it never saw.

Protocol (fixed before any test-year result was looked at):
- Profile = signals.TH + level rules (net loss, two losses in a row, negative equity, optionally accumulated losses)
  that a "positive" scenario can no longer switch off, + four re-calibrated thresholds.
- Grid: icr (interest coverage, also used for HIGH) {1, 1.5, 2, 3, 4} × debt_mat (% of debt due within 12 months)
  {40, 60, 80, off} × high_da (D/A, %) {35, 45, 55} × risk_high {0.35, 0.50, 0.65} × accumulated-loss rule {on, off}
  = 360 profiles. Every other threshold keeps its synthetic-data value.
- Objective: F1 of "severity >= HIGH" on the training years; ties go to the profile that flags fewer company-years.
- Splits (forward in time only): fit on fiscal 2023, test on 2024; fit on 2023-2024, test on 2025. The 2023-2024 fit
  is the one written into signals.TH_VN.
- Fiscal 2025 outcomes are right-censored: the source snapshot (Nov 2026) covers only part of the 12-month window
  that starts when the 2025 statements are published, so 2025 has fewer positives (12) and its precision is a
  lower bound.

Peer groups as in tools/real_validation.py (one industry at a time). Features and risk components do not depend on
the thresholds searched here, so they are computed once per industry and only signals and the scenario layer are
re-run for each profile.

Usage: python tools/real_calibration.py [datapack_real] [outputs/real_calibration.json]
"""
from __future__ import annotations

import itertools
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

from finreport import metrics as M
import real_validation as RV  # noqa: E402
from finreport import signals as S

GRID = {"icr": [1.0, 1.5, 2.0, 3.0, 4.0], "debt_mat": [40.0, 60.0, 80.0, 101.0], "high_da": [35.0, 45.0, 55.0],
        "risk_high": [0.35, 0.50, 0.65], "accum_loss": [True, False]}
SPLITS = [("fit 2023 -> test 2024", [2023], [2024]), ("fit 2023-2024 -> test 2025", [2023, 2024], [2025])]


def prepare(dp: Path) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """Per industry group: (features, risk components), computed once."""
    raw = M.load(dp / "data")
    company = raw["company"].assign(peer_group=lambda d: RV.peer_groups(d))
    out = []
    for _, ids in company.groupby("peer_group").company_id:
        sub = {k: (v[v.company_id.isin(ids)] if "company_id" in v else v) for k, v in raw.items()}
        f = S.features(M.compute(sub))
        out.append((f, S.component_scores(f)))
    return out


def classify_all(groups, th: dict) -> pd.DataFrame:
    parts = []
    for f, comp in groups:
        s = S.detect(f, th)
        cl = S.classify(f, s, S.risk_score(comp), th)
        parts.append(pd.concat([f[["company_id", "fiscal_year", "net_income_vnd_mn", "cfo_vnd_mn"]],
                                cl[["severity", "scenario", "risk_score", "level_flags"]]], axis=1))
    return pd.concat(parts, ignore_index=True).rename(columns={"severity": "predicted_severity",
                                                                "scenario": "predicted_primary_scenario"})


def scored(groups, th: dict, labels: pd.DataFrame) -> pd.DataFrame:
    return classify_all(groups, th).merge(labels, on=RV.KEY, how="inner")


def f1_high(df: pd.DataFrame) -> tuple[float, float]:
    pred = df.predicted_severity.map(RV.SEV).to_numpy() >= 2
    m = RV.prf(pred, df.risk_label_12m.to_numpy().astype(bool))
    return m["f1"], m["flagged_share"]


def fit(groups, labels: pd.DataFrame, years: list[int]) -> tuple[dict, list]:
    lab = labels[labels.fiscal_year.isin(years)]
    rows = []
    keys = list(GRID)
    for combo in itertools.product(*GRID.values()):
        params = dict(zip(keys, combo))
        th = {**S.TH, "level_rules": True, **params}
        f1, flagged = f1_high(scored(groups, th, lab))
        rows.append({**params, "train_f1": f1, "train_flagged": flagged})
    rows.sort(key=lambda r: (-r["train_f1"], r["train_flagged"]))
    best = {k: rows[0][k] for k in keys}
    return best, rows[:10]


def beyond_net_loss(df: pd.DataFrame) -> dict:
    """Value added over the net-loss rule: performance on company-years that made a profit."""
    prof = df[df.net_income_vnd_mn >= 0]
    y = prof.risk_label_12m.to_numpy().astype(bool)
    pred = prof.predicted_severity.map(RV.SEV).to_numpy() >= 2
    return {"rows": int(len(prof)), "positives": int(y.sum()), "base_rate": round(float(y.mean()), 3),
            "engine_high_plus": RV.prf(pred, y), "auc_risk_score": RV.auc(prof.risk_score.to_numpy(), y)}


def block(df: pd.DataFrame) -> dict:
    res = RV.score_block(df)
    res["beyond_net_loss"] = beyond_net_loss(df)
    return res


def main() -> None:
    dp = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "datapack_real"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "outputs" / "real_calibration.json"
    t0 = time.perf_counter()
    labels = pd.read_csv(dp / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    groups = prepare(dp)
    profiles = {"frozen_TH": S.TH, "TH_plus_level_rules": {**S.TH, "level_rules": True, "accum_loss": True}}
    res = {"method": __doc__.split("Usage:")[0].strip(), "grid": GRID, "splits": {}}
    for name, train, test in SPLITS:
        best, top = fit(groups, labels, train)
        th_fit = {**S.TH, "level_rules": True, **best}
        test_lab = labels[labels.fiscal_year.isin(test)]
        train_lab = labels[labels.fiscal_year.isin(train)]
        sp = {"train_years": train, "test_years": test, "chosen": best, "top10_on_train": top,
              "test": {p: block(scored(groups, th, test_lab)) for p, th in profiles.items()},
              "train": {p: block(scored(groups, th, train_lab)) for p, th in profiles.items()}}
        sp["test"]["calibrated"] = block(scored(groups, th_fit, test_lab))
        sp["train"]["calibrated"] = block(scored(groups, th_fit, train_lab))
        res["splits"][name] = sp
    res["seconds"] = round(time.perf_counter() - t0, 1)
    dest.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")

    for name, sp in res["splits"].items():
        print(f"== {name}: chosen {sp['chosen']}")
        for part in ("train", "test"):
            for p, b in sp[part].items():
                h, c, nl = b["engine_high_plus"], b["engine_critical"], b["baseline_net_loss"]
                bn = b["beyond_net_loss"]["engine_high_plus"]
                print(f"  {part:5s} {p:20s} n={b['rows']} pos={b['positives']} AUC {b['auc_risk_score']}  "
                      f">=HIGH fl {h['flagged_share']:.2f} P {h['precision']:.3f} R {h['recall']:.3f} F1 {h['f1']:.3f} | "
                      f"CRIT P {c['precision']:.3f} R {c['recall']:.3f} | net loss P {nl['precision']:.3f} R {nl['recall']:.3f} "
                      f"F1 {nl['f1']:.3f} | profitable rows: P {bn['precision']:.3f} R {bn['recall']:.3f} "
                      f"(base {b['beyond_net_loss']['base_rate']})")
    print(f"written to {dest} ({res['seconds']} s)")


if __name__ == "__main__":
    main()
