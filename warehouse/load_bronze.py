"""Bronze layer: land the committed real datasets as Parquet, one file per table and source, with lineage columns.

    python warehouse/load_bronze.py

Writes to warehouse/bronze, the one place the dbt sources read (models/staging/_sources.yml).
Layout: warehouse/bronze/<table>/source=<real|history|universe>/data.parquet (Hive partitioning, read by dbt), plus
warehouse/bronze/_manifest.json with the row count, source file and SHA-256 of every file landed.
Figures are not changed: DuckDB reads each CSV (UTF-8 with BOM) and writes it back as Parquet with four extra
columns: _source_dataset, _source_file, _file_sha256, _loaded_at (one UTC timestamp per run).
Each run replaces the partitions it writes, so running it twice never duplicates rows.

The engine's ratios for datapack_real are exported as well (engine_ratios/source=real), so a dbt test can check that
the SQL formulas in the gold layer match the Python engine.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[1]

SOURCES = {"real": "datapack_real", "history": "datapack_history", "universe": "datapack_universe"}
TABLES = {
    "company_info": "data/company_info.csv",
    "income_statement": "data/income_statement.csv",
    "balance_sheet": "data/balance_sheet.csv",
    "cashflow": "data/cashflow.csv",
    "financial_notes": "data/financial_notes.csv",
    "risk_labels": "reference/risk_labels.csv",
    "risk_events": "reference/risk_events.csv",
}
QUARTERLY = ("quarterly", "real", "quarterly/quarterly.csv")   # (table, source, path inside the source dataset)
RATIOS = ["current_ratio_x", "debt_to_equity_x", "net_margin_pct", "cfo_to_net_income_x", "interest_coverage_x"]


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _partition(out_dir: Path, table: str, src: str) -> Path:
    part = out_dir / table / f"source={src}"
    if part.exists():
        shutil.rmtree(part)
    part.mkdir(parents=True)
    return part / "data.parquet"


def _land(con: duckdb.DuckDBPyConnection, repo_root: Path, out_dir: Path, table: str, src: str, rel: str,
          loaded_at: str) -> dict:
    csv = repo_root / SOURCES[src] / rel
    source_file = f"{SOURCES[src]}/{rel}"
    sha = hashlib.sha256(csv.read_bytes()).hexdigest()
    target = _partition(out_dir, table, src)
    con.execute(
        f"COPY (SELECT *, {_sql_str(SOURCES[src])} AS _source_dataset, {_sql_str(source_file)} AS _source_file, "
        f"{_sql_str(sha)} AS _file_sha256, TIMESTAMP {_sql_str(loaded_at)} AS _loaded_at "
        f"FROM read_csv({_sql_str(csv.as_posix())}, header = true)) "
        f"TO {_sql_str(target.as_posix())} (FORMAT parquet)")
    rows = con.execute(f"SELECT count(*) FROM read_parquet({_sql_str(target.as_posix())})").fetchone()[0]
    return {"rows": int(rows), "sha256": sha, "source_file": source_file}


def load_bronze(repo_root: Path, out_dir: Path) -> dict:
    """Land every table of every source; write and return the manifest {"<table>/<source>": {...}}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    loaded_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    manifest = {}
    with duckdb.connect() as con:
        for src in SOURCES:
            for table, rel in TABLES.items():
                manifest[f"{table}/{src}"] = _land(con, repo_root, out_dir, table, src, rel, loaded_at)
        table, src, rel = QUARTERLY
        manifest[f"{table}/{src}"] = _land(con, repo_root, out_dir, table, src, rel, loaded_at)
    (out_dir / "_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def export_engine_ratios(repo_root: Path, out_dir: Path) -> int:
    """Write the Python engine's ratios for datapack_real (non-finite values as NULL); return the row count."""
    from finreport import metrics as M

    ratios = M.compute(M.load(repo_root / SOURCES["real"] / "data"))[["company_id", "fiscal_year", *RATIOS]]
    ratios = ratios.replace([np.inf, -np.inf], np.nan)
    target = _partition(out_dir, "engine_ratios", "real")
    with duckdb.connect() as con:
        con.register("ratios", ratios)
        con.execute(f"COPY ratios TO {_sql_str(target.as_posix())} (FORMAT parquet)")
    return len(ratios)


if __name__ == "__main__":
    out = ROOT / "warehouse" / "bronze"
    m = load_bronze(ROOT, out)
    n = export_engine_ratios(ROOT, out)
    print(f"bronze: {len(m)} files, {sum(v['rows'] for v in m.values())} rows; engine ratios: {n} rows -> {out}")
