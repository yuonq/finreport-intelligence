"""Kiểm thử màn hình Kiểm chứng ở mức engine: đổi ngưỡng, sửa số liệu, xóa trống một dữ kiện.

Chạy: python tests/suites/suite_verify.py <DataPack> outputs/test_kiem_chung.json
- Xóa trống một ô (dữ liệu thiếu): engine không lỗi, không tự điền số, Verify báo lỗi đúng dòng đó, confidence bị hạ,
  các dòng khác vẫn đạt.
- Sửa một số liệu: chạy lại được, chỉ dòng bị sửa và các dòng phụ thuộc trung vị ngành có thể đổi.
- Đổi ngưỡng rồi trả về ngưỡng gốc: kết quả quay lại đúng như ban đầu.
- Bộ dữ liệu gốc không bị thay đổi sau mọi lần chạy (so băm SHA-256 từng tệp).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "finreport")]
import core as C  # noqa: E402

dp = Path(sys.argv[1]) if len(sys.argv) > 1 else C.default_datapack()
out_json = Path(sys.argv[2]) if len(sys.argv) > 2 else None
checks = []


def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  [OK]  " if ok else "  [LỖI] ") + name + (f" – {detail}" if detail and not ok else ""), flush=True)


def digest():
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted((dp / "data").glob("*.csv"))}


before = digest()
base = C.run_all(dp)
OUT = base["out"]
KEY = ["company_id", "fiscal_year"]

# 1. Xóa trống một ô: tồn kho C005 năm 2025
v = C.run_variant(dp, None, {("balance_sheet.csv", "C005", 2025, "inventory_vnd_mn"): float("nan")}, True)
a = v["audit"].set_index(KEY)
o = v["out"].set_index(KEY)
row_v, row_o = a.loc[("C005", 2025)], o.loc[("C005", 2025)]
others_pass = int((a.drop(index=("C005", 2025)).verify_status == "PASS").sum())
check("Xóa trống tồn kho C005/2025: engine chạy, Verify báo lỗi đúng dòng đó", row_v.verify_status != "PASS",
      f"verify={row_v.verify_status}")
check("Xóa trống: confidence của dòng thiếu dữ liệu bị hạ (≤ 0,5)", float(row_o.confidence) <= 0.5, f"{row_o.confidence}")
check("Xóa trống: 59 dòng còn lại vẫn Verify đạt", others_pass == len(a) - 1, f"{others_pass}/{len(a) - 1}")
check("Xóa trống: không tự điền số (số ngày tồn kho của dòng đó là N/A)",
      str(row_o.get("inventory_days", "nan")) in ("nan", "None") or row_o.get("inventory_days") != row_o.get("inventory_days"),
      f"inventory_days={row_o.get('inventory_days')}")

# 2. Sửa một số liệu: doanh thu C012 năm 2025 +20%
rev = float(base["raw"]["income"].set_index(KEY).loc[("C012", 2025), "revenue_vnd_mn"]) \
    if "income" in base.get("raw", {}) else None
if rev is None:
    import pandas as pd
    isd = pd.read_csv(dp / "data" / "income_statement.csv", encoding="utf-8-sig").set_index(KEY)
    rev = float(isd.loc[("C012", 2025), "revenue_vnd_mn"])
v2 = C.run_variant(dp, None, {("income_statement.csv", "C012", 2025, "revenue_vnd_mn"): rev * 1.2}, True)
app = v2["applied"]
check("Sửa doanh thu C012/2025: chạy lại được, lợi nhuận gộp tự cân đối",
      len(app) >= 2 and "gross_profit_vnd_mn" in set(app["Trường"]), f"{len(app)} ô thay đổi")
r2 = v2["audit"].set_index(KEY).loc[("C012", 2025)]
check("Sửa doanh thu (giữ đẳng thức): dòng sửa vẫn qua Verify", r2.verify_status == "PASS", str(r2.verify_status))

# 3. Đổi ngưỡng rồi trả về gốc
v3 = C.run_variant(dp, {"cfo_ni": 1.2})
d3 = C.diff_outputs(OUT, v3["out"])
v4 = C.run_variant(dp, {})
d4 = C.diff_outputs(OUT, v4["out"])
check("Đổi ngưỡng CFO/LNST 0,8 → 1,2: có doanh nghiệp-năm đổi kết quả", len(d3) > 0, f"{len(d3)} dòng đổi")
check("Trả về ngưỡng gốc: kết quả trùng khớp ban đầu (0 dòng đổi)", len(d4) == 0, f"{len(d4)} dòng đổi")
check("Ngưỡng dùng chung của engine được trả lại nguyên trạng sau khi chạy", abs(C.S.TH["cfo_ni"] - 0.8) < 1e-9,
      f"cfo_ni={C.S.TH['cfo_ni']}")

# 3b. Đủ 34 ngưỡng của bảng TH đều đổi được trên giao diện; mỗi ngưỡng đặt về hai đầu thang trượt vẫn chạy được
keys = [k for k, *_ in C.TH_ALL]
check(f"Giao diện cho đổi đủ {len(C.S.TH)} ngưỡng của bảng TH, không trùng, không thiếu",
      sorted(keys) == sorted(C.S.TH) and len(keys) == len(set(keys)),
      f"thiếu {sorted(set(C.S.TH) - set(keys))}, thừa {sorted(set(keys) - set(C.S.TH))}")
bad_rng = [k for k, _, lo, hi, _ in C.TH_ALL if not lo <= C.S.TH[k] <= hi]
check("Giá trị gốc của mọi ngưỡng nằm trong thang trượt", not bad_rng, str(bad_rng))
errs, moved = [], 0
for k, _, lo, hi, _ in C.TH_ALL:
    for x in (lo, hi):
        try:
            moved += len(C.diff_outputs(OUT, C.run_variant(dp, {k: x})["out"])) > 0
        except Exception as e:  # noqa: BLE001
            errs.append(f"{k}={x}: {type(e).__name__}: {e}")
check("Đặt từng ngưỡng (34 × 2 đầu thang) rồi chạy lại: không lỗi", not errs, "; ".join(errs[:3]))
print(f"        ({moved}/{2 * len(C.TH_ALL)} lần đổi ngưỡng làm thay đổi kết quả)")
check("Sau 68 lần chạy, bảng TH dùng chung vẫn nguyên giá trị gốc",
      len(C.diff_outputs(OUT, C.run_variant(dp, {})["out"])) == 0)

# 4. Kiểm tra cấu trúc và độ phủ dữ liệu (Bộ dữ liệu hỏng do người dùng tải lên)
import shutil, tempfile  # noqa: E401,E402
import pandas as pd  # noqa: E402
tmp = Path(tempfile.mkdtemp(prefix="finreport_test_"))
try:
    a1 = tmp / "thieu_cot"; shutil.copytree(dp, a1)
    f = a1 / "data" / "balance_sheet.csv"
    pd.read_csv(f, encoding="utf-8-sig").drop(columns=["inventory_vnd_mn"]).to_csv(f, index=False, encoding="utf-8-sig")
    sp = C.schema_problems(a1)
    check("Thiếu cột: báo rõ «balance_sheet.csv thiếu inventory_vnd_mn»",
          sp == [("balance_sheet.csv", ["inventory_vnd_mn"])], str(sp))
    a2 = tmp / "thieu_dn"; shutil.copytree(dp, a2)
    f = a2 / "data" / "cashflow.csv"
    d0 = pd.read_csv(f, encoding="utf-8-sig"); d0[d0.company_id != "C005"].to_csv(f, index=False, encoding="utf-8-sig")
    gp = C.coverage_gaps(a2)
    check("Doanh nghiệp thiếu trong một tệp: được liệt kê rõ (C005, cashflow.csv, 5 năm)",
          len(gp) == 1 and gp[0]["company_id"] == "C005" and gp[0]["file"] == "cashflow.csv" and len(gp[0]["years"]) == 5,
          str(gp))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
check("Bộ dữ liệu chuẩn: không báo nhầm thiếu cột hay thiếu doanh nghiệp",
      C.schema_problems(dp) == [] and C.coverage_gaps(dp) == [])

# 5. Bộ dữ liệu gốc không đổi
check("Bộ dữ liệu gốc không bị thay đổi (SHA-256 từng tệp data)", digest() == before)

ok = sum(c["ok"] for c in checks)
print(f"\nKết quả: {ok}/{len(checks)}")
if out_json:
    out_json.write_text(json.dumps({"kiem_chung": f"{ok}/{len(checks)}", "checks": checks}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
sys.exit(0 if ok == len(checks) else 1)
