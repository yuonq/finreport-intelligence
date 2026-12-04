"""Round 4 (new companies): dataset layout, label timing, the bundled scorecard scores, and the registered result."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
UNI = ROOT / "datapack_universe"
REAL = ROOT / "datapack_real"

from finreport import metrics as M  # noqa: E402
import round4 as R4  # noqa: E402

needs_uni = pytest.mark.skipif(not (UNI / "reference" / "risk_labels.csv").exists(), reason="datapack_universe not built")


def test_company_info_matches_real_template() -> None:
    u = pd.DataFrame({"company_id": ["AAA", "BBB"], "company_name": ["A", "B"], "industry": ["X", "Y"],
                      "icb3_name": ["x", None], "status": ["listed", "delisted"], "floor": ["UPCOM", "HNX"]})
    c = R4.company_info(u)
    want = list(pd.read_csv(REAL / "data" / "company_info.csv", nrows=0, encoding="utf-8-sig").columns)
    assert list(c.columns) == want
    assert c.listing_status_simulated.tolist() == ["UPCoM", "DELISTED"]


@needs_uni
def test_new_companies_do_not_overlap_the_279() -> None:
    new = set(pd.read_csv(UNI / "data" / "company_info.csv", encoding="utf-8-sig").company_id)
    old = set(pd.read_csv(REAL / "data" / "company_info.csv", encoding="utf-8-sig").company_id)
    assert len(new) > 900 and not new & old


@needs_uni
def test_universe_schema_and_label_timing() -> None:
    raw = M.load(UNI / "data")
    for key, file in M.FILES.items():
        want = list(pd.read_csv(ROOT / "datapack" / "data" / file, nrows=0, encoding="utf-8-sig").columns)
        assert [c for c in raw[key].columns if c != "fx_effect_on_cash_vnd_mn"] == want, file
    lab = pd.read_csv(UNI / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    assert set(lab.fiscal_year) == set(R4.RATED)
    assert (pd.to_datetime(lab.prediction_date) > pd.to_datetime(lab.fiscal_year.astype(str) + "-12-31")).all()
    pos = lab[lab.risk_label_12m == 1]
    assert (pd.to_datetime(pos.first_event_date) >= pd.to_datetime(pos.prediction_date)).all()


def test_bundled_scorecard_scores() -> None:
    f = REAL / "reference" / "scorecard_scores.csv"
    if not f.exists():
        pytest.skip("scorecard not bundled")
    s = pd.read_csv(f, encoding="utf-8-sig")
    meta = json.loads((REAL / "reference" / "scorecard_meta.json").read_text(encoding="utf-8"))
    assert s.probability_12m.between(0, 1).all() and set(s.in_population) <= {0, 1}
    assert not s.duplicated(["company_id", "fiscal_year"]).any()
    model = json.loads((ROOT / "outputs" / "round4_model.json").read_text(encoding="utf-8"))
    nz = {k for k, v in model["coef"].items() if v}
    assert {c[4:] for c in s.columns if c.startswith("pts_")} == nz
    assert all(k in meta["labels_vi"] for k in nz)


def test_registered_result_floor() -> None:
    """Guard the reported round-4 result (docs/round4-results.md)."""
    f, g = ROOT / "outputs" / "round4_test.json", ROOT / "outputs" / "round4_engine.json"
    if not (f.exists() and g.exists()):
        pytest.skip("round 4 not run")
    e = json.loads(g.read_text(encoding="utf-8"))
    assert e["decision_endpoint_1"] == "SUPPORTED" and e["intervals_12m"]["auc_profitable"][0] > 0.5
    r = json.loads(f.read_text(encoding="utf-8"))
    assert r["decision"]["show_scorecard_in_app"] and r["primary_12m"]["positives"] == 231
