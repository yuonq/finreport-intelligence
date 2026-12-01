"""Bảng màu, font và CSS của giao diện (design tokens lấy từ core.PALETTE / core.SEV).
"""
from __future__ import annotations

from pathlib import Path


import core as C


ASSETS = Path(__file__).resolve().parents[1] / "assets"

# ---- bảng màu «Cobalt Pulse»: lấy từ design tokens trong core.PALETTE / core.SEV (nguồn duy nhất)
P = C.PALETTE
INK, MUTED = P["ink"], P["muted"]
COBALT, TEAL, CYAN, AMBER = P["cobalt"], P["teal"], P["cyan"], P["amber"]
MAIN, PEER = P["cobalt"], "#64748B"
GRID = "rgba(15,23,42,0.08)"
HEAD_FONT = "'Bricolage Grotesque', 'Be Vietnam Pro', 'Segoe UI', sans-serif"
FONT = dict(family="'Be Vietnam Pro', 'Segoe UI', system-ui, -apple-system, sans-serif", color=INK, size=12)
SEV_GRAD = {k: (f"linear-gradient(135deg,{v['light']} 0%,{v['bg']} 100%)", v["fg"]) for k, v in C.SEV.items()}
SEV_3D = {k: v["mark"] for k, v in C.SEV.items()}
HEALTHS = ["HIGH_RISK", "WATCH", "RECOVERING", "HEALTHY"]

# Tầng token cho CSS: màu (từ core.PALETTE), thang cỡ chữ 6 bậc, thang bo góc 4 bậc + viên thuốc
ROOT_CSS = ("<style>\n:root{\n  " + "; ".join(f"--{k}:{v}" for k, v in P.items()) + ";\n"
            "  --fs-xs:12px; --fs-sm:13.5px; --fs-md:15px; --fs-lg:17px; --fs-xl:24px; --fs-2xl:34px;\n"
            "  --fs-3xl:clamp(40px,5.4vw,72px);\n"
            "  --r-sm:8px; --r-md:12px; --r-lg:16px; --r-xl:22px; --r-pill:999px;\n"
            "  --head:'Bricolage Grotesque','Be Vietnam Pro','Segoe UI',sans-serif; --line:rgba(255,255,255,.70);\n"
            "  --glass:rgba(255,255,255,.56); --glass-strong:rgba(255,255,255,.74);\n"
            "  --shadow:0 1px 0 rgba(255,255,255,.95) inset, 0 12px 32px -14px rgba(10,37,64,.30), 0 2px 6px rgba(10,37,64,.05);\n"
            "  --shadow-hi:0 1px 0 rgba(255,255,255,.95) inset, 0 26px 44px -20px rgba(10,37,64,.45), 0 4px 10px rgba(10,37,64,.06);\n"
            "}\n")

CSS = ROOT_CSS + (ASSETS / "style.css").read_text(encoding="utf-8") + "</style>\n"


SEV_STYLE = lambda v: (f"background-color:{C.SEV_COLOR[v][0]};color:{C.SEV_COLOR[v][1]};font-weight:700" if v in C.SEV_COLOR else "")
