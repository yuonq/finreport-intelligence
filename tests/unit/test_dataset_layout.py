"""The app finds every optional dataset file by glob pattern; a renamed file must not silently disable a KPI."""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def app_data(datapack: Path) -> dict:
    import core as C

    return C.run_all(datapack)


def test_every_optional_file_is_found(app_data: dict) -> None:
    missing = [k for k, found in app_data["has"].items() if not found]
    assert not missing, f"bundled dataset files not found by the app: {missing}"


def test_qa_is_graded_against_answer_key(app_data: dict) -> None:
    graded = app_data["qa_graded"]
    assert graded is not None and len(graded) == 30
    assert graded["correct"].all()


def test_robustness_results_match_bundled_dataset(datapack: Path) -> None:
    """The KPI screen shows the robustness study only when its fingerprint matches; it must match on every OS."""
    import json

    import core as C

    saved = json.loads((datapack.parent / "outputs" / "robustness.json").read_text(encoding="utf-8"))
    assert saved["fingerprint"] == C.fingerprint(datapack)
