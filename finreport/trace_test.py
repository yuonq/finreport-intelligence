"""Measure Evidence Traceability at cell level, matching the promise "traceable to file - field - company - year".

(1) Alerts: split the evidence_fields of the 60 rows into cells (company_id × file × field × year) and check that
    each cell exists in the dataset and holds a value; (2) numbers in the commentary: the number-guard result in
    audit_trail; (3) Numerical QA: source file and field exist; for direct look-ups the answer equals the source cell.
Usage: python -I trace_test.py <datapack_dir> <out_dir>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import metrics as M  # noqa: E402

root, outdir = Path(sys.argv[1]), Path(sys.argv[2])
raw = M.load(root / "data")
by_file = {M.FILES[k]: v.set_index(["company_id", "fiscal_year"]) for k, v in raw.items() if k != "company"}
sub = pd.read_csv(outdir / "alerts_output.csv", encoding="utf-8-sig")
aud = pd.read_csv(outdir / "audit_trail.csv", encoding="utf-8-sig")
qa = pd.read_csv(outdir / "qa_answers.csv", encoding="utf-8-sig")

rows, cells, bad = 0, 0, []
for _, r in sub.iterrows():
    ev = r.evidence_fields if isinstance(r.evidence_fields, str) else ""
    rows += bool(ev)
    for chunk in filter(None, ev.split(" || ")):
        cid, rest = chunk.split(":", 1)
        for part in rest.split("|"):
            fl, spec = part.split(":", 1)
            fields, yrs = spec.split("@")
            y0, y1 = (int(x) for x in (yrs.split("-") if "-" in yrs else (yrs, yrs)))
            for fd in fields.split(";"):
                for y in range(y0, y1 + 1):
                    cells += 1
                    t = by_file.get(fl)
                    ok = (t is not None and fd in t.columns and (cid, y) in t.index and pd.notna(t.at[(cid, y), fd])
                          and cid == r.company_id and y <= r.fiscal_year)
                    if not ok:
                        bad.append(f"{r.company_id}-{r.fiscal_year}:{fl}:{fd}@{y}")

# QA: file/field exist; direct look-ups match the source cell
qa_ok, lookups, lookup_ok = 0, 0, 0
pat = re.compile(r"Tra cứu trực tiếp ([\w.]+):(C\d+):(\d{4}):(\w+) = (-?\d+(?:\.\d+)?)")
for _, q in qa.iterrows():
    files = str(q.evidence_source_files).split(";")
    flds = str(q.evidence_source_fields).split(";")
    cols = set().union(*[set(by_file[f.strip()].columns) for f in files if f.strip() in by_file]) if files else set()
    qa_ok += all(f.strip() in by_file for f in files) and all(fd.strip() in cols for fd in flds)
    m = pat.search(str(q.explanation))
    if m:
        lookups += 1
        fl, cid, y, fd, val = m.groups()
        src = by_file[fl].at[(cid, int(y)), fd]
        lookup_ok += abs(float(q.answer) - float(src)) < 1e-9 and abs(float(val) - float(src)) < 1e-9

res = {
    "alert_rows_with_evidence": f"{rows}/{len(sub)}",
    "evidence_cells_resolvable": f"{cells - len(bad)}/{cells}",
    "evidence_cells_failed": bad[:20],
    "alert_numbers_bound_by_guard": f"{int(aud.guard_numbers_checked.sum()) if (aud.guard_status == 'PASS').all() else 'xem audit'}"
                                    f"/{int(aud.guard_numbers_checked.sum())}",
    "qa_rows_with_resolvable_source": f"{qa_ok}/{len(qa)}",
    "qa_direct_lookups_equal_source_cell": f"{lookup_ok}/{lookups}",
}
kp = outdir / "kpi_report.json"
kpi = json.loads(kp.read_text(encoding="utf-8")) if kp.exists() else {}
kpi["traceability_cell_level"] = res
kp.write_text(json.dumps(kpi, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
