"""Questions about a quarter, a half year or nine months (finreport/periods.py, chatbot.period, llm so_lieu_ky)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from finreport import periods as PR

ROOT = Path(__file__).resolve().parents[2]
REAL = ROOT / "datapack_real"


def _df() -> pd.DataFrame:
    rows = []
    for y, revs in ((2024, [100, 110, 120, 130]), (2025, [150, 160, 170])):
        for q, rev in enumerate(revs, 1):
            rows.append(dict(company_id="C001", fiscal_year=y, quarter=q, revenue_vnd_mn=float(rev),
                             gross_profit_vnd_mn=rev * 0.2, net_income_vnd_mn=rev * 0.1,
                             net_cash_from_operating_activities_vnd_mn=rev * 0.05, capital_expenditure_vnd_mn=-2.0,
                             total_assets_vnd_mn=1000.0 + 10 * (y - 2024) * 4 + q, short_term_debt_vnd_mn=5.0,
                             long_term_debt_vnd_mn=7.0, beginning_cash_vnd_mn=float(q), ending_cash_vnd_mn=float(q + 1)))
    rows.append(dict(company_id="C002", fiscal_year=2025, quarter=1, revenue_vnd_mn=500.0, gross_profit_vnd_mn=50.0,
                     net_income_vnd_mn=5.0, total_assets_vnd_mn=9.0))
    rows.append(dict(company_id="C002", fiscal_year=2025, quarter=2, revenue_vnd_mn=600.0, gross_profit_vnd_mn=60.0,
                     net_income_vnd_mn=6.0, total_assets_vnd_mn=9.0))
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def qt() -> PR.Quarterly:
    return PR.Quarterly(_df(), {"total_assets_vnd_mn", "short_term_debt_vnd_mn", "long_term_debt_vnd_mn"})


@pytest.mark.parametrize("text,kind,qs,year", [
    ("doanh thu 6 thang dau nam 2025 cua fpt", "span", (1, 2), 2025),
    ("loi nhuan nua dau nam 2024", "span", (1, 2), 2024),
    ("doanh thu ban nien", "span", (1, 2), None),
    ("doanh thu 9 thang dau nam 2026", "span", (1, 2, 3), 2026),
    ("lnst quy 3 / 2026 cua hpg", "span", (3,), 2026),
    ("lnst q2 2025", "span", (2,), 2025),
    ("doanh thu quy iv nam 2024", "span", (4,), 2024),
    ("doanh thu 6 thang cuoi nam 2024", "span", (3, 4), 2024),
    ("doanh thu 4 quy gan nhat", "ttm", (), None),
    ("doanh thu tung quy nam 2025", "by_quarter", (), 2025),
])
def test_parse(text, kind, qs, year) -> None:
    p = PR.parse(text)
    assert p is not None and (p.kind, p.quarters, p.year) == (kind, qs, year)


@pytest.mark.parametrize("text", ["doanh thu nam 2025 cua fpt", "roe cua c001", "quy mo doanh nghiep", "dso qua cac nam"])
def test_fiscal_year_questions_are_not_periods(text) -> None:
    assert PR.parse(text) is None


def test_flows_sum_balances_take_period_end(qt) -> None:
    keys, y = qt.resolve(PR.Period("span", (1, 2), 2025), "C001")
    assert (keys, y) == ([20251, 20252], 2025)
    assert qt.value("C001", "revenue_vnd_mn", keys)["value"] == 310.0
    assert qt.value("C001", "total_assets_vnd_mn", keys)["value"] == 1042.0
    assert qt.value("C001", "beginning_cash_vnd_mn", keys)["value"] == 1.0
    assert qt.value("C001", "ending_cash_vnd_mn", keys)["value"] == 3.0
    assert qt.value("C001", "total_debt_vnd_mn", keys)["value"] == 12.0
    assert qt.value("C001", "free_cash_flow_vnd_mn", keys)["value"] == pytest.approx(310 * 0.05 - 4)
    assert qt.value("C001", "gross_margin_pct", keys)["value"] == pytest.approx(20.0)
    assert qt.value("C001", "revenue_vnd_mn", qt.prior(keys))["value"] == 210.0


def test_incomplete_period_is_not_filled_in(qt) -> None:
    keys, _ = qt.resolve(PR.Period("span", (3, 4), 2025), "C001")
    v = qt.value("C001", "revenue_vnd_mn", keys)
    assert v["value"] is None and v["missing"] == [20254]


def test_default_year_is_latest_complete_one(qt) -> None:
    assert qt.resolve(PR.Period("span", (1, 2, 3, 4), None), "C001") == ([20241, 20242, 20243, 20244], 2024)
    assert qt.resolve(PR.Period("span", (1, 2, 3), None), "C001")[1] == 2025
    assert qt.resolve(PR.Period("ttm"), "C001")[0] == [20244, 20251, 20252, 20253]
    assert qt.resolve(PR.Period("span", (), None), "C001")[0] == [20253]       # «quý gần nhất»


def test_rank(qt) -> None:
    tb = qt.rank("revenue_vnd_mn", [20251, 20252])
    assert tb.company_id.tolist() == ["C002", "C001"] and tb.value.tolist() == [1100.0, 310.0]


@pytest.fixture(scope="module")
def bot(qt):
    import core as C
    from finreport.chatbot import ChatBot
    D = C.run_all(ROOT / "datapack")
    return ChatBot(C.A.Asker(C.QA.QAEngine(ROOT / "datapack"), D["out"]), D["full"], D["th"], qt)


def _txt(a: dict) -> str:
    tab = a.get("table")
    return " ".join([a["title"], *a["lines"], *a["notes"]]) + (tab.to_string() if tab is not None else "")


def test_chatbot_half_year(bot) -> None:
    a, ctx = bot.respond("Doanh thu 6 tháng đầu năm 2025 của C001")
    assert a["intent"] == "PERIOD" and "310 triệu VND" in a["lines"][0] and "+47,6%" in a["lines"][0], _txt(a)
    a, _ = bot.respond("còn quý 1 thì sao", ctx)
    assert a["intent"] == "PERIOD" and "150 triệu VND" in a["lines"][0], _txt(a)


def test_chatbot_period_answers(bot) -> None:
    a, _ = bot.respond("Doanh nghiệp nào có doanh thu quý 2/2025 cao nhất")
    assert a["intent"] == "PERIOD" and "C002" in a["lines"][0], _txt(a)
    a, _ = bot.respond("ROE quý 2/2025 của C001")
    assert a["intent"] == "PERIOD" and "chỉ có theo năm" in a["title"], _txt(a)
    a, _ = bot.respond("Doanh thu 6 tháng cuối năm 2025 của C001")
    assert "Thiếu quý 4/2025" in a["lines"][0], _txt(a)
    a, _ = bot.respond("Kết quả kinh doanh 9 tháng đầu năm 2025 của C001")
    assert a["table"] is not None and len(a["table"]) == 4, _txt(a)


def test_fiscal_year_question_unchanged(bot) -> None:
    a, _ = bot.respond("Doanh thu năm 2024 của C001")
    assert a["intent"] != "PERIOD"


def test_without_quarterly_data_says_so() -> None:
    import core as C
    from finreport.chatbot import ChatBot
    D = C.run_all(ROOT / "datapack")
    b = ChatBot(C.A.Asker(C.QA.QAEngine(ROOT / "datapack"), D["out"]), D["full"], D["th"])
    a, _ = b.respond("Doanh thu 6 tháng đầu năm 2025 của C001")
    assert a["intent"] == "PERIOD" and "chỉ có số liệu theo năm" in a["title"]


def test_llm_period_tool(bot) -> None:
    from finreport import llm as LLM
    ext = LLM.Extended(bot, "fake-key", post=lambda *a, **k: None)
    used = []
    d = json.loads(ext.tool("so_lieu_ky", {"company_id": "C001", "chi_tieu": "doanh_thu", "ky": "6T_DAU", "nam": 2025}, used))
    assert d["gia_tri"] == "310 triệu VND" and d["cung_ky_nam_truoc"] == "210 triệu VND" and d["thay_doi_so_cung_ky"] == "+47,6%"
    assert len(d["tung_quy"]) == 2 and used
    assert "so_lieu_ky" in ext.system and "so_lieu_ky" in [f["name"] for f in ext.tools[0]["functionDeclarations"]]
    assert "không hợp lệ" in ext.tool("so_lieu_ky", {"company_id": "C001", "chi_tieu": "x", "ky": "Q1"}, [])


@pytest.mark.skipif(not (REAL / "quarterly" / "quarterly.csv").exists(), reason="quarterly data not built")
def test_real_quarterly_agrees_with_annual() -> None:
    rep = json.loads((REAL / "metadata" / "quarterly_report.json").read_text(encoding="utf-8"))
    assert rep["companies"] >= 270
    # floors a little below the measured agreement (unaudited quarters vs audited year; see tools/build_quarterly.py)
    floor = {"revenue_vnd_mn": ("within_1pct", 0.93), "net_income_vnd_mn": ("within_10pct", 0.88),
             "net_cash_from_operating_activities_vnd_mn": ("within_10pct", 0.75),
             "total_assets_vnd_mn (Q4 vs year end)": ("within_1pct", 0.90)}
    for k, (m, f) in floor.items():
        v = rep["check"][k]
        assert v["compared"] >= 500 and v[m] >= f, (k, v)
    q = PR.Quarterly.load(REAL)
    keys, _ = q.resolve(PR.Period("span", (1, 2), 2025), "FPT")
    r = q.rows("FPT")
    assert q.value("FPT", "revenue_vnd_mn", keys)["value"] == pytest.approx(r.at[20251, "revenue_vnd_mn"] + r.at[20252, "revenue_vnd_mn"])
