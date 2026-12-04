"""L1-penalised logistic regression, grouped cross-validation and Platt calibration in plain numpy (no extra
dependency). Used by tools/round3.py; tested in tests/unit/test_round3.py.
"""
from __future__ import annotations

import numpy as np


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35, 35)))


def fit_l1_logit(X: np.ndarray, y: np.ndarray, lam: float, iters: int = 3000, tol: float = 1e-7) -> tuple[float, np.ndarray]:
    """Minimise mean log-loss + lam * ||w||_1 (intercept not penalised) by accelerated proximal gradient (FISTA)."""
    n, p = X.shape
    L = 0.25 * (np.linalg.norm(X, 2) ** 2 / n + 1.0)          # Lipschitz constant of the log-loss gradient
    step = 1.0 / L
    b, w = float(np.log((y.mean() + 1e-9) / (1 - y.mean() + 1e-9))), np.zeros(p)
    bz, wz, t = b, w.copy(), 1.0
    for _ in range(iters):
        r = _sigmoid(bz + X @ wz) - y
        gb, gw = r.mean(), X.T @ r / n
        b_new = bz - step * gb
        w_tmp = wz - step * gw
        w_new = np.sign(w_tmp) * np.maximum(np.abs(w_tmp) - step * lam, 0.0)
        t_new = (1 + np.sqrt(1 + 4 * t * t)) / 2
        bz = b_new + (t - 1) / t_new * (b_new - b)
        wz = w_new + (t - 1) / t_new * (w_new - w)
        done = max(abs(b_new - b), float(np.max(np.abs(w_new - w))) if p else 0.0) < tol
        b, w, t = b_new, w_new, t_new
        if done:
            break
    return b, w


def log_loss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def group_folds(groups: np.ndarray, k: int, seed: int) -> list[np.ndarray]:
    """k folds of row indices; every row of a company falls in the same fold."""
    uniq = np.unique(groups)
    rng = np.random.default_rng(seed)
    rng.shuffle(uniq)
    fold_of = {g: i % k for i, g in enumerate(uniq)}
    f = np.array([fold_of[g] for g in groups])
    return [np.where(f == i)[0] for i in range(k)]


def cv_lambda(X: np.ndarray, y: np.ndarray, groups: np.ndarray, lams: list[float], k: int = 5, seed: int = 20261204):
    """Grouped CV log-loss per lambda; returns (chosen lambda by the one-standard-error rule, table, out-of-fold scores)."""
    folds = group_folds(groups, k, seed)
    table = []
    oof_best = None
    for lam in lams:
        losses, oof = [], np.full(len(y), np.nan)
        for te in folds:
            tr = np.setdiff1d(np.arange(len(y)), te)
            if y[tr].sum() == 0:
                continue
            b, w = fit_l1_logit(X[tr], y[tr], lam)
            oof[te] = b + X[te] @ w
            losses.append(log_loss(y[te], _sigmoid(oof[te])))
        table.append({"lambda": lam, "cv_logloss": float(np.mean(losses)), "se": float(np.std(losses) / np.sqrt(len(losses))),
                      "_oof": oof})
    best = min(table, key=lambda r: r["cv_logloss"])
    limit = best["cv_logloss"] + best["se"]
    chosen = max((r for r in table if r["cv_logloss"] <= limit), key=lambda r: r["lambda"])
    oof_best = chosen.pop("_oof")
    for r in table:
        r.pop("_oof", None)
    return chosen["lambda"], table, oof_best


def cv_oof(X: np.ndarray, y: np.ndarray, groups: np.ndarray, lam: float, k: int = 5, seed: int = 20261204) -> np.ndarray:
    """Out-of-fold linear scores at one lambda (same grouped folds as cv_lambda), for Platt scaling."""
    oof = np.full(len(y), np.nan)
    for te in group_folds(groups, k, seed):
        tr = np.setdiff1d(np.arange(len(y)), te)
        b, w = fit_l1_logit(X[tr], y[tr], lam)
        oof[te] = b + X[te] @ w
    return oof


def fit_platt(score: np.ndarray, y: np.ndarray, iters: int = 100) -> tuple[float, float]:
    """p = sigmoid(a * score + c), fitted by Newton's method on out-of-fold scores."""
    a, c = 1.0, 0.0
    for _ in range(iters):
        p = _sigmoid(a * score + c)
        g = np.array([np.sum((p - y) * score), np.sum(p - y)])
        wgt = p * (1 - p)
        H = np.array([[np.sum(wgt * score * score), np.sum(wgt * score)], [np.sum(wgt * score), np.sum(wgt)]]) + 1e-9 * np.eye(2)
        step = np.linalg.solve(H, g)
        a, c = a - step[0], c - step[1]
        if np.max(np.abs(step)) < 1e-10:
            break
    return float(a), float(c)


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def reliability(y: np.ndarray, p: np.ndarray, bins: int = 5) -> list[dict]:
    q = np.quantile(p, np.linspace(0, 1, bins + 1))
    out = []
    for i in range(bins):
        m = (p >= q[i]) & ((p <= q[i + 1]) if i == bins - 1 else (p < q[i + 1]))
        if m.any():
            out.append({"bin": i + 1, "n": int(m.sum()), "mean_predicted": round(float(p[m].mean()), 4),
                        "observed_rate": round(float(y[m].mean()), 4)})
    return out
