"""Out-of-sample data (datapack_history/) and the pre-registered test: gates, label timing, mapping, regression floors."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
HIST = ROOT / "datapack_history"

import build_history_dataset as BH  # noqa: E402
from finreport import metrics as M  # noqa: E402

needs_data = pytest.mark.skipif(not (HIST / "reference" / "risk_labels.csv").exists(), reason="datapack_history not built")


def test_vnd_mapping_targets_exist_in_company_year() -> None:
    """Every VNDirect item code maps to a line item that build_real_dataset.company_year actually reads."""
    src = (ROOT / "tools" / "build_real_dataset.py").read_text(encoding="utf-8")
    for mp in (BH.IS_MAP, BH.BS_MAP, BH.CF_MAP):
        for item in mp.values():
            assert f'"{item}"' in src, item


def test_load_vnd_takes_latest_restatement(tmp_path) -> None:
    rows = [{"reportType": "ANNUAL", "fiscalDate": "2019-12-31", "modelType": 2.0, "itemCode": 23003.0,
             "numericValue": v, "modifiedDate": d} for v, d in ((1e9, "2020-03-01"), (2e9, "2021-03-01"))]
    f = tmp_path / "X.json"
    f.write_text(json.dumps({"data": rows}), encoding="utf-8")
    st = BH.load_vnd(f)
    assert st["is"].at["net_profit", 2019] == 2e9


@needs_data
def test_source_agreement_gate_passed() -> None:
    g = json.loads((HIST / "metadata" / "source_agreement_gate.json").read_text(encoding="utf-8"))
    assert g["passed"] and all(v["share"] >= 0.95 for v in g.values() if isinstance(v, dict))


@needs_data
def test_schema_and_identities() -> None:
    raw = M.load(HIST / "data")
    for key, file in M.FILES.items():
        want = list(pd.read_csv(ROOT / "datapack" / "data" / file, nrows=0, encoding="utf-8-sig").columns)
        assert [c for c in raw[key].columns if c != "fx_effect_on_cash_vnd_mn"] == want, file
    v = M.validate(raw)
    hard = v[v.check.str.startswith(("BS:", "CF: CFO", "IS:"))]
    assert (hard.status == "PASS").mean() >= 0.99


@needs_data
def test_labels_have_no_look_ahead() -> None:
    lab = pd.read_csv(HIST / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    assert set(lab.fiscal_year) == {2018, 2019, 2020, 2021}
    assert (pd.to_datetime(lab.prediction_date) > pd.to_datetime(lab.fiscal_year.astype(str) + "-12-31")).all()
    pos = lab[lab.risk_label_12m == 1]
    assert (pd.to_datetime(pos.first_event_date) >= pd.to_datetime(pos.prediction_date)).all()
    assert (lab.risk_label_24m >= lab.risk_label_12m).all()


@needs_data
def test_label_rules_agree_with_published_labels() -> None:
    v = json.loads((HIST / "metadata" / "label_validation.json").read_text(encoding="utf-8"))
    assert v["kappa"] >= 0.75 and v["both_pos"] / v["published_pos"] >= 0.95


def test_registered_result_floor() -> None:
    """Guard the reported pre-registered result (docs/history-test-results.md)."""
    f = ROOT / "outputs" / "history_test.json"
    if not f.exists():
        pytest.skip("history test not run")
    r = json.loads(f.read_text(encoding="utf-8"))["profiles"]["TH_VN"]
    assert r["primary_12m"]["rows"] == 1107 and r["primary_12m"]["positives"] == 85
    assert r["intervals_12m"]["auc_profitable"][0] > 0.5 and r["decision_endpoint_2"] == "SUPPORTED"
