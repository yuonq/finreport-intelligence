"""Out-of-sample check: run the engine, with its thresholds frozen, on freshly generated datasets it has never seen.

Why: the bundled dataset and its 18 labels were used to design and tune the rules, so the in-sample score (1.00) is an
upper bound. Changing only the generator seed would not help, because the 12 company profiles in
tools/generate_datapack.py are written by hand and the seed only adds small noise. This study instead builds *new*
profiles for every run:

- 12 companies drawn at random (with replacement) from the 12 scenario archetypes, so the peer group and therefore the
  industry median differ from run to run (at least 3 healthy archetypes per run, so the median stays meaningful);
- base levels (gross margin, DSO, DIO, DPO, borrowings) shifted by a random factor;
- every year-on-year deviation from the base year scaled by a random intensity k in [0.6, 1.4];
- revenue scale and growth jittered.

Statements are then built by the same closed-form simulator (balance sheet balances to the million, cash ties out).

Labels are set by a rule fixed *before* looking at engine output: each archetype keeps its labelled years, scenario and
severity, except that when k < 0.8 a risk label is downgraded one level (CRITICAL to HIGH, HIGH to MEDIUM). This rule is
debatable for severity, so the headline metric is alert detection (level >= MEDIUM vs LOW) and high-risk recall.

Usage: python tools/holdout_study.py [runs=20] [out=outputs/holdout.json]
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "finreport")]

import generate_datapack as GD  # noqa: E402
import kpi as KP  # noqa: E402
import pipeline as P  # noqa: E402

HEALTHY = {"NORMAL_STABLE", "STRONG_PERFORMANCE", "OPERATIONAL_IMPROVEMENT"}
DOWN = {"CRITICAL": "HIGH", "HIGH": "MEDIUM", "MEDIUM": "MEDIUM", "LOW": "LOW"}
BASE_SEED = 7_000_000          # far from the bundled dataset's seed (20261201)


def _archetype(co) -> str:
    return next(lab[2] for lab in GD.LABELS if lab[0] == co.cid)


def _path(xs, level, k, lo=0.0):
    """New yearly path: shifted base level plus the template's deviation from its base year, scaled by k."""
    x0 = xs[0]
    return [max(lo, level * x0 + k * (x - x0)) for x in xs]


def random_company(tpl, new_id: str, rng: np.random.Generator):
    k = float(rng.uniform(0.6, 1.4))
    u = lambda a, b: float(rng.uniform(a, b))  # noqa: E731
    co = replace(
        tpl, cid=new_id, name=f"Holdout Company {new_id[1:]} JSC", ticker=f"H{new_id[1:]}",
        rev0=tpl.rev0 * u(0.6, 1.5),
        g=[g + rng.normal(0, 0.01) for g in tpl.g],
        gm=_path(tpl.gm, u(0.9, 1.1), k, lo=0.05),
        dso=_path(tpl.dso, u(0.85, 1.15), k, lo=10), dio=_path(tpl.dio, u(0.85, 1.15), k, lo=10),
        dpo=_path(tpl.dpo, u(0.85, 1.15), k, lo=10),
        st_debt=_path(tpl.st_debt, u(0.8, 1.2), k, lo=0.0), lt_debt=_path(tpl.lt_debt, u(0.8, 1.2), k, lo=0.0),
        rate=_path(tpl.rate, 1.0, k, lo=0.03), capex=_path(tpl.capex, 1.0, k, lo=0.01),
        debt_mat=_path(tpl.debt_mat, 1.0, k, lo=10.0),
    )
    labels = []
    for cid, y, scen, tags, sev, health in GD.LABELS:
        if cid == tpl.cid:
            sev2 = DOWN[sev] if (k < 0.8 and scen not in HEALTHY and scen != "FINANCIAL_RECOVERY") else sev
            labels.append((new_id, y, scen, tags, sev2, health))
    return co, labels, k


def build_run(seed: int):
    rng = np.random.default_rng(seed)
    tpls = GD.COMPANIES
    while True:
        pick = [tpls[i] for i in rng.integers(0, len(tpls), 12)]
        if sum(_archetype(t) in HEALTHY for t in pick) >= 3:
            break
    cos, labels, ks = [], [], []
    for j, t in enumerate(pick, start=1):
        co, lab, k = random_company(t, f"C{j:03d}", rng)
        cos.append(co)
        labels += lab
        ks.append(k)
    return cos, labels, ks


def write_dataset(dest: Path, cos, labels, seed: int) -> None:
    saved = GD.COMPANIES, GD.LABELS, GD.DEST, GD.SEED
    try:
        GD.COMPANIES, GD.LABELS, GD.DEST, GD.SEED = cos, labels, dest, seed
        with contextlib.redirect_stdout(io.StringIO()):
            GD.main()
    finally:
        GD.COMPANIES, GD.LABELS, GD.DEST, GD.SEED = saved


def evaluate(root: Path, labels) -> dict:
    out, _audit, _val, f, *_ = P.run(root)
    lab = pd.DataFrame(labels, columns=["company_id", "fiscal_year", "primary_scenario", "alert_tags", "severity",
                                        "overall_health"])
    return KP.alert_eval(out, f, lab)


def _sum(rows, key):
    return sum(r[key] for r in rows)


def _prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return round(p, 3), round(r, 3), round(2 * p * r / (p + r), 3) if p + r else 0.0


def study(runs: int = 20) -> dict:
    t0 = time.perf_counter()
    per_run, ours, base, scen_ok, sev_ok, n_lab = [], [], {}, 0, 0, 0
    missed = []
    with tempfile.TemporaryDirectory(prefix="finreport_holdout_") as tmp:
        for i in range(runs):
            seed = BASE_SEED + i
            cos, labels, ks = build_run(seed)
            root = Path(tmp) / f"run{i:02d}"
            write_dataset(root, cos, labels, seed)
            ev = evaluate(root, labels)
            o = ev["ours"]["alert_detection"]
            ours.append(o)
            for name, b in ev["baselines"].items():
                base.setdefault(name, []).append(b)
            cmp_ = ev["compare"]
            scen_ok += int((cmp_.predicted_primary_scenario == cmp_.primary_scenario).sum())
            sev_ok += int((cmp_.predicted_severity == cmp_.severity).sum())
            n_lab += len(cmp_)
            for r in cmp_.itertuples():
                if KP.SEV[r.severity] >= 1 and KP.SEV[r.predicted_severity] < 1:
                    missed.append(f"run{i:02d} {r.primary_scenario} {r.fiscal_year} labelled {r.severity}")
            per_run.append({"seed": seed, "labels": len(cmp_), "f1": o["f1"], "hc": f"{o['hc_hit']}/{o['hc_total']}",
                            "k_range": [round(min(ks), 2), round(max(ks), 2)]})
    p, r, f1 = _prf(_sum(ours, "tp"), _sum(ours, "fp"), _sum(ours, "fn"))
    res = {
        "runs": runs, "labels": n_lab, "seconds": round(time.perf_counter() - t0, 1),
        "ours": {"precision": p, "recall": r, "f1": f1,
                 "hc_hit": _sum(ours, "hc_hit"), "hc_total": _sum(ours, "hc_total"),
                 "high_critical_recall": round(_sum(ours, "hc_hit") / _sum(ours, "hc_total"), 3),
                 "scenario_accuracy": round(scen_ok / n_lab, 3), "severity_exact": round(sev_ok / n_lab, 3)},
        "baselines": {},
        "missed_alerts": missed,
        "per_run": per_run,
        "method": "thresholds frozen; random profiles from 12 archetypes; level shift and intensity k in [0.6, 1.4]; "
                  "risk labels downgraded one level when k < 0.8",
    }
    for name, rows in base.items():
        bp, br, bf = _prf(_sum(rows, "tp"), _sum(rows, "fp"), _sum(rows, "fn"))
        res["baselines"][name] = {"precision": bp, "recall": br, "f1": bf,
                                  "high_critical_recall": round(_sum(rows, "hc_hit") / _sum(rows, "hc_total"), 3)}
    return res


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "outputs" / "holdout.json"
    res = study(runs)
    dest.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    o = res["ours"]
    print(f"{runs} runs, {res['labels']} labels, {res['seconds']} s")
    print(f"engine   P/R/F1 {o['precision']}/{o['recall']}/{o['f1']}  high-risk {o['hc_hit']}/{o['hc_total']}  "
          f"scenario {o['scenario_accuracy']}  exact severity {o['severity_exact']}")
    for name, b in res["baselines"].items():
        print(f"{name:32s} P/R/F1 {b['precision']}/{b['recall']}/{b['f1']}  high-risk recall {b['high_critical_recall']}")
    print(f"missed alerts: {len(res['missed_alerts'])}")
    for m in res["missed_alerts"][:15]:
        print("  ", m)
    print(f"written to {dest}")


if __name__ == "__main__":
    main()
