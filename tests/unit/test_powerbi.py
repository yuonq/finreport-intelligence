"""Power BI project generator: measures parse, every visual field exists in the model, DAX avoids reserved names."""
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_pbip", ROOT / "analysis" / "powerbi" / "build_pbip.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


def test_measures_parse():
    names = [n for n, _ in B.parse_measures()]
    assert len(names) == len(set(names)) == 24
    assert {"Alert Precision", "Alert Recall", "Latest Alert Reason"} <= set(names)


def test_dax_variables_avoid_reserved_words():
    # "fn" broke Alert Recall in Power BI Desktop ("The syntax for 'fn' is incorrect")
    reserved = {"fn", "var", "return", "true", "false", "not", "in", "order", "by", "asc", "desc", "define", "evaluate"}
    for name, expr in B.parse_measures():
        for v in re.findall(r"\bVAR\s+(\w+)", expr, flags=re.I):
            assert v.lower() not in reserved, f"{name}: VAR {v}"


def test_every_visual_field_exists():
    measures = {n for n, _ in B.parse_measures()}
    columns = {t: set(B.header(t)) for t in B.TABLES}
    columns["dim_year"] = {"fiscal_year"}
    text = json.dumps(B.pages())
    for m in re.findall(r'"Entity": "_Measures"\}\}, "Property": "([^"]+)"', text):
        assert m in measures, m
    for t, c in re.findall(r'"Entity": "(dim_\w+|fact_\w+)"\}\}, "Property": "([^"]+)"', text):
        assert c in columns[t], f"{t}.{c}"


def test_layout_stays_on_canvas():
    for p in B.pages():
        for v in p["visuals"]:
            pos = v["position"]
            assert pos["x"] >= 0 and pos["y"] >= 0, v["name"]
            assert pos["x"] + pos["width"] <= B.W and pos["y"] + pos["height"] <= B.H, (p["name"], v["name"])
