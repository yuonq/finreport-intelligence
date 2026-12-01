"""The SQL analysis layer must run on the bundled dataset and agree with the engine's own KPIs."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
import run_analysis as R  # noqa: E402


@pytest.fixture(scope="module")
def con(datapack: Path):
    c = R.build_db(datapack)
    yield c
    c.close()


@pytest.fixture(scope="module")
def results(con) -> dict:
    return {r["name"]: r for r in R.run_queries(con)}


def test_every_query_runs_and_is_documented(results: dict) -> None:
    assert len(results) == 10
    for name, r in results.items():
        assert r["question"] and r["insight"], f"{name}: missing Question/Insight header"
        assert not r["result"].empty, f"{name}: empty result"


def test_sql_confusion_matrix_matches_kpi(results: dict, engine: dict, sample) -> None:
    import kpi as KP

    ours = KP.alert_eval(engine["out"], engine["features"], sample("scenario_labels.csv"))["ours"]["alert_detection"]
    row = results["09_engine_vs_labels"]["result"].iloc[0]
    assert (row.tp, row.fp, row.fn) == (ours["tp"], ours["fp"], ours["fn"])


def test_powerbi_export(con, tmp_path: Path) -> None:
    R.export_powerbi(con, tmp_path)
    files = {p.stem for p in tmp_path.glob("*.csv")}
    assert files == {"dim_company", "dim_severity", "fact_company_year", "fact_labels"}
