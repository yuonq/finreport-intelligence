"""Cấu hình pytest dùng chung: đường dẫn module và fixture chạy engine một lần cho cả phiên."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
DATAPACK = ROOT / "datapack"
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "finreport")]


@pytest.fixture(scope="session")
def datapack() -> Path:
    return DATAPACK


@pytest.fixture(scope="session")
def raw() -> dict[str, pd.DataFrame]:
    import metrics as M

    return M.load(DATAPACK / "data")


@pytest.fixture(scope="session")
def engine() -> dict:
    """Chạy toàn bộ pipeline (Calculate → Verify → Explain) trên bộ dữ liệu mẫu."""
    import pipeline as P

    out, audit, validation, features, signals, comp, total_ms = P.run(DATAPACK)
    return {"out": out, "audit": audit, "validation": validation, "features": features,
            "signals": signals, "comp": comp, "total_ms": total_ms}


@pytest.fixture(scope="session")
def sample(datapack):
    def read(name: str) -> pd.DataFrame:
        return pd.read_csv(datapack / "reference" / name, encoding="utf-8-sig")
    return read
