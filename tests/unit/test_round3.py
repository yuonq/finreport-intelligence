"""Round 3: numpy L1 logit, grouped folds, Platt scaling, and the feature / notice rules."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

import history_labels as HL  # noqa: E402
import round3_features as F  # noqa: E402
import round3_model as M  # noqa: E402


def _sim(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 5))
    beta = np.array([1.5, -1.0, 0.0, 0.0, 0.5])
    y = (rng.random(n) < 1 / (1 + np.exp(-(-2 + X @ beta)))).astype(float)
    return X, y, beta


def test_unpenalised_fit_recovers_coefficients() -> None:
    X, y, beta = _sim()
    b, w = M.fit_l1_logit(X, y, 0.0)
    assert abs(b + 2) < 0.2 and np.allclose(w, beta, atol=0.15)


def test_l1_zeroes_noise_and_shrinks() -> None:
    X, y, beta = _sim()
    _, w = M.fit_l1_logit(X, y, 0.05)
    assert w[2] == 0 and w[3] == 0 and abs(w[0]) < abs(beta[0])


def test_group_folds_keep_companies_together() -> None:
    g = np.repeat(np.arange(50), 4)
    folds = M.group_folds(g, 5, 0)
    assert sorted(np.concatenate(folds).tolist()) == list(range(200))
    assert all(len(set(g[f]) & set(g[o])) == 0 for i, f in enumerate(folds) for j, o in enumerate(folds) if i != j)


def test_platt_is_identity_on_calibrated_scores() -> None:
    rng = np.random.default_rng(2)
    s = rng.normal(size=20000)
    y = (rng.random(20000) < 1 / (1 + np.exp(-s))).astype(float)
    a, c = M.fit_platt(s, y)
    assert abs(a - 1) < 0.08 and abs(c) < 0.08


def test_reliability_bins_cover_all_rows() -> None:
    p = np.linspace(0.01, 0.99, 100)
    y = (p > 0.5).astype(float)
    r = M.reliability(y, p, 5)
    assert sum(b["n"] for b in r) == 100 and M.brier(y, y) == 0


def test_notice_rules() -> None:
    t = lambda s, k: bool(pd.Series([HL.fold(s)]).str.contains(F.NOTICE_RULES[k]).iloc[0])  # noqa: E731
    assert t("Giải trình ý kiến kiểm toán ngoại trừ trên BCTC năm 2023", "audit_modified")
    assert t("Công văn xin gia hạn công bố báo cáo tài chính năm 2024", "late_filing")
    assert t("Giải trình chênh lệch lợi nhuận trước và sau kiểm toán", "profit_gap_explained")
    assert t("Thông báo miễn nhiệm Kế toán trưởng", "cfo_resign")
    assert not t("Thông báo bổ nhiệm Kế toán trưởng", "cfo_resign")
    assert t("Quyết định xử phạt vi phạm hành chính về thuế", "tax_penalty")


def test_status_rules_exclude_supervisory_board_and_exits() -> None:
    assert HL.classify("Quyết định đưa cổ phiếu vào diện cảnh báo") == "WARNING"
    assert HL.classify("Quyết định chuyển cổ phiếu sang diện kiểm soát") == "CONTROL"
    assert HL.classify("Nghị quyết miễn nhiệm thành viên Ban kiểm soát") == ""
    assert HL.classify("Quyết định đưa cổ phiếu ra khỏi diện cảnh báo") == ""
    assert HL.classify("Hủy niêm yết tại HNX để chuyển sang niêm yết tại HOSE") == ""


def test_notice_flags_use_only_prior_notices() -> None:
    n = pd.DataFrame({"company_id": ["X"] * 3, "date": ["2020-02-01", "2020-05-01", "2019-06-01"],
                      "title": ["Xin gia hạn công bố BCTC năm 2019", "Quyết định đưa cổ phiếu vào diện cảnh báo",
                                "Quyết định đưa cổ phiếu vào diện kiểm soát"]})
    rows = pd.DataFrame({"company_id": ["X"], "fiscal_year": [2019], "prediction_date": ["2020-03-30"]})
    f = F.notice_flags(n, rows).iloc[0]
    assert f.late_filing == 1 and f.under_status == 1      # control from 2019 still open; May 2020 warning is later
