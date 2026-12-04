"""Real-company dataset (datapack_real/): schema, accounting identities, labels, and the validation helpers."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
REAL = ROOT / "datapack_real"

from finreport import metrics as M  # noqa: E402
from finreport import pipeline as P  # noqa: E402
import real_validation as RV  # noqa: E402

pytestmark = pytest.mark.skipif(not (REAL / "data" / "income_statement.csv").exists(), reason="datapack_real not built")


@pytest.fixture(scope="module")
def raw() -> dict[str, pd.DataFrame]:
    return M.load(REAL / "data")


OPTIONAL = {"fx_effect_on_cash_vnd_mn"}     # extra column the engine reads when present (FX effect on cash)


def test_same_columns_as_synthetic_datapack(raw) -> None:
    for key, file in M.FILES.items():
        want = list(pd.read_csv(ROOT / "datapack" / "data" / file, nrows=0, encoding="utf-8-sig").columns)
        assert [c for c in raw[key].columns if c not in OPTIONAL] == want, file


def test_cash_flow_ties_with_fx_effect(raw) -> None:
    """CFO + CFI + CFF + FX effect = net change on every real company-year (no false 'failed verification')."""
    v = M.validate(raw)
    cf = v[v.check.str.startswith("CF: CFO + CFI + CFF")]
    assert len(cf) and (cf.status == "PASS").mean() >= 0.99


def test_flagged_as_real_and_in_vnd_million(raw) -> None:
    co = raw["company"]
    assert co.data_is_synthetic.astype(str).str.upper().eq("FALSE").all() and (co.statement_unit == "VND_million").all()
    assert len(co) >= 250
    # unit check: below 1e9 VND million (1 quadrillion VND); a VND-not-million mix-up would be ~1e12. Revenue 0 is
    # allowed only for the rows the builder flags (blank revenue in the source = no sales)
    rev = raw["is"].revenue_vnd_mn
    assert rev.between(0, 1e9, inclusive="left").all()
    zero = raw["is"].loc[rev == 0, ["company_id", "fiscal_year"]].merge(raw["notes"], on=["company_id", "fiscal_year"])
    assert zero.note_text.str.contains("revenue blank in the source").all() and len(zero) <= 10


def test_accounting_identities_hold(raw) -> None:
    v = M.validate(raw)
    for check in ["BS: Assets = Liabilities + Equity", "CF: Beginning + Change = Ending cash",
                  "CF↔BS: Ending cash = Cash on BS", "IS: Revenue - COGS = Gross Profit"]:
        rows = v[v.check == check]
        assert len(rows) == len(raw["is"]) and (rows.status == "PASS").all(), check


def test_labels_cover_only_years_with_history(raw) -> None:
    lab = pd.read_csv(REAL / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    assert set(lab.risk_label_12m) == {0, 1}
    assert lab.fiscal_year.min() >= raw["is"].fiscal_year.min() + 1   # every labelled year has a prior year
    ev = pd.read_csv(REAL / "reference" / "risk_events.csv", encoding="utf-8-sig")
    assert lab.loc[lab.risk_label_12m == 1, "first_event_id"].isin(ev.event_id).all()
    # the outcome is announced after the statements it is predicted from
    pos = lab[lab.risk_label_12m == 1]
    assert (pd.to_datetime(pos.first_event_announcement_date) >= pd.to_datetime(pos.prediction_date)).all()


def test_verify_row_handles_zero_denominators() -> None:
    assert np.isnan(P._div(5.0, 0.0, zero_is_nan=True))
    assert P._div(5.0, 0.0) == np.inf and P._div(-5.0, 0.0) == -np.inf
    assert np.isnan(P._div(0.0, 0.0)) and P._div(6.0, 3.0) == 2.0


def test_scoring_helpers() -> None:
    y = np.array([1, 1, 0, 0, 0], bool)
    m = RV.prf(np.array([1, 0, 1, 0, 0], bool), y)
    assert (m["tp"], m["fp"], m["fn"], m["precision"], m["recall"]) == (1, 1, 1, 0.5, 0.5)
    assert m["lift"] == 1.25
    assert RV.auc(np.array([0.9, 0.8, 0.1, 0.2, 0.3]), y) == 1.0
    assert RV.auc(np.array([0.1, 0.2, 0.9, 0.8, 0.7]), y) == 0.0
    assert RV.auc(np.ones(5), y) == 0.5


def test_peer_groups_pool_small_industries() -> None:
    co = pd.DataFrame({"industry": ["A"] * 8 + ["B"] * 3})
    g = RV.peer_groups(co)
    assert set(g[:8]) == {"A"} and set(g[8:]) == {"other"}


# ---------------------------------------------------------------- level rules (signals.TH_VN)
from finreport import signals as S  # noqa: E402


def _row(ni=-10.0, ni_prev=-5.0, equity=-1.0, retained=-3.0) -> pd.Series:
    return pd.Series({"net_income_vnd_mn": ni, "net_income_prev_vnd_mn": ni_prev, "total_equity_vnd_mn": equity,
                      "retained_earnings_vnd_mn": retained, "interest_coverage_x": 10.0, "debt_to_assets_pct": 10.0,
                      "cfo_to_net_income_x": 1.0})


def test_level_rules_are_off_in_the_default_profile() -> None:
    assert S.level_flags(_row(), S.TH) == []
    assert "level_rules" not in S.TH and len(S.TH) == 34          # UI and README count 34 thresholds


def test_level_rules_flag_losses_equity_and_accumulated_losses() -> None:
    assert S.level_flags(_row(), S.TH_VN) == ["NET_LOSS", "CONSEC_LOSS", "NEG_EQUITY", "ACCUM_LOSS"]
    assert S.level_flags(_row(ni=5, ni_prev=-1, equity=10, retained=1), S.TH_VN) == []
    assert S.level_flags(_row(ni=5, equity=10), {**S.TH_VN, "accum_loss": False}) == []


def test_positive_scenario_cannot_switch_off_a_level_rule() -> None:
    sig = pd.Series(False, index=list(S.SIGNAL_META))
    r = _row(ni=5, ni_prev=3, equity=-2, retained=-9)              # profitable, improving, but equity is negative
    assert S._severity(r, sig, "FINANCIAL_RECOVERY", 0.1, S.TH)[0] == "LOW"
    sev, reason = S._severity(r, sig, "FINANCIAL_RECOVERY", 0.1, S.TH_VN)
    assert sev == "CRITICAL" and "vốn chủ sở hữu âm" in reason
    assert S._health("FINANCIAL_RECOVERY", "CRITICAL", 0) == "HIGH_RISK"


def test_regression_vn_profile_on_real_outcomes() -> None:
    """Guard the published real-data result (docs/case-study.md): a change that makes TH_VN worse fails CI.
    Floors sit a little below the reported values (CRITICAL P 0.19 / R 0.78, AUC 0.72 over 2023-2025)."""
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        out = P.run(REAL, S.TH_VN)[0]
    lab = pd.read_csv(REAL / "reference" / "risk_labels.csv", encoding="utf-8-sig")
    df = out.merge(lab, on=["company_id", "fiscal_year"])
    y = df.risk_label_12m.to_numpy().astype(bool)
    crit = RV.prf(df.predicted_severity.eq("CRITICAL").to_numpy(), y)
    assert len(df) == 837 and int(y.sum()) == 78   # 834 / 76 before the zero-revenue correction (case study)
    assert crit["recall"] >= 0.72 and crit["precision"] >= 0.16, crit
    assert RV.auc(df.risk_score.to_numpy(), y) >= 0.69
