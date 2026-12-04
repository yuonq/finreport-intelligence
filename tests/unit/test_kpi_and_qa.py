"""KPI so với đáp án mẫu và bộ hỏi đáp số liệu (finreport/kpi.py, qa.py)."""
from __future__ import annotations

import pandas as pd
import pytest

from finreport import kpi as KP
from finreport import metrics as M
from finreport import pipeline as P
from finreport import qa as QA


@pytest.mark.parametrize(("col", "tol"), [("gross_margin_pct", 0.05), ("current_ratio_x", 0.01),
                                          ("dso_days", 0.2), ("cfo_vnd_mn", 0.5)])
def test_tolerance_by_unit(col, tol):
    assert KP.tol_by_unit(col) == tol


def test_calculation_accuracy_on_reference_sample(raw, sample):
    _, summary = KP.calc_accuracy(M.compute(raw), sample("reference_metrics.csv"), P.TEMPLATE_METRICS)
    assert summary["cells_template"] == 324
    assert summary["match_template"] == summary["cells_template"]


def test_alert_detection_beats_every_baseline(engine, sample):
    ev = KP.alert_eval(engine["out"], engine["features"], sample("scenario_labels.csv"))
    ours = ev["ours"]["alert_detection"]["f1"]
    assert all(ours > b["f1"] for b in ev["baselines"].values())


def test_numerical_qa_matches_answer_key(datapack, sample):
    eng = QA.QAEngine(datapack)
    qs = sample("qa_questions.csv")
    key = sample("qa_answer_key.csv").set_index("question_id")
    wrong = []
    for q in qs.itertuples():
        ans = eng.answer(q)[0]
        if not QA.grade(ans, key.loc[q.question_id]):
            wrong.append((q.question_id, ans, key.loc[q.question_id, "normalized_answer"]))
    assert not wrong, wrong


@pytest.mark.parametrize(("pred", "ref", "kind", "tol", "ok"), [
    ("12.34", "12.30", "numeric_percentage", 0.05, True),
    ("12.40", "12.30", "numeric_percentage", 0.05, False),
    ("có", "TRUE", "boolean", None, True),
    ("C002;C001", "C001;C002", "company_id_list", None, True),
    ("C002;C001", "C001;C002", "ordered_company_id_list", None, False),
])
def test_grade(pred, ref, kind, tol, ok):
    key = pd.Series({"answer_unit_or_type": kind, "normalized_answer": ref, "numeric_tolerance": tol})
    assert QA.grade(pred, key) is ok
