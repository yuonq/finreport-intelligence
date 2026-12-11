"""Warehouse bronze layer (warehouse/load_bronze.py): CSV landed as Parquet, figures unchanged, lineage added."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

duckdb = pytest.importorskip("duckdb")   # warehouse deps are optional: skipped where they are not installed

import load_bronze as LB  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LINEAGE = ["_source_dataset", "_source_file", "_file_sha256", "_loaded_at"]


@pytest.fixture(scope="module")
def bronze(tmp_path_factory) -> tuple[Path, dict]:
    out = tmp_path_factory.mktemp("bronze")
    return out, LB.load_bronze(ROOT, out)


def _pq(out: Path, table: str, src: str) -> pd.DataFrame:
    return duckdb.sql(f"SELECT * FROM read_parquet('{(out / table / f'source={src}' / 'data.parquet').as_posix()}')").df()


def test_row_counts(bronze) -> None:
    _, manifest = bronze
    assert manifest["income_statement/real"]["rows"] == 1116
    assert manifest["income_statement/history"]["rows"] == 1644
    assert manifest["income_statement/universe"]["rows"] == 8707
    assert manifest["quarterly/real"]["rows"] == 7225


def test_manifest_written(bronze) -> None:
    out, manifest = bronze
    assert json.loads((out / "_manifest.json").read_text(encoding="utf-8")) == manifest


def test_bom_stripped(bronze) -> None:
    out, manifest = bronze
    for key in manifest:
        table, src = key.split("/")
        first = _pq(out, table, src).columns[0]
        assert "﻿" not in first, key
        assert first in ("company_id", "event_id"), key


def test_lineage_columns(bronze) -> None:
    out, _ = bronze
    df = _pq(out, "balance_sheet", "universe")
    for col in LINEAGE:
        assert col in df.columns and df[col].notna().all(), col
    assert not df["_source_file"].str.contains("\\\\", regex=False).any()
    assert set(df["_source_dataset"]) == {"datapack_universe"}


def test_values_unchanged(bronze) -> None:
    out, _ = bronze
    csv = pd.read_csv(ROOT / "datapack_real/data/income_statement.csv", encoding="utf-8-sig")
    pq = _pq(out, "income_statement", "real")
    assert pq["revenue_vnd_mn"].astype(float).sum() == csv["revenue_vnd_mn"].astype(float).sum()
    assert pq["net_income_vnd_mn"].isna().sum() == csv["net_income_vnd_mn"].isna().sum()


def test_rerun_idempotent(tmp_path) -> None:
    LB.load_bronze(ROOT, tmp_path)
    again = LB.load_bronze(ROOT, tmp_path)
    assert len(_pq(tmp_path, "cashflow", "history")) == again["cashflow/history"]["rows"] == 1644


def test_engine_ratios(tmp_path) -> None:
    assert LB.export_engine_ratios(ROOT, tmp_path) == 1116
    df = _pq(tmp_path, "engine_ratios", "real")
    num = df.select_dtypes("number").drop(columns="fiscal_year")
    assert list(num.columns) == LB.RATIOS
    assert not num.isin([float("inf"), float("-inf")]).any().any()
