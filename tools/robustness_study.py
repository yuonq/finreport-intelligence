"""Kiểm định độ vững của ngưỡng cảnh báo – trả lời câu hỏi «18/18 có phải do khớp quá mức (overfit) không?».

Chạy: python tools/robustness_study.py [DataPack]
Mất khoảng 3–5 phút. Ghi outputs/robustness.json và outputs/robustness_thresholds.csv; màn hình «KPI & xuất file» đọc lại hai tệp này.

Ba phép đo, đều chấm trên 18 nhãn tình huống mẫu:
1. Biên an toàn từng ngưỡng: quét toàn bộ thang trượt của 10 ngưỡng chính (giữ các ngưỡng khác ở giá trị gốc), ghi khoảng
   giá trị vẫn giữ đúng cả 18 nhãn. Khoảng rộng nghĩa là kết quả không phụ thuộc một con số được chọn quá khít.
2. Kiểm định chéo bỏ-một (leave-one-out): mỗi lần bỏ 1 nhãn, dò lại từng ngưỡng chỉ trên 17 nhãn còn lại, KHÔNG dựa vào
   giá trị gốc: chọn điểm giữa của đoạn giá trị tốt nhất (rộng nhất) trên 17 nhãn. Chạy engine với bộ ngưỡng dò được rồi
   chấm nhãn bị bỏ ra. Đây là số ngoài mẫu (out-of-sample) của quy trình hiệu chỉnh.
3. Nhiễu đồng thời: nhân cả 34 ngưỡng với hệ số ngẫu nhiên trong [0,9; 1,1] (hạt giống cố định), chạy 100 lần.
Giới hạn: chỉ có 18 nhãn nên khoảng tin cậy rộng; đây là bằng chứng về độ vững, không thay cho đánh giá trên bộ dữ liệu độc lập.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "finreport")]
import core as C  # noqa: E402

SEV = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
dp = Path(sys.argv[1]) if len(sys.argv) > 1 else C.default_datapack()
OUT = ROOT / "outputs"
lab = pd.read_csv(dp / "reference" / "scenario_labels.csv", encoding="utf-8-sig")[["company_id", "fiscal_year", "severity"]]
lab["g"] = lab.severity.map(SEV)
N = len(lab)
cache: dict = {}
t_start = time.perf_counter()


def preds(over: dict) -> np.ndarray:
    """Mức cảnh báo dự đoán (0–3) cho 18 nhãn, với bộ ngưỡng đổi `over` (có bộ nhớ đệm)."""
    key = tuple(sorted((k, round(float(v), 6)) for k, v in over.items()))
    if key not in cache:
        o = C.run_variant(dp, dict(over))["out"]
        m = lab.merge(o[["company_id", "fiscal_year", "predicted_severity"]], on=["company_id", "fiscal_year"], how="left")
        cache[key] = m.predicted_severity.map(SEV).fillna(0).to_numpy(int)
        if len(cache) % 25 == 0:
            print(f"  … {len(cache)} lần chạy engine, {time.perf_counter() - t_start:.0f} s", flush=True)
    return cache[key]


def ok_vec(p: np.ndarray) -> np.ndarray:
    """Đúng từng nhãn: cờ cảnh báo (≥ MEDIUM) khớp nhãn, và ca HIGH/CRITICAL phải được xếp ≥ HIGH."""
    g = lab.g.to_numpy()
    return ((p >= 1) == (g >= 1)) & ((g < 2) | (p >= 2))


def metrics(p: np.ndarray, idx=None) -> dict:
    g = lab.g.to_numpy()
    if idx is not None:
        p, g = p[idx], g[idx]
    tp = int(((p >= 1) & (g >= 1)).sum()); fp = int(((p >= 1) & (g < 1)).sum()); fn = int(((p < 1) & (g >= 1)).sum())
    pr = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    hc = g >= 2
    return {"precision": round(pr, 4), "recall": round(rc, 4), "f1": round(2 * pr * rc / (pr + rc), 4) if pr + rc else 0.0,
            "hc_hit": int((hc & (p >= 2)).sum()), "hc_total": int(hc.sum()), "severity_exact": int((p == g).sum()), "n": int(len(g)),
            "tp": tp, "fp": fp, "fn": fn}


def grid(lo, hi, stp, base):
    n = int(round((hi - lo) / stp))
    return sorted({round(lo + i * stp, 6) for i in range(n + 1)} | {round(float(base), 6)})


# ---- 0. Ngưỡng gốc
base = preds({})
m0 = metrics(base)
print(f"Ngưỡng gốc: F1 {m0['f1']}, HIGH/CRITICAL {m0['hc_hit']}/{m0['hc_total']}, đúng mức {m0['severity_exact']}/{N}")

# ---- 1. Quét thang của 10 ngưỡng chính
print("1. Quét biên an toàn của 10 ngưỡng chính…", flush=True)
scan = {}   # k -> (giá trị, ma trận đúng/sai từng nhãn)
rows = []
for k, label, lo, hi, stp in C.TH_EDIT:
    vals = grid(lo, hi, stp, C.S.TH[k])
    okm = np.array([ok_vec(preds({k: v})) for v in vals])     # (số giá trị, 18)
    scan[k] = (np.array(vals), okm)
    full = okm.all(axis=1)
    i0 = vals.index(round(float(C.S.TH[k]), 6))
    a = b = i0                                                   # đoạn liền chứa giá trị gốc mà vẫn đúng 18/18
    while a - 1 >= 0 and full[a - 1]:
        a -= 1
    while b + 1 < len(vals) and full[b + 1]:
        b += 1
    base_v = float(C.S.TH[k])
    rows.append({"key": k, "label": label, "goc": base_v, "an_toan_tu": vals[a], "an_toan_den": vals[b],
                 "thang_tu": lo, "thang_den": hi,
                 "ty_le_thang_an_toan": round((vals[b] - vals[a]) / (hi - lo), 3),
                 "bien_duoi_pct": round((base_v - vals[a]) / abs(base_v) * 100, 1) if base_v else None,
                 "bien_tren_pct": round((vals[b] - base_v) / abs(base_v) * 100, 1) if base_v else None,
                 "so_gia_tri_quet": len(vals), "so_gia_tri_dung_18": int(full.sum())})
scan_df = pd.DataFrame(rows)
scan_df.to_csv(OUT / "robustness_thresholds.csv", index=False, encoding="utf-8-sig")


# ---- 2. Kiểm định chéo bỏ-một
def calibrate(idx_train) -> dict:
    """Dò từng ngưỡng trên các nhãn huấn luyện, không biết giá trị gốc: điểm giữa đoạn liền tốt nhất (rộng nhất)."""
    chosen = {}
    for k, (vals, okm) in scan.items():
        sc = okm[:, idx_train].sum(axis=1)
        best = sc.max()
        good = sc == best
        blocks, s = [], None                                     # các đoạn liền đạt điểm tốt nhất
        for i, gflag in enumerate(list(good) + [False]):
            if gflag and s is None:
                s = i
            elif not gflag and s is not None:
                blocks.append((s, i - 1)); s = None
        a, b = max(blocks, key=lambda ab: (vals[ab[1]] - vals[ab[0]], -ab[0]))
        mid = (vals[a] + vals[b]) / 2
        chosen[k] = float(vals[np.argmin(np.abs(vals - mid))])
    return chosen


print("2. Kiểm định chéo bỏ-một (18 lần)…", flush=True)
loo_pred = np.zeros(N, dtype=int)
folds = []
for i in range(N):
    tr = np.array([j for j in range(N) if j != i])
    th = calibrate(tr)
    over = {k: v for k, v in th.items() if abs(v - C.S.TH[k]) > 1e-9}
    p = preds(over)
    loo_pred[i] = p[i]
    r = lab.iloc[i]
    folds.append({"company_id": r.company_id, "fiscal_year": int(r.fiscal_year), "nhan": r.severity,
                  "du_doan_ngoai_mau": [k for k, v in SEV.items() if v == p[i]][0], "dung": bool(ok_vec(p)[i]),
                  "so_nguong_khac_goc": len(over), "nguong": th})
m_loo = metrics(loo_pred)
print(f"   ngoài mẫu: F1 {m_loo['f1']}, HIGH/CRITICAL {m_loo['hc_hit']}/{m_loo['hc_total']}, "
      f"đúng {sum(f['dung'] for f in folds)}/{N}")

# ---- 3. Nhiễu đồng thời cả 34 ngưỡng ±10%
print("3. Nhiễu đồng thời 34 ngưỡng ±10% (100 lần)…", flush=True)
rng = np.random.default_rng(20261114)
mc = []
for _ in range(100):
    over = {k: float(v) * float(rng.uniform(0.9, 1.1)) for k, v in C.S.TH.items()}
    p = preds(over)
    mm = metrics(p)
    mc.append({"f1": mm["f1"], "hc": mm["hc_hit"], "dung": int(ok_vec(p).sum())})
mc_df = pd.DataFrame(mc)

res = {
    "tao_luc": time.strftime("%d/%m/%Y %H:%M"), "datapack": dp.name, "fingerprint": C.fingerprint(dp), "so_nhan": N, "so_lan_chay_engine": len(cache),
    "thoi_gian_s": round(time.perf_counter() - t_start, 1),
    "goc": m0,
    "bien_an_toan": rows,
    "loo": {"metrics": m_loo, "dung": int(sum(f["dung"] for f in folds)), "folds": folds,
            "baselines_f1": None},
    "nhieu_10pct": {"so_lan": len(mc_df), "f1_trung_vi": float(mc_df.f1.median()), "f1_min": float(mc_df.f1.min()),
                    "f1_p05": float(mc_df.f1.quantile(0.05)), "ty_le_giu_18": round(float((mc_df.dung == N).mean()), 3),
                    "dung_trung_vi": float(mc_df.dung.median()), "dung_min": int(mc_df.dung.min()),
                    "hc_min": int(mc_df.hc.min()), "hc_total": m0["hc_total"]},
}
try:   # baseline để đặt số ngoài mẫu vào bối cảnh
    base_run = C.run_all(dp)
    res["loo"]["baselines_f1"] = {kk: v["f1"] for kk, v in base_run["alerts"]["baselines"].items()}
except Exception:  # noqa: BLE001
    pass
(OUT / "robustness.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"Đã ghi {OUT / 'robustness.json'} và robustness_thresholds.csv · {len(cache)} lần chạy engine · "
      f"{time.perf_counter() - t_start:.0f} s")
