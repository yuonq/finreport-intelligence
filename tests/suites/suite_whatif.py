"""Kiểm tra công thức what-if của giao diện Streamlit (app/core.whatif) với phép tính độc lập từ CSV gốc.

Mỗi company-year thử 3 mục tiêu: trung vị ngành, giữ nguyên, và giảm 20% so với hiện tại.
Usage: python tests/suites/suite_whatif.py <DataPack> [out.json]
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
import core as C  # noqa: E402

dp = Path(sys.argv[1])
res = C.run_all(dp)
rd = lambda f: pd.read_csv(dp / "data" / f, encoding="utf-8-sig").set_index(["company_id", "fiscal_year"])
IS, BS, CF = rd("income_statement.csv"), rd("balance_sheet.csv"), rd("cashflow.csv")

n = ok = keep_ok = 0
fails = []
for _, r in res["full"].iterrows():
    k = (r.company_id, int(r.fiscal_year))
    rev, cogs = IS.at[k, "revenue_vnd_mn"], IS.at[k, "cost_of_goods_sold_vnd_mn"]
    ar, inv = BS.at[k, "accounts_receivable_vnd_mn"], BS.at[k, "inventory_vnd_mn"]
    fcf = CF.at[k, "net_cash_from_operating_activities_vnd_mn"] + CF.at[k, "capital_expenditure_vnd_mn"]
    dso0, dio0 = ar / rev * 365, inv / cogs * 365
    for dso_t, dio_t, tag in [(r.dso_end_days_peer_med, r.dio_end_days_peer_med, "median"), (dso0, dio0, "keep"),
                              (dso0 * 0.8, dio0 * 0.8, "minus20")]:
        n += 1
        expect = fcf + (ar - dso_t * rev / 365) + (inv - dio_t * cogs / 365)
        got = C.whatif(r, dso_t, dio_t)["fcf1"]
        good = abs(got - expect) < 1e-6
        ok += good
        if tag == "keep":
            keep_ok += abs(got - fcf) < 1e-6
        if not good:
            fails.append(f"{k} {tag}: {got} vs {expect}")
out = {"whatif_cases": f"{ok}/{n}", "keep_returns_original_fcf": f"{keep_ok}/{len(res['full'])}", "fails": fails[:10]}
print(json.dumps(out, ensure_ascii=False, indent=1))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
sys.exit(0 if ok == n else 1)
