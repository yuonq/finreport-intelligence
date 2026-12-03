"""Out-of-sample study (tools/holdout_study.py): new random profiles, balanced statements, labels follow the fixed rule."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import holdout_study as H  # noqa: E402


def test_runs_differ_from_the_bundled_dataset_and_from_each_other():
    a, la, ka = H.build_run(H.BASE_SEED)
    b, _, _ = H.build_run(H.BASE_SEED + 1)
    assert len(a) == 12 and len(la) > 0
    assert all(0.6 <= k <= 1.4 for k in ka)
    assert [c.gm for c in a] != [c.gm for c in b]
    assert {round(c.rev0) for c in a}.isdisjoint({round(c.rev0) for c in H.GD.COMPANIES})


def test_weak_intensity_downgrades_risk_labels_only():
    import numpy as np

    tpl = next(c for c in H.GD.COMPANIES if c.cid == "C005")      # DEBT_EXPANSION, labelled HIGH and CRITICAL
    rng = np.random.default_rng(0)
    for _ in range(200):
        _, labels, k = H.random_company(tpl, "C001", rng)
        if k < 0.8:
            assert [x[4] for x in labels] == ["MEDIUM", "HIGH"]
            return
    raise AssertionError("no draw with k < 0.8")


def test_one_run_end_to_end(tmp_path):
    res = H.study(runs=1)
    assert res["labels"] > 0
    assert 0 <= res["ours"]["f1"] <= 1
    assert set(res["baselines"]) == {"BDT_revenue_profit_only", "B0_static_textbook_thresholds", "B1_peer_outlier_single_year"}
