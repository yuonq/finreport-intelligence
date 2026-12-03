"""KPI report: Calculation accuracy, alert P/R/F1 vs baselines, latency.
Usage: python -I evaluate.py <datapack_dir> <out_dir>
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import metrics as M  # noqa: E402
import pipeline as P  # noqa: E402
import kpi as KP  # noqa: E402

root, outdir = Path(sys.argv[1]), Path(sys.argv[2])
rd = lambda p: pd.read_csv(p, encoding="utf-8-sig")
lab = rd(root / "reference/scenario_labels.csv")
SEV = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
K = {}

# ---- 1. Calculation accuracy
raw = M.load(root / "data")
m = M.compute(raw)
cmp_, cs = KP.calc_accuracy(m, rd(root / "reference/reference_metrics.csv"))
K["calculation_accuracy_strict_rounding"] = round(cs["match_strict"] / cs["cells"], 4)
K["calculation_accuracy_with_tolerance"] = round(cs["match_tol"] / cs["cells"], 4)
K["calculation_cells_checked"] = cs["cells"]
cmp_.to_csv(outdir / "calc_accuracy_detail.csv", index=False, encoding="utf-8-sig")
v = M.validate(raw)
K["integrity_checks_pass"] = f"{(v.status == 'PASS').sum()}/{len(v)}"

# ---- 2. Pipeline output vs labels (in-sample: thresholds were tuned on these same 18 labels)
out, audit, validation, f, s, comp, total_ms = P.run(root)
K["pipeline_total_ms_60_rows"] = round(total_ms, 1)
K["pipeline_mean_ms_per_company_year"] = round(out.processing_time_ms.mean(), 2)
K["verify_pass"] = f"{(audit.verify_status == 'PASS').sum()}/{len(audit)}"
ae = KP.alert_eval(out, f, lab)
K["labels_n"] = ae["labels_n"]
K["ours"] = ae["ours"]

# ---- 3. Simple baselines for comparison: B-DT, B0, B1
K["baselines"] = ae["baselines"]

# ---- 4. Early warning: first year the system alerts (>= MEDIUM) vs first year labelled HIGH/CRITICAL
ew = []
for cid, d in out.groupby("company_id"):
    flag = d[d.predicted_severity.map(SEV) >= 1].fiscal_year.min()
    lh = lab[(lab.company_id == cid) & (lab.severity.map(SEV) >= 2)].fiscal_year.min()
    ew.append({"company_id": cid, "first_system_alert": None if pd.isna(flag) else int(flag),
               "first_labeled_high": None if pd.isna(lh) else int(lh)})
K["early_warning"] = ew

# ---- 5. QA
qa = rd(outdir / "qa_graded.csv")
K["numerical_qa_accuracy_public30"] = round(qa.correct.mean(), 3)
K["qa_mean_ms_per_question"] = round(qa.processing_time_ms.mean(), 2)
K["evidence_traceability"] = {
    "alerts_with_evidence_fields": f"{out.evidence_fields.notna().sum()}/{len(out)}",
    "evidence_refs_resolvable": None,
}
# check that every file:field in the evidence really exists in the dataset
cols = {M.FILES[k]: set(v.columns) for k, v in raw.items()}
bad, total = 0, 0
for e in out.evidence_fields:
    for chunk in e.split(" || "):
        for part in chunk.split(":", 1)[1].split("|"):
            fl, rest = part.split(":")
            for fd in rest.split("@")[0].split(";"):
                total += 1
                bad += fd not in cols.get(fl, set())
K["evidence_traceability"]["evidence_refs_resolvable"] = f"{total - bad}/{total}"

(outdir / "kpi_report.json").write_text(json.dumps(K, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(K, ensure_ascii=False, indent=1, default=str))
