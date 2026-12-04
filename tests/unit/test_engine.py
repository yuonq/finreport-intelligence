"""Pipeline Calculate → Verify → Explain, number-guard và tín hiệu (finreport/pipeline.py, guard.py, signals.py)."""
from __future__ import annotations

import numpy as np
import pytest

from finreport import guard as G
from finreport import signals as S

SEVERITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}


def test_one_output_row_per_company_year(engine, raw):
    out = engine["out"]
    assert len(out) == len(raw["is"]) == 60
    assert not out.duplicated(S.KEY).any()
    assert set(out.fiscal_year) == {2021, 2022, 2023, 2024, 2025}


def test_every_row_passes_independent_verify_and_number_guard(engine):
    audit = engine["audit"]
    assert (audit.verify_status == "PASS").all()
    assert (audit.guard_status == "PASS").all()
    assert audit.guard_numbers_checked.sum() > 0


def test_outputs_are_well_formed(engine):
    out = engine["out"]
    assert set(out.predicted_severity) <= SEVERITIES
    assert out.risk_score.between(0, 1).all()
    assert out.confidence.between(0, 1).all()
    assert out.alert_reason.str.len().gt(0).all()
    assert out.evidence_fields.str.contains(".csv:").all()


def test_priority_rank_is_a_permutation_within_each_year(engine):
    for _, g in engine["out"].groupby("fiscal_year"):
        assert sorted(g.priority_rank) == list(range(1, len(g) + 1))


def test_higher_severity_is_ranked_first(engine):
    for _, g in engine["out"].groupby("fiscal_year"):
        order = g.sort_values("priority_rank").predicted_severity.map(S.SEV_ORDER).tolist()
        assert order == sorted(order)


def _first_row(engine):
    out, f = engine["out"], engine["features"].set_index(S.KEY)
    x = out.iloc[-1]
    return x, f.loc[(x.company_id, int(x.fiscal_year))]


def test_guard_accepts_engine_reason(engine):
    x, r = _first_row(engine)
    assert G.check(x.alert_reason, r, x.predicted_primary_scenario, x.predicted_severity) == []


def test_guard_blocks_a_tampered_number(engine):
    x, r = _first_row(engine)
    toks = G.tokens(x.alert_reason)
    assert toks, "nhận xét phải có ít nhất một con số để kiểm"
    start, end, s, _, _ = toks[0]
    bumped = f"{float(s.replace(',', '')) * 3 + 7:.1f}"
    tampered = x.alert_reason[:start] + bumped + x.alert_reason[end:]
    issues = G.check(tampered, r, x.predicted_primary_scenario, x.predicted_severity)
    assert any("không khớp" in i for i in issues)


def test_english_commentary_passes_number_guard(engine):
    audit, out = engine["audit"], engine["out"]
    assert (audit.guard_status_en == "PASS").all()
    assert out.alert_reason_en.str.len().gt(0).all()
    assert not out.alert_reason_en.str.contains("[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệịỉọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", regex=True).any()


def test_guard_blocks_a_tampered_number_in_english(engine):
    x, r = _first_row(engine)
    toks = G.tokens(x.alert_reason_en)
    assert toks, "nhận xét tiếng Anh phải có ít nhất một con số để kiểm"
    start, end, s, _, _ = toks[0]
    bumped = f"{float(s.replace(',', '')) * 3 + 7:.1f}"
    tampered = x.alert_reason_en[:start] + bumped + x.alert_reason_en[end:]
    issues = G.check(tampered, r, x.predicted_primary_scenario, x.predicted_severity)
    assert any("không khớp" in i for i in issues)


def test_guard_blocks_label_mismatch(engine):
    x, r = _first_row(engine)
    other = next(s for s in SEVERITIES if s != x.predicted_severity)
    assert G.check(x.alert_reason, r, x.predicted_primary_scenario, other)


@pytest.mark.parametrize(("x", "expected"), [(0.0, 0.0), (5.0, 0.5), (10.0, 1.0), (-3.0, 0.0), (99.0, 1.0)])
def test_ramp(x, expected):
    assert S.ramp([x], 0, 10)[0] == pytest.approx(expected)


def test_ramp_maps_nan_to_zero():
    assert S.ramp([np.nan], 0, 10)[0] == 0.0


def test_thresholds_are_centralised():
    assert len(S.TH) == 34
    assert all(isinstance(v, (int, float)) for v in S.TH.values())
