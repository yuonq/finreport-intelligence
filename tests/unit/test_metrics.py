"""Công thức chỉ tiêu và kiểm tra toàn vẹn dữ liệu (finreport/metrics.py)."""
from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from finreport import metrics as M


def _row(df, cid, year):
    return df[(df.company_id == cid) & (df.fiscal_year == year)].iloc[0]


def test_formulas_match_hand_calculation(raw):
    m = M.compute(raw)
    cid, y = "C001", 2024
    is_, bs, cf = _row(raw["is"], cid, y), _row(raw["bs"], cid, y), _row(raw["cf"], cid, y)
    is_prev, bs_prev = _row(raw["is"], cid, y - 1), _row(raw["bs"], cid, y - 1)
    got = _row(m, cid, y)

    assert got.gross_margin_pct == pytest.approx(is_.gross_profit_vnd_mn / is_.revenue_vnd_mn * 100)
    assert got.revenue_growth_pct == pytest.approx(
        (is_.revenue_vnd_mn - is_prev.revenue_vnd_mn) / is_prev.revenue_vnd_mn * 100)
    debt = bs.short_term_debt_vnd_mn + bs.long_term_debt_vnd_mn
    assert got.debt_to_assets_pct == pytest.approx(debt / bs.total_assets_vnd_mn * 100)
    avg_ar = (bs.accounts_receivable_vnd_mn + bs_prev.accounts_receivable_vnd_mn) / 2
    assert got.dso_days == pytest.approx(avg_ar / is_.revenue_vnd_mn * 365)
    assert got.free_cash_flow_vnd_mn == pytest.approx(
        cf.net_cash_from_operating_activities_vnd_mn + cf.capital_expenditure_vnd_mn)


def test_first_year_has_no_prior_year_metrics(raw):
    """Không tự sinh số năm trước: chỉ tiêu cần năm t-1 phải để trống ở năm đầu."""
    m = M.compute(raw)
    first = m[m.fiscal_year == m.fiscal_year.min()]
    prior_year_metrics = [k for k, (_, _, needs_prior) in M.FORMULAS.items() if needs_prior]
    assert prior_year_metrics
    assert first[prior_year_metrics].isna().all().all()
    assert 2020 not in set(m.fiscal_year)


def test_ratio_with_zero_denominator_is_nan(raw):
    data = copy.deepcopy(raw)
    i = data["is"].index[(data["is"].company_id == "C001") & (data["is"].fiscal_year == 2024)][0]
    data["is"].loc[i, "net_income_vnd_mn"] = 0
    data["is"].loc[i, "interest_expense_vnd_mn"] = 0
    got = _row(M.compute(data), "C001", 2024)
    assert math.isnan(got.cfo_to_net_income_x)
    assert math.isnan(got.interest_coverage_x)


def test_clean_datapack_passes_every_integrity_check(raw):
    v = M.validate(raw)
    assert (v.status == "PASS").all(), v[v.status != "PASS"].to_string()


def test_broken_accounting_identity_is_flagged(raw):
    data = copy.deepcopy(raw)
    data["bs"]["total_assets_vnd_mn"] = data["bs"]["total_assets_vnd_mn"].astype(float)
    i = data["bs"].index[(data["bs"].company_id == "C001") & (data["bs"].fiscal_year == 2025)][0]
    data["bs"].loc[i, "total_assets_vnd_mn"] *= 1.2
    v = M.validate(data)
    bad = v[(v.status == "FAIL") & (v.company_id == "C001") & (v.fiscal_year == 2025)]
    assert "BS: Assets = Liabilities + Equity" in set(bad.check)


@pytest.mark.parametrize("factor", [10.0, 0.1])
def test_balanced_but_implausible_jump_is_flagged(raw, factor):
    """Số vẫn cân đối (cả báo cáo nhân cùng hệ số) nhưng gấp/giảm 10 lần: phải bị gắn cờ biến động đột biến."""
    data = copy.deepcopy(raw)
    for name in ("is", "bs"):
        df = data[name]
        mask = (df.company_id == "C010") & (df.fiscal_year == 2025)
        num = [c for c in df.columns if c.endswith("_vnd_mn")]
        df[num] = df[num].astype(float)
        df.loc[mask, num] = df.loc[mask, num] * factor
    v = M.validate(data)
    bad = v[(v.status == "FAIL") & (v.company_id == "C010") & (v.fiscal_year == 2025)]
    assert "BS: Assets = Liabilities + Equity" not in set(bad.check)
    assert any(c.startswith("Outlier: income_statement.csv:revenue_vnd_mn") for c in bad.check)


def test_spike_threshold_does_not_fire_on_normal_growth(raw):
    data = copy.deepcopy(raw)
    df = data["is"]
    mask = (df.company_id == "C010") & (df.fiscal_year == 2025)
    df["revenue_vnd_mn"] = df["revenue_vnd_mn"].astype(float)
    df.loc[mask, "revenue_vnd_mn"] = df.loc[mask, "revenue_vnd_mn"] * 1.8   # +80%: lớn nhưng chưa phi lý
    v = M.validate(data)
    spikes = v[v.check.str.startswith("Outlier") & (v.status == "FAIL")]
    assert spikes.empty


def test_formulas_reference_existing_fields(raw):
    """Mọi trường nguồn khai báo trong FORMULAS (dùng cho truy vết) phải tồn tại trong bộ dữ liệu."""
    files = {v: k for k, v in M.FILES.items()}
    for metric, (_, fields, _) in M.FORMULAS.items():
        for ref in fields:
            file, field = ref.split(":")
            assert field in raw[files[file]].columns, (metric, ref)
    assert np.isfinite(M.SPIKE_FACTOR) and M.SPIKE_FACTOR > 1
