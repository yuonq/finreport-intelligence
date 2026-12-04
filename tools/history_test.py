"""Run the pre-registered out-of-sample test (docs/preregistration-history.md) on datapack_history/.

Engine: pipeline.run(datapack_history, signals.TH_VN), exactly as the app runs it (round-1 profile signals.TH for
reference). Scored on fiscal 2018-2021 company-years with endpoints and intervals as registered:

1. AUC of the risk score, all rows;
2. AUC of the risk score among profitable rows (net income >= 0), the claimed value beyond the net-loss rule;
3. precision / recall / F1 of CRITICAL against the net-loss rule, plus the F1 difference.

Secondary: >= HIGH, top decile, 24-month label, by fiscal year, by exchange.

Usage: python tools/history_test.py [datapack_history] [outputs/history_test.json]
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

from finreport import pipeline as P
import real_validation as RV  # noqa: E402
from finreport import signals as S

REPS, SEED = 1000, 20261204


def engine(dp: Path, th: dict) -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        out = P.run(dp, th)[0]
    return out


def scored(dp: Path, th: dict) -> pd.DataFrame:
    out = engine(dp, th)
    lab = pd.read_csv(dp / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    inc = pd.read_csv(dp / "data" / "income_statement.csv", encoding="utf-8-sig")
    cf = pd.read_csv(dp / "data" / "cashflow.csv", encoding="utf-8-sig")
    co = pd.read_csv(dp / "data" / "company_info.csv", encoding="utf-8-sig")
    keep = ["company_id", "fiscal_year", "predicted_severity", "risk_score"]
    df = out[[c for c in keep if c in out.columns]].merge(lab, on=RV.KEY)
    df = df.merge(inc[RV.KEY + ["net_income_vnd_mn"]], on=RV.KEY).merge(
        cf[RV.KEY + ["net_cash_from_operating_activities_vnd_mn"]].rename(
            columns={"net_cash_from_operating_activities_vnd_mn": "cfo_vnd_mn"}), on=RV.KEY)
    return df.merge(co[["company_id", "listing_status_simulated"]], on="company_id", how="left")


def endpoints(df: pd.DataFrame, label: str = "risk_label_12m") -> dict:
    y = df[label].to_numpy().astype(bool)
    prof = df.net_income_vnd_mn.to_numpy() >= 0
    crit = df.predicted_severity.eq("CRITICAL").to_numpy()
    high = df.predicted_severity.map(RV.SEV).to_numpy() >= 2
    loss = df.net_income_vnd_mn.to_numpy() < 0
    top = df.risk_score.rank(method="first", ascending=False).to_numpy() <= max(1, round(0.10 * len(df)))
    c, nl = RV.prf(crit, y), RV.prf(loss, y)
    return {"rows": int(len(df)), "positives": int(y.sum()), "base_rate": round(float(y.mean()), 3),
            "auc_all": RV.auc(df.risk_score.to_numpy(), y),
            "auc_profitable": RV.auc(df.risk_score.to_numpy()[prof], y[prof]),
            "profitable_rows": int(prof.sum()), "profitable_positives": int(y[prof].sum()),
            "critical": c, "net_loss": nl, "f1_critical_minus_net_loss": round(c["f1"] - nl["f1"], 3),
            "high_plus": RV.prf(high, y), "top_decile": RV.prf(top, y),
            "loss_or_cfo_negative": RV.prf(loss | (df.cfo_vnd_mn.to_numpy() < 0), y)}


def intervals(df: pd.DataFrame, label: str = "risk_label_12m") -> dict:
    rng = np.random.default_rng(SEED)
    groups = {c: g for c, g in df.groupby("company_id")}
    ids = np.array(list(groups))
    acc = {k: [] for k in ("auc_all", "auc_profitable", "critical_precision", "critical_recall", "critical_f1",
                           "net_loss_f1", "f1_critical_minus_net_loss")}
    for _ in range(REPS):
        s = pd.concat([groups[c] for c in rng.choice(ids, len(ids), replace=True)], ignore_index=True)
        e = endpoints(s, label)
        for k in ("auc_all", "auc_profitable", "f1_critical_minus_net_loss"):
            if e[k] is not None:
                acc[k].append(e[k])
        acc["critical_precision"].append(e["critical"]["precision"])
        acc["critical_recall"].append(e["critical"]["recall"])
        acc["critical_f1"].append(e["critical"]["f1"])
        acc["net_loss_f1"].append(e["net_loss"]["f1"])
    return {k: [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]
            for k, v in acc.items() if v}


def main() -> None:
    dp = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "datapack_history"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "outputs" / "history_test.json"
    res = {"registration": "docs/preregistration-history.md", "profiles": {}}
    cases = None
    for name, th in (("TH_VN", S.TH_VN), ("TH_round1", S.TH)):
        df = scored(dp, th)
        r = {"primary_12m": endpoints(df), "intervals_12m": intervals(df),
             "secondary": {"label_24m": endpoints(df, "risk_label_24m"),
                           "by_year": {int(y): endpoints(g) for y, g in df.groupby("fiscal_year")},
                           "by_exchange": {str(x): endpoints(g) for x, g in df.groupby("listing_status_simulated")
                                           if g.risk_label_12m.sum() >= 5}}}
        if name == "TH_VN":
            r["intervals_24m"] = intervals(df, "risk_label_24m")
            cases = df
        lo = r["intervals_12m"].get("auc_profitable", [None])[0]
        r["decision_endpoint_2"] = "SUPPORTED" if lo is not None and lo > 0.5 else "NOT SUPPORTED"
        res["profiles"][name] = r
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    cases.to_csv(dest.with_name("history_test_cases.csv"), index=False, encoding="utf-8-sig")
    for name, r in res["profiles"].items():
        p, ci = r["primary_12m"], r["intervals_12m"]
        print(f"== {name}: n={p['rows']} pos={p['positives']} base {p['base_rate']}")
        print(f"  1. AUC all {p['auc_all']} {ci.get('auc_all')}")
        print(f"  2. AUC profitable {p['auc_profitable']} {ci.get('auc_profitable')} "
              f"({p['profitable_positives']}/{p['profitable_rows']}) -> {r['decision_endpoint_2']}")
        print(f"  3. CRITICAL P {p['critical']['precision']} R {p['critical']['recall']} F1 {p['critical']['f1']} "
              f"flags {p['critical']['flagged_share']} | net loss P {p['net_loss']['precision']} R "
              f"{p['net_loss']['recall']} F1 {p['net_loss']['f1']} | dF1 {p['f1_critical_minus_net_loss']} "
              f"{ci.get('f1_critical_minus_net_loss')}")
    print(f"written to {dest}")


if __name__ == "__main__":
    main()
