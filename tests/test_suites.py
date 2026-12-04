"""Chạy các bộ kiểm thử tích hợp trong tests/suites/ (mỗi bộ là một script độc lập, trả mã thoát 0 khi đạt hết).

Các bộ này kiểm tra giao diện Streamlit (AppTest, không cần trình duyệt), trợ lý hỏi đáp, Trợ lý mở rộng với HTTP giả,
what-if, màn hình Kiểm chứng và hệ thống thiết kế. Dùng `pytest -m "not slow"` để bỏ qua hai bộ chạy lâu.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SUITES = ROOT / "tests" / "suites"
DATAPACK = ROOT / "datapack"

CASES = [
    pytest.param("suite_ui.py", False, id="ui", marks=pytest.mark.slow),
    pytest.param("suite_chatbot.py", True, id="chatbot"),
    pytest.param("suite_ask.py", True, id="free-text-qa"),
    pytest.param("suite_llm.py", True, id="llm-assistant"),
    pytest.param("suite_whatif.py", True, id="what-if"),
    pytest.param("suite_verify.py", True, id="verify-screen", marks=pytest.mark.slow),
    pytest.param("suite_design.py", False, id="design-tokens"),
]


@pytest.mark.parametrize(("script", "needs_datapack"), CASES)
def test_suite(script: str, needs_datapack: bool, tmp_path: Path) -> None:
    cmd = [sys.executable, "-X", "utf8", str(SUITES / script)]
    if needs_datapack:
        cmd.append(str(DATAPACK))
    cmd.append(str(tmp_path / "result.json"))
    env = {**os.environ, "PYTHONUTF8": "1", "FINREPORT_NO_BROWSER": "1",
           "PYTHONPATH": os.pathsep.join(str(ROOT / d) for d in ("", "app", "tools"))}   # suites import app/ modules
    env.pop("GEMINI_API_KEY", None)
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=900)
    log = proc.stdout + proc.stderr
    failures = [line.strip() for line in log.splitlines() if "[LỖI]" in line]
    assert proc.returncode == 0, "\n".join(failures) or log[-4000:]
