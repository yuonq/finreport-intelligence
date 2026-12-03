"""Build the Power BI project (PBIP: TMDL semantic model + PBIR report) from the CSV star schema and measures.dax.

Run:  python analysis/powerbi/build_pbip.py
Open: analysis/powerbi/FinReport.pbip in Power BI Desktop, then Home > Refresh.

The data source is a parameter (DataFolder). By default it reads the CSV files from the public GitHub repository, so the
report opens on any machine; set it to a local folder (ending in a backslash) to use files on disk.
measures.dax stays the single source of the DAX measures: edit it and rerun this script.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
NAME = "FinReport"
SM = HERE / f"{NAME}.SemanticModel"
RP = HERE / f"{NAME}.Report"
REMOTE = "https://raw.githubusercontent.com/yuonq/finreport-intelligence/main/analysis/powerbi/data/"
THEME = "CY24SU10"
THEME_SRC = HERE / "theme" / f"{THEME}.json"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"

# column -> (TMDL dataType, M type, summarizeBy)
TEXT, INT, NUM = ("string", "type text", "none"), ("int64", "Int64.Type", "none"), ("double", "type number", "sum")
TYPES = {
    "dim_company": {"founded_year": INT},
    "dim_severity": {"severity_order": INT},
    "fact_company_year": {"fiscal_year": INT, "priority_rank": INT, **{c: TEXT for c in ("severity", "scenario", "health",
                                                                                            "alert_reason", "alert_reason_en", "company_id")}},
    "fact_labels": {"fiscal_year": INT, "exact_match": INT, "label_severity_order": INT, "engine_severity_order": INT},
}
NOT_SUMMED = {"risk_score", "revenue_growth_pct", "gross_margin_pct", "net_margin_pct", "roe_pct", "current_ratio_x",
              "debt_to_assets_pct", "interest_coverage_x", "dso_days", "inventory_days", "dpo_days", "cfo_to_net_income_x"}
FORMATS = [(r"%$", "0.0%"), (r"\(VND bn\)$", "#,0"), (r"\(pp\)$", "0.0"), (r"\(days\)$|Days$", "0.0"),
           (r"Risk Score$", "0.00"), (r"^(Companies|Critical Companies|Companies on Alert|Labelled Cases)$", "0"),
           (r"Precision$|Recall$", "0.00"), (r"\(CFO / Net Income\)$", "0.00")]


def q(name: str) -> str:
    """TMDL object name, quoted when needed."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def header(table: str) -> list[str]:
    with (DATA / f"{table}.csv").open(encoding="utf-8-sig") as f:
        return next(csv.reader(f))


def col_type(table, col):
    t = TYPES.get(table, {}).get(col)
    if t:
        return t
    if table.startswith("dim_") or table == "fact_labels" or col == "company_id":
        return TEXT
    return ("double", "type number", "none" if col in NOT_SUMMED else "sum")


def parse_measures() -> list[tuple[str, str]]:
    out, block = [], []
    for line in (HERE / "measures.dax").read_text(encoding="utf-8").splitlines() + [""]:
        if line.strip().startswith("//"):
            continue
        if line.strip():
            block.append(line.rstrip())
            continue
        if block:
            name, expr = block[0].split(" = ", 1) if " = " in block[0] else (block[0].rstrip(" ="), "")
            lines = ([expr] if expr.strip() else []) + block[1:]
            out.append((name.strip(), "\n".join(lines)))
            block = []
    return out


def fmt_for(name: str) -> str | None:
    return next((f for pat, f in FORMATS if re.search(pat, name)), None)


# ---------------------------------------------------------------- semantic model (TMDL)
def m_source(table: str, cols: list[str]) -> str:
    typed = ", ".join(f'{{"{c}", {col_type(table, c)[1]}}}' for c in cols)
    body = [
        "let",
        f'    Raw = if Text.StartsWith(DataFolder, "http") then Web.Contents(DataFolder & "{table}.csv") '
        f'else File.Contents(DataFolder & "{table}.csv"),',
        '    Source = Csv.Document(Raw, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Typed = Table.TransformColumnTypes(Promoted, {{{typed}}}, "en-US")',
        "in",
        "    Typed",
    ]
    return "\n".join("\t\t\t\t" + b for b in body)


SORT_BY = {("dim_severity", "severity"): "severity_order", ("fact_labels", "label_severity"): "label_severity_order",
           ("fact_labels", "engine_severity"): "engine_severity_order"}


def table_tmdl(table: str) -> str:
    cols = header(table)
    lines = [f"table {table}", ""]
    for c in cols:
        dt, _, summ = col_type(table, c)
        lines += [f"\tcolumn {q(c)}", f"\t\tdataType: {dt}", f"\t\tsummarizeBy: {summ}", f"\t\tsourceColumn: {c}"]
        if (table, c) in SORT_BY:
            lines.append(f"\t\tsortByColumn: {SORT_BY[table, c]}")
        if dt == "int64" and c.endswith("year"):
            lines.append("\t\tformatString: 0")
        lines.append("")
    lines += [f"\tpartition {table} = m", "\t\tmode: import", "\t\tsource =", m_source(table, cols), ""]
    return "\n".join(lines)


def measures_tmdl() -> str:
    lines = ["table _Measures", ""]
    for name, expr in parse_measures():
        ex = expr.splitlines()
        if len(ex) == 1:
            lines.append(f"\tmeasure {q(name)} = {ex[0].strip()}")
        else:
            lines.append(f"\tmeasure {q(name)} =")
            lines += ["\t\t\t" + x for x in ex]
        f = fmt_for(name)
        if f:
            lines.append(f"\t\tformatString: {f}")
        lines.append("")
    lines += ["\tcolumn Column", "\t\tdataType: int64", "\t\tisHidden", "\t\tsummarizeBy: none", "\t\tisNameInferred",
              "\t\tsourceColumn: [Column]", "",
              "\tpartition _Measures = calculated", "\t\tmode: import", '\t\tsource = ROW ( "Column", 0 )', ""]
    return "\n".join(lines)


DIM_YEAR = """table dim_year

\tcolumn fiscal_year
\t\tdataType: int64
\t\tformatString: 0
\t\tsummarizeBy: none
\t\tisNameInferred
\t\tsourceColumn: [fiscal_year]

\tpartition dim_year = calculated
\t\tmode: import
\t\tsource = DISTINCT ( SELECTCOLUMNS ( fact_company_year, "fiscal_year", fact_company_year[fiscal_year] ) )
"""

RELATIONSHIPS = [("fact_company_year", "company_id", "dim_company", "company_id"),
                 ("fact_company_year", "fiscal_year", "dim_year", "fiscal_year"),
                 ("fact_company_year", "severity", "dim_severity", "severity"),
                 ("fact_labels", "company_id", "dim_company", "company_id"),
                 ("fact_labels", "fiscal_year", "dim_year", "fiscal_year")]
TABLES = ["dim_company", "dim_severity", "fact_company_year", "fact_labels"]


def build_model() -> None:
    d = SM / "definition"
    (d / "tables").mkdir(parents=True, exist_ok=True)
    (SM / "definition.pbism").write_text(json.dumps({"version": "4.0", "settings": {}}, indent=2), encoding="utf-8")
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1600\n", encoding="utf-8")
    order = ["DataFolder", *TABLES]
    (d / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n"
        "\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        f"annotation PBI_QueryOrder = {json.dumps(order)}\n\n"
        + "".join(f"ref table {t}\n" for t in [*TABLES, "dim_year", "_Measures"]), encoding="utf-8")
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{REMOTE}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n',
        encoding="utf-8")
    for t in TABLES:
        (d / "tables" / f"{t}.tmdl").write_text(table_tmdl(t), encoding="utf-8")
    (d / "tables" / "dim_year.tmdl").write_text(DIM_YEAR, encoding="utf-8")
    (d / "tables" / "_Measures.tmdl").write_text(measures_tmdl(), encoding="utf-8")
    (d / "relationships.tmdl").write_text("".join(
        f"relationship {ft}_{fc}_{tt}\n\tfromColumn: {ft}.{fc}\n\ttoColumn: {tt}.{tc}\n\n" for ft, fc, tt, tc in RELATIONSHIPS),
        encoding="utf-8")


# ---------------------------------------------------------------- report (PBIR)
# Layout: 1280 × 720 canvas, 24 px margins, 16 px gutters. Light, minimal style in the app's palette: white cards with a
# thin border and soft shadow on a slate background, one accent colour per chart, severity colours only for severity.
W, H, MX, GAP = 1280, 720, 24, 16
INNER = W - 2 * MX
NAVY, COBALT, TEAL, GOLD = "#0A2540", "#1456F0", "#0D9488", "#E0A526"
INK2, MUTED, LINE, BG = "#344054", "#475569", "#E2E8F0", "#F1F5F9"
SEV_COLORS = {"CRITICAL": "#B42318", "HIGH": "#F79009", "MEDIUM": "#FDB022", "LOW": "#99E1D9"}
CUSTOM_THEME = "FinReport.json"


def lit(v):
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def color(hex_):
    return {"solid": {"color": lit(hex_)}}


def meas(name, label=None):
    p = {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}},
         "queryRef": f"_Measures.{name}", "nativeQueryRef": name}
    if label:
        p["displayName"] = label
    return p


def col(table, name, label=None):
    p = {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
         "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if label:
        p["displayName"] = label
    return p


def filt(table, column, value):
    v = f"{value}L" if isinstance(value, int) else "'" + str(value).replace("'", "''") + "'"
    return {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}},
                                                                         "Property": column}}],
                                            "Values": [[{"Literal": {"Value": v}}]]}}}]}


def gradient(measure, stops):
    """Conditional colour on a measure: 2 stops (min, max) or 3 stops (min, 0, max)."""
    m = {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": measure}}
    raw = lambda v: lit(v)["expr"]  # noqa: E731  (inside a FillRule the stops are bare literals)
    if len(stops) == 2:
        rule = {"linearGradient2": {"min": {"color": raw(stops[0])}, "max": {"color": raw(stops[1])},
                                    "nullColoringStrategy": {"strategy": raw("asZero")}}}
    else:
        rule = {"linearGradient3": {"min": {"color": raw(stops[0])},
                                    "mid": {"color": raw(stops[1]), "value": raw(0)},
                                    "max": {"color": raw(stops[2])},
                                    "nullColoringStrategy": {"strategy": raw("asZero")}}}
    return {"solid": {"color": {"expr": {"FillRule": {"Input": m, "FillRule": rule}}}}}


def visual(name, vtype, box, roles=None, title=None, subtitle=None, sort=None, objects=None, container=None):
    x, y, w, h = box
    v = {"visualType": vtype, "drillFilterOtherVisuals": True}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    if sort:
        field, direction = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": field["field"], "direction": direction}], "isDefaultSort": False}
    if objects:
        v["objects"] = objects
    vco = dict(container or {})
    if title:
        vco["title"] = [{"properties": {"show": lit(True), "text": lit(title)}}]
    if subtitle:
        vco["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle)}}]
    if vco:
        v["visualContainerObjects"] = vco
    return {"$schema": f"{SCHEMA}/visualContainer/1.0.0/schema.json", "name": name,
            "position": {"x": x, "y": y, "z": 0, "width": w, "height": h, "tabOrder": 0}, "visual": v}


def textbox(name, box, runs, card=False):
    """Text box; runs = [(text, size_pt, bold, colour)], one paragraph each."""
    paras = [{"textRuns": [{"value": t, "textStyle": {"fontSize": f"{s}pt", "fontWeight": "bold" if b else "normal",
                                                      "color": c, "fontFamily": "Segoe UI"}}]} for t, s, b, c in runs]
    container = {"padding": [{"properties": {"top": lit(16), "bottom": lit(16), "left": lit(18), "right": lit(18)}}]} if card else {"background": [{"properties": {"show": lit(False)}}],
                                    "border": [{"properties": {"show": lit(False)}}],
                                    "dropShadow": [{"properties": {"show": lit(False)}}]}
    return visual(name, "textbox", box, objects={"general": [{"properties": {"paragraphs": paras}}]}, container=container)


def page_header(title, subtitle):
    return textbox("header", (MX, 8, 820, 76), [(title, 18, True, NAVY), (subtitle, 10, False, MUTED)])


def slicer(name, box, table, column, label, value):
    return visual(name, "slicer", box, {"Values": [col(table, column, label)]}, objects={
        "data": [{"properties": {"mode": lit("Dropdown")}}],
        "selection": [{"properties": {"singleSelect": lit(True)}}],
        "general": [{"properties": {"filter": {"filter": filt(table, column, value)}}}]})


def card(name, box, measure, label=None, wrap=False):
    obj = {"categoryLabels": [{"properties": {"show": lit(True)}}], "labels": [{"properties": {"labelDisplayUnits": lit(1)}}]}
    if wrap:
        obj["wordWrap"] = [{"properties": {"show": lit(True)}}]
        obj["labels"] = [{"properties": {"fontSize": lit(12), "fontFamily": lit("Segoe UI")}}]
    return visual(name, "card", box, {"Values": [meas(measure, label)]}, objects=obj)


def row(n, y, h, widths=None):
    """n boxes across the inner width (equal, or proportional to widths)."""
    widths = widths or [1] * n
    free = INNER - GAP * (n - 1)
    out, x = [], MX
    for i, wt in enumerate(widths):
        w = round(free * wt / sum(widths)) if i < n - 1 else MX + INNER - x
        out.append((x, y, w, h))
        x += w + GAP
    return out


def sev_colors(table, column):
    return [{"properties": {"fill": color(c)},
             "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0,
                                                               "Left": {"Column": {"Expression": {"SourceRef": {"Entity": table}},
                                                                                   "Property": column}},
                                                               "Right": {"Literal": {"Value": f"'{s}'"}}}}}]}}
            for s, c in SEV_COLORS.items()]


TOP, KPI_H = 88, 100
BODY = TOP + KPI_H + GAP            # 204
BOTTOM = H - MX                     # 696


def pages() -> list[dict]:
    yr = lambda: slicer("year", (W - MX - 200, 12, 200, 68), "dim_year", "fiscal_year", "Fiscal year", 2025)  # noqa: E731
    k1 = row(5, TOP, KPI_H)
    c1 = row(2, BODY, BOTTOM - BODY, [1, 1])
    p1 = {"name": "overview", "displayName": "Industry overview", "visuals": [
        page_header("Industry overview", "12 building-materials companies · VND billion · synthetic data"), yr(),
        *[card(f"card{i}", b, m) for i, (b, m) in enumerate(zip(k1, [
            "Revenue (VND bn)", "Revenue YoY %", "Net Margin %", "Companies on Alert", "Critical Companies"]))],
        visual("trend", "lineClusteredColumnComboChart", c1[0],
               {"Category": [col("dim_year", "fiscal_year", "Year")], "Y": [meas("Revenue (VND bn)", "Revenue (VND bn)")],
                "Y2": [meas("Net Margin %", "Net margin")]},
               title="Revenue and net margin", subtitle="All years, not filtered by the year slicer",
               objects={"dataPoint": [{"properties": {"fill": color(COBALT)}}],
                        "lineStyles": [{"properties": {"strokeWidth": lit(3)}}]}),
        visual("gap", "clusteredBarChart", c1[1],
               {"Category": [col("dim_company", "company_name", "Company")],
                "Y": [meas("Gross Margin Gap vs Median (pp)", "Gap (pp)")]},
               title="Gross margin vs industry median", subtitle="Percentage points, selected year",
               sort=(meas("Gross Margin Gap vs Median (pp)"), "Descending"),
               objects={"dataPoint": [{"properties": {"fill": gradient("Gross Margin Gap vs Median (pp)",
                                                                       ["#B42318", "#CBD5E1", TEAL])},
                                       "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
                        "labels": [{"properties": {"show": lit(True)}}]}),
    ], "no_filter": [("year", "trend")]}

    k2 = row(3, TOP, KPI_H, [2, 1, 1])
    m2 = row(2, BODY, 268, [1, 1])
    q2 = (MX, BODY + 268 + GAP, INNER, BOTTOM - (BODY + 268 + GAP))
    p2 = {"name": "risk", "displayName": "Risk monitor", "visuals": [
        page_header("Risk monitor", "Engine output: risk score 0–1, severity and review priority"), yr(),
        card("top", k2[0], "Top Priority Company", "Review first (selected year)"),
        card("alerts", k2[1], "Companies on Alert"),
        card("rate", k2[2], "Alert Rate %"),
        visual("heat", "pivotTable", m2[0],
               {"Rows": [col("dim_company", "company_name", "Company")], "Columns": [col("dim_year", "fiscal_year", "Year")],
                "Values": [meas("Avg Risk Score", "Risk score")]},
               title="Risk score by company and year", subtitle="Darker = higher risk",
               objects={"values": [{"properties": {"backColor": gradient("Avg Risk Score", ["#F8FAFC", "#B42318"])},
                                    "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                                 "metadata": "_Measures.Avg Risk Score"}}]}),
        visual("mix", "columnChart", m2[1],
               {"Category": [col("dim_year", "fiscal_year", "Year")], "Series": [col("dim_severity", "severity", "Severity")],
                "Y": [meas("Companies", "Companies")]},
               title="Companies by severity", subtitle="All years",
               objects={"dataPoint": sev_colors("dim_severity", "severity")}),
        visual("queue", "tableEx", q2,
               {"Values": [col("fact_company_year", c, lab) for c, lab in (
                   ("priority_rank", "Priority"), ("company_id", "Company"), ("severity", "Severity"),
                   ("scenario", "Scenario"), ("risk_score", "Risk"), ("alert_reason_en", "Why (engine commentary)"))]},
               title="Review queue", subtitle="Selected year, ordered by priority",
               sort=(col("fact_company_year", "priority_rank"), "Ascending")),
    ], "no_filter": [("year", "heat"), ("year", "mix")]}

    l3 = [b for r in (row(2, BODY, 238), row(2, BODY + 238 + GAP, BOTTOM - (BODY + 238 + GAP))) for b in r]
    p3 = {"name": "company", "displayName": "Company profile", "visuals": [
        page_header("Company profile", "Working capital, cash conversion and leverage, 2021–2025"),
        slicer("co", (W - MX - 380, 12, 380, 68), "dim_company", "company_name", "Company",
               "Đại Thành Construction Materials JSC"),
        card("reason", (MX, TOP, INNER, KPI_H), "Latest Alert Reason", "Latest engine commentary", wrap=True),
        *[visual(f"line{i}", "lineChart", b, {"Category": [col("dim_year", "fiscal_year", "Year")], "Y": [meas(m, lab)]},
                 title=t, objects={"dataPoint": [{"properties": {"fill": color(c)},   # per-series colour needs the selector
                                                  "selector": {"metadata": f"_Measures.{m}"}}],
                                   "lineStyles": [{"properties": {"strokeWidth": lit(3), "showMarker": lit(True)}}],
                                   "labels": [{"properties": {"show": lit(True)}}]})
          for i, (b, (m, lab, t, c)) in enumerate(zip(l3, [
              ("Avg DSO (days)", "DSO (days)", "Days sales outstanding", COBALT),
              ("Avg Inventory Days", "Inventory days", "Inventory days", TEAL),
              ("Cash Conversion (CFO / Net Income)", "CFO / net income", "Cash conversion (CFO / net income)", GOLD),
              ("Avg Debt to Assets %", "Debt / assets", "Debt to assets", NAVY)]))],
    ], "no_filter": []}

    k4 = row(4, TOP, KPI_H)
    LEFT = 520
    conf_box = (MX, BODY, LEFT, 292)
    note_box = (MX, BODY + 292 + GAP, LEFT, BOTTOM - (BODY + 292 + GAP))
    cases_box = (MX + LEFT + GAP, BODY, INNER - LEFT - GAP, BOTTOM - BODY)
    p4 = {"name": "quality", "displayName": "Model quality", "visuals": [
        page_header("Model quality", "Engine vs the 18 labelled company-years"),
        *[card(f"q{i}", b, m) for i, (b, m) in enumerate(zip(k4, [
            "Labelled Cases", "Alert Precision", "Alert Recall", "Exact Severity Match %"]))],
        visual("confusion", "pivotTable", conf_box,
               {"Rows": [col("fact_labels", "label_severity", "Labelled severity")],
                "Columns": [col("fact_labels", "engine_severity", "Engine severity")],
                "Values": [meas("Labelled Cases", "Cases")]},
               title="Labelled vs engine severity", subtitle="Counts on the diagonal are exact matches",
               objects={"values": [{"properties": {"fontSize": lit(13)}}],
                        "columnHeaders": [{"properties": {"fontSize": lit(11)}}],
                        "rowHeaders": [{"properties": {"fontSize": lit(11)}}]}),
        visual("cases", "tableEx", cases_box,
               {"Values": [col("dim_company", "company_name", "Company"), col("fact_labels", "fiscal_year", "Year"),
                           col("fact_labels", "label_scenario", "Labelled scenario"),
                           col("fact_labels", "label_severity", "Label"), col("fact_labels", "engine_severity", "Engine")]},
               title="The 18 labelled cases", subtitle="Label from the dataset vs the engine's severity",
               sort=(col("fact_labels", "label_severity"), "Descending")),
        textbox("note", note_box, [
            ("How to read these numbers", 12, True, NAVY),
            ("In-sample: thresholds were designed on these 18 labels, so 1.00 is an upper bound.", 10, False, INK2),
            ("Out-of-sample: 50 newly generated datasets, thresholds frozen, 881 labels.", 10, False, INK2),
            ("Precision 1.00 · recall 0.96 · F1 0.98 · high-risk cases caught 96 %.", 10, True, NAVY),
            ("Simple baselines reach F1 0.63–0.76 on the same data.", 10, False, INK2),
            ("Source: tools/holdout_study.py, outputs/holdout.json", 9, False, MUTED)], card=True),
    ], "no_filter": []}
    return [p1, p2, p3, p4]


def theme() -> dict:
    """Custom theme layered on the base theme: palette, type scale and container style for every visual."""
    def c(h):
        return {"solid": {"color": h}}
    title = {"show": True, "fontColor": c(NAVY), "fontSize": 12, "fontFamily": "Segoe UI Semibold", "alignment": "left"}
    return {
        "name": "FinReport",
        "dataColors": [COBALT, TEAL, GOLD, NAVY, "#06B6D4", "#F59E0B", "#667085", "#B42318"],
        "foreground": NAVY, "foregroundNeutralSecondary": MUTED, "foregroundNeutralTertiary": "#98A2B3",
        "background": "#FFFFFF", "backgroundLight": BG, "backgroundNeutral": LINE,
        "tableAccent": COBALT, "good": "#027A48", "neutral": "#FDB022", "bad": "#B42318",
        "hyperlink": COBALT, "visitedHyperlink": NAVY,
        "textClasses": {
            "callout": {"fontSize": 24, "fontFace": "Segoe UI Semibold", "color": NAVY},
            "title": {"fontSize": 12, "fontFace": "Segoe UI Semibold", "color": NAVY},
            "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": NAVY},
            "label": {"fontSize": 10, "fontFace": "Segoe UI", "color": MUTED},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": True, "color": c("#FFFFFF"), "transparency": 0}],
                "border": [{"show": True, "color": c(LINE), "radius": 10}],
                "dropShadow": [{"show": True, "color": c(NAVY), "transparency": 93, "position": "Outer", "preset": "Custom",
                                "shadowSpread": 0, "shadowBlur": 10, "angle": 90, "shadowDistance": 2}],
                "padding": [{"top": 10, "bottom": 10, "left": 14, "right": 14}],
                "title": [title],
                "subTitle": [{"show": False, "fontColor": c(MUTED), "fontSize": 9, "fontFamily": "Segoe UI"}],
                "categoryAxis": [{"showAxisTitle": False, "labelColor": c(MUTED), "fontSize": 9, "gridlineShow": False}],
                "valueAxis": [{"showAxisTitle": False, "labelColor": c(MUTED), "fontSize": 9,
                               "gridlineColor": c(LINE), "gridlineStyle": "dotted"}],
                "legend": [{"show": True, "position": "Top", "labelColor": c(MUTED), "fontSize": 9}],
                "labels": [{"color": c(INK2), "fontSize": 9}],
            }},
            "page": {"*": {"background": [{"color": c(BG), "transparency": 0}],
                           "outspace": [{"color": c(BG), "transparency": 0}]}},
            "card": {"*": {"title": [{"show": False}],
                           "labels": [{"color": c(NAVY), "fontSize": 24, "fontFamily": "Segoe UI Semibold"}],
                           "categoryLabels": [{"show": True, "color": c(MUTED), "fontSize": 10, "fontFamily": "Segoe UI"}]}},
            "slicer": {"*": {"title": [{"show": False}], "padding": [{"top": 6, "bottom": 6, "left": 12, "right": 12}],
                             "header": [{"fontColor": c(MUTED), "textSize": 9, "fontFamily": "Segoe UI"}],
                             "items": [{"fontColor": c(NAVY), "textSize": 11, "fontFamily": "Segoe UI Semibold"}]}},
            "textbox": {"*": {"title": [{"show": False}], "padding": [{"top": 4, "bottom": 4, "left": 4, "right": 4}]}},
            "pivotTable": {"*": {
                "grid": [{"gridVertical": False, "gridHorizontal": True, "gridHorizontalColor": c(LINE), "rowPadding": 4}],
                "columnHeaders": [{"fontColor": c(MUTED), "backColor": c("#F8FAFC"), "fontFamily": "Segoe UI Semibold"}],
                "rowHeaders": [{"fontColor": c(NAVY), "fontFamily": "Segoe UI"}],
                "values": [{"fontColor": c(NAVY), "fontFamily": "Segoe UI"}]}},
            "tableEx": {"*": {
                "grid": [{"gridVertical": False, "gridHorizontal": True, "gridHorizontalColor": c(LINE), "rowPadding": 4}],
                "columnHeaders": [{"fontColor": c(MUTED), "backColor": c("#F8FAFC"), "fontFamily": "Segoe UI Semibold"}],
                "values": [{"fontColor": c(NAVY), "fontFamily": "Segoe UI", "wordWrap": False}]}},
        },
    }


def build_report(only: str | None = None) -> None:
    if RP.exists():
        shutil.rmtree(RP)
    d = RP / "definition"
    (d / "pages").mkdir(parents=True)
    w = lambda p, obj: (p.parent.mkdir(parents=True, exist_ok=True),  # noqa: E731
                        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"))
    w(RP / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    w(d / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    w(d / "report.json", {
        "$schema": f"{SCHEMA}/report/1.0.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": THEME, "reportVersionAtImport": "5.59", "type": "SharedResources"},
            "customTheme": {"name": CUSTOM_THEME, "reportVersionAtImport": "5.59", "type": "RegisteredResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": THEME, "path": f"BaseThemes/{THEME}.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": CUSTOM_THEME, "path": CUSTOM_THEME, "type": "CustomTheme"}]}],
    })
    base_dst = RP / "StaticResources" / "SharedResources" / "BaseThemes" / f"{THEME}.json"
    base_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(THEME_SRC, base_dst)
    w(RP / "StaticResources" / "RegisteredResources" / CUSTOM_THEME, theme())
    ps = [pg for pg in pages() if only in (None, pg["name"])]   # only: write a single page (screenshots)
    w(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                   "pageOrder": [p["name"] for p in ps], "activePageName": ps[0]["name"]})
    for p in ps:
        page = {"$schema": f"{SCHEMA}/page/1.0.0/schema.json", "name": p["name"], "displayName": p["displayName"],
                "displayOption": "FitToPage", "height": H, "width": W}
        if p["no_filter"]:
            page["visualInteractions"] = [{"source": s, "target": t, "type": "NoFilter"} for s, t in p["no_filter"]]
        w(d / "pages" / p["name"] / "page.json", page)
        for v in p["visuals"]:
            w(d / "pages" / p["name"] / "visuals" / v["name"] / "visual.json", v)


def main() -> None:
    import sys
    args = sys.argv[1:]
    global REMOTE
    if "--local" in args:            # read the CSVs from this checkout instead of GitHub (before they are pushed)
        REMOTE = str(DATA).replace("/", "\\") + "\\"
        args.remove("--local")
    build_model()
    build_report(args[0] if args else None)   # optional page name: build only that page (used for screenshots)
    (HERE / f"{NAME}.pbip").write_text(json.dumps(
        {"version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}},
        indent=2), encoding="utf-8")
    print(f"Wrote {HERE / (NAME + '.pbip')} ({len(parse_measures())} measures)")


if __name__ == "__main__":
    main()
