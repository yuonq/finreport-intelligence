"""Kiểm thử hệ thống thiết kế (design tokens) của giao diện.

Chạy: python tests/suites/suite_design.py outputs/test_thiet_ke.json
- Mọi cặp chữ/nền của mức cảnh báo (bảng, chip, bản đồ) đạt tương phản WCAG ≥ 4,5:1.
- Màu chữ ngữ nghĩa trên nền trắng đạt ≥ 4,5:1.
- Khối CSS không còn cỡ chữ / bo góc viết cứng (px) và không viết cứng màu thương hiệu (phải dùng var(--…)).
- Màu mức cảnh báo chỉ khai báo ở một nơi (core.SEV).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "finreport")]
import core as C  # noqa: E402

out_json = Path(sys.argv[1]) if len(sys.argv) > 1 else None
checks = []


def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  [OK]  " if ok else "  [LỖI] ") + name + (f" – {detail}" if detail and not ok else ""), flush=True)


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


for lvl, v in C.SEV.items():
    for part in ("bg", "light"):
        r = contrast(v["fg"], v[part])
        check(f"Mức {lvl}: chữ trên nền {part} đạt ≥ 4,5:1", r >= 4.5, f"{r:.2f}:1")

P = C.PALETTE
for k in ("ink", "text-2", "muted", "subtle", "cobalt", "teal-text", "danger", "success"):
    r = contrast(P[k], "#FFFFFF")
    check(f"Màu chữ «{k}» trên nền trắng đạt ≥ 4,5:1", r >= 4.5, f"{r:.2f}:1")

APP = ROOT / "app"
css = (APP / "assets" / "style.css").read_text(encoding="utf-8")
fs = re.findall(r"font-size:\s*[0-9.]+px", css)
rad = re.findall(r"border-radius:\s*[0-9.]+px", css)
check("CSS: cỡ chữ đều dùng thang token (--fs-*)", not fs, str(fs[:5]))
check("CSS: bo góc đều dùng thang token (--r-*)", not rad, str(rad[:5]))
brand = [h for h in re.findall(r"#[0-9A-Fa-f]{6}\b", css)
         if h.upper() in {P["cobalt"].upper(), P["navy"].upper(), P["danger"].upper()}]
check("CSS: không viết cứng màu thương hiệu / màu nguy (phải dùng var(--…))", not brand, str(brand))
ui_files = [p for p in [*APP.glob("*.py"), *APP.glob("ui/*.py"), *APP.glob("views/*.py"), *APP.glob("assets/*.js")]
            if p.name not in {"core.py", "presentation.py"}]   # core.SEV is defined in presentation.py
code = "\n".join(p.read_text(encoding="utf-8") for p in ui_files)
dup = re.findall(r"#(?:F97066|DC6803|FEC84B|D3EBE8|F79009|FDBA74)\b", code)
check("Màu mức cảnh báo chỉ khai báo ở core.SEV (không lặp trong giao diện)", not dup, str(dup))

ok = sum(c["ok"] for c in checks)
print(f"\nKết quả: {ok}/{len(checks)}")
if out_json:
    out_json.write_text(json.dumps({"thiet_ke": f"{ok}/{len(checks)}", "checks": checks}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
sys.exit(0 if ok == len(checks) else 1)
