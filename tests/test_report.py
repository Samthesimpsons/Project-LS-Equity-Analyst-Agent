"""Tests for lsea.report and the lsea report command. The run uses the MA fixtures and made-up positions."""

import html
import itertools
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from lsea.analysis import analyze
from lsea.cli import main
from lsea.contract import AnalystInputs, BusinessType, Fundamentals, StockAnalysis
from lsea.data.edgar import parse_companyfacts
from lsea.data.prices import Bar
from lsea.levels import MOS_MAX, MOS_MIN, REVIEW_DRAWDOWN, LevelPlan, Mode, TriggerStatus, plan_levels
from lsea.quality import QualityReport, Status, assess
from lsea.report import Card, action, cap, load_run, money, render, ruler_marks, runs_root
from lsea.valuation import Method

FIXTURES = Path(__file__).parent / "fixtures"
MA_FUND = Fundamentals.model_validate_json((FIXTURES / "ma_fundamentals.json").read_text())
MA_INPUTS = json.loads((FIXTURES / "ma_inputs.json").read_text())


def bars() -> list[Bar]:
    """Weekday bars on straight lines: swing lows near 505 (below the MoS price 516.09) and 545; close 573.85."""
    points = [600.0, 505.0, 590.0, 545.0, 595.0, 504.0, 600.0, 573.85]
    mids = [points[0]]
    for a, b in itertools.pairwise(points):
        n = 30
        mids += [a + (b - a) * k / n for k in range(1, n + 1)]
    out, d = [], date(2025, 1, 6)
    for m in mids:
        while d.weekday() > 4:
            d += timedelta(days=1)
        out.append(Bar(d, m, m + 2, m - 2, m, 1000.0))
        d += timedelta(days=1)
    return out


def bear() -> dict:
    return {
        "ticker": "MA",
        "as_of": "2026-11-29",
        "verdict": "thesis_at_risk",
        "summary": "The price already implies strong growth.",
        "points": [
            {"claim": "The implied growth leaves little room for error.", "severity": "high"},
            {"claim": "Regulation can cut interchange fees.", "severity": "medium"},
            {"claim": "Stablecoins can take payment volume.", "severity": "low"},
        ],
    }


def position(cid: int, symbol: str, kind: str, price: float, cost: float) -> dict:
    return {
        "contract_id": cid,
        "symbol": symbol,
        "kind": kind,
        "quantity": 1,
        "currency": "USD",
        "market_price": price,
        "market_value": price,
        "average_price": cost,
        "unrealized_pnl": price - cost,
    }


def make_run(tmp_path: Path, inputs: dict | None = None) -> Path:
    """A run with MA (complete), ZZZ (refused by lsea fundamentals), YYY (no folder), and one ETF."""
    run = tmp_path / "data" / "2026-11-29"
    positions = [
        position(1, "MA", "us_stock", 573.85, 500.0),
        position(2, "ZZZ", "us_stock", 100.0, 90.0),
        position(3, "YYY", "us_stock", 50.0, 60.0),
        position(4, "QQQM", "index_etf", 200.0, 150.0),
    ]
    snap = {
        "as_of": "2026-11-29T09:00:00+08:00",
        "base_currency": "USD",
        "net_liquidation": 923.85,
        "total_cash": 0.0,
        "gross_position_value": 923.85,
        "fx_to_base": {},
        "positions": positions,
    }
    (run / "MA").mkdir(parents=True)
    (run / "ZZZ").mkdir()
    (run / "holdings.json").write_text(json.dumps(snap))
    (run / "ZZZ" / "refused.txt").write_text("ZZZ: FY2025 forms ['20-F']. v1 analyzes only 10-K filers.")
    ma = run / "MA"
    inp = AnalystInputs.model_validate(inputs or MA_INPUTS)
    analysis = analyze(MA_FUND, inp)
    history = parse_companyfacts(
        json.loads((FIXTURES / "companyfacts_ma.json").read_text()),
        "MA",
        "https://data.sec.gov/test",
        date(2026, 11, 29),
    )
    b = bars()
    levels = plan_levels("MA", b, b[-1].day, analysis=analysis, history=history, cost=500.0)
    (ma / "fundamentals.json").write_text(MA_FUND.model_dump_json())
    (ma / "quality.json").write_text(assess(history).model_dump_json())
    (ma / "inputs.json").write_text(inp.model_dump_json())
    (ma / "analysis.json").write_text(analysis.model_dump_json())
    (ma / "levels.json").write_text(levels.model_dump_json())
    (ma / "bear.json").write_text(json.dumps(bear()))
    return run


def test_the_report_has_one_card_per_us_stock_and_no_etf_card(tmp_path):
    run = make_run(tmp_path)
    snap, cards = load_run(run)
    page = render(run, snap, cards)
    assert [c.ticker for c in cards] == ["MA", "ZZZ", "YYY"]
    assert page.count('class="card"') == 3 and "QQQM" not in page
    assert "20-F" in page and "no stock folder" in page
    assert [action(c)[0] for c in cards[1:]] == ["NOT ANALYZED", "NOT ANALYZED"]


def test_stock_folders_that_are_not_holdings_are_added_stocks(tmp_path):
    import shutil

    run = make_run(tmp_path)
    shutil.copytree(run / "MA", run / "ADDA")
    (run / "NOPE").mkdir()
    (run / "NOPE" / "refused.txt").write_text("NOPE: not in the SEC ticker list")
    (run / "EMPTY").mkdir()  # no engine file: not a stock folder
    snap, cards = load_run(run)
    assert [(c.ticker, c.role) for c in cards] == [
        ("MA", "holding"),
        ("ZZZ", "holding"),
        ("YYY", "holding"),
        ("ADDA", "added"),
        ("NOPE", "added"),
    ]
    page = render(run, snap, cards)
    assert "<h2>Watchlist" in page and page.count('class="card"') == 5
    assert "Stocks that you named for this review. You do not own them." in page
    assert (
        '<h2>Holdings <span class="count">3</span></h2><p class="small">US stocks that you own in your IBKR account.'
        in page
    )
    assert page.count('data-role="added"') == 2 and page.count('class="tile"') == 5
    assert page.count('<span class="role">Watchlist</span>') == 2  # the 2 cards; a tile shows no role
    assert action(cards[4]) == ("NOT ANALYZED", "Not analyzed: NOPE: not in the SEC ticker list")


def test_the_report_shows_the_engine_iv_exit_and_add_levels(tmp_path):
    run = make_run(tmp_path)
    snap, cards = load_run(run)
    page = render(run, snap, cards)
    ma = cards[0]
    assert ma.problem == "" and ma.unmatched == []
    assert "559.91 / <b>607.17</b> / 719.28" in page
    assert "Value exit: 719.28" in page
    assert f"Margin-of-safety price {ma.levels.value.mos_price:,.2f}" in page
    assert ma.levels.add_zones, "the synthetic swing lows give add zones below the MoS price"
    zone = ma.levels.add_zones[0].zone
    assert f"{zone.bottom:,.2f}–{zone.top:,.2f}" in page


def test_the_add_tab_gives_the_reason_for_the_margin_and_an_old_levels_file_gives_the_moat(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    assert (
        "(1 − 15.0%). The bear value 559.91 is 7.8% below the base value, so the margin of safety is the minimum"
        in page
    )
    path = run / "MA" / "levels.json"
    lv = LevelPlan.model_validate_json(path.read_text())
    old = lv.model_copy(update={"value": lv.value.model_copy(update={"bear": None, "mos_reason": ""})})
    path.write_text(old.model_dump_json())
    assert "(1 − 15.0%). Moat wide.</p>" in render(run, *load_run(run))


def test_the_card_shows_the_engine_notes_on_the_value(tmp_path):
    run = make_run(tmp_path)
    path = run / "MA" / "analysis.json"
    analysis = StockAnalysis.model_validate_json(path.read_text())
    path.write_text(
        analysis.model_copy(update={"notes": ["The mean P/E <expanded>. It is 1.4 times."]}).model_dump_json()
    )
    snap, cards = load_run(run)
    expected = "<h4>Engine notes</h4><ul><li>The mean P/E &lt;expanded&gt;.</li><li>It is 1.4 times.</li></ul>"
    assert expected in render(run, snap, cards)


def value_pane(run: Path) -> str:
    card = render(run, *load_run(run)).split('<section class="card" id="MA">')[1]
    return card.split('data-pane="value">')[1].split("</div>")[0]


def test_the_value_tab_shows_what_the_price_expects_next_to_the_history(tmp_path):
    pane = value_pane(make_run(tmp_path))
    assert "<td>Price expects FCF growth, years 1–10</td><td><b>13.3%</b> a year at a 5.8% rate" in pane
    assert "<td>Same, with SBC as a cost</td><td>—</td>" in pane
    assert "<td>Same, with the 5-year mean CapEx</td><td>—</td>" in pane
    assert "SBC is missing, so there is no growth after SBC." in pane
    assert "<td>OCF growth a year, history</td><td>" in pane and '<span class="muted">(yearly growth rate, FY' in pane
    assert "Implied OCF growth" not in pane and "Base value with SBC" not in pane


def test_a_dcf_20_value_tab_shows_the_ocf_growth_and_the_value_after_sbc(tmp_path):
    run = make_run(tmp_path)
    path = run / "MA" / "analysis.json"
    a = StockAnalysis.model_validate_json(path.read_text())
    ocf = a.inputs.model_copy(update={"business_type": BusinessType.CONSISTENT_OCF, "primary_method": Method.DCF_20})
    path.write_text(a.model_copy(update={"inputs": ocf, "base_after_sbc": 512.5}).model_dump_json())
    pane = value_pane(run)
    assert "<td>Implied OCF growth (DCF-20)</td><td>13.3%</td>" in pane
    assert "<td>Base value with SBC as a cost</td><td>512.50</td>" in pane


def test_the_value_tab_shows_the_upside_downside_ratio_and_the_moves_to_bull_and_bear(tmp_path):
    run = make_run(tmp_path)
    a = StockAnalysis.model_validate_json((run / "MA" / "analysis.json").read_text())
    moves = f"bull {a.bull / a.price - 1:+.1%}, bear {a.bear / a.price - 1:+.1%}"
    assert f"<td>Upside ÷ downside</td><td><b>{a.upside_downside:.2f}</b> : 1 ({moves})</td>" in value_pane(run)
    path = run / "MA" / "analysis.json"
    for update, text in [
        ({"upside_downside": None}, f"<td>B{moves[1:]}</td>"),  # the cell starts with a capital
        (
            {"upside_downside": None, "price": a.bear},
            "<td>The price is at or below the bear value: no downside to it</td>",
        ),
        ({"upside_downside": None, "bear": None}, "<td>Upside ÷ downside</td><td>—</td>"),
    ]:
        path.write_text(a.model_copy(update=update).model_dump_json())
        assert text in value_pane(run)


def test_an_old_analysis_file_shows_the_implied_growth_of_the_method(tmp_path):
    run = make_run(tmp_path)
    path = run / "MA" / "analysis.json"
    path.write_text(
        StockAnalysis.model_validate_json(path.read_text()).model_copy(update={"expectation": None}).model_dump_json()
    )
    pane = value_pane(run)
    assert "<td>Implied growth, years 1–10</td><td>13.3%</td>" in pane and "Price expects" not in pane


def test_a_bank_value_tab_compares_the_net_income_expectation_with_net_income_growth(tmp_path):
    run = make_run(tmp_path)
    path = run / "MA" / "analysis.json"
    a = StockAnalysis.model_validate_json(path.read_text())
    x = a.expectation.model_copy(update={"flow_name": "net_income", "growth_after_sbc": None, "notes": []})
    path.write_text(a.model_copy(update={"expectation": x}).model_dump_json())
    pane = value_pane(run)
    assert "Price expects net income growth" in pane and "Net income growth a year, history" in pane
    assert "with SBC as a cost" not in pane


def test_the_data_tab_shows_the_return_on_capital_and_an_old_file_has_none(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    assert "<h4>Return on capital</h4>" in page
    assert "<td>ROIC</td>" in page and "<td>Incremental ROIC, 5 years</td>" in page
    assert "NOPAT = operating income x (1 - 21%)" in page
    path = run / "MA" / "quality.json"
    path.write_text(
        QualityReport.model_validate_json(path.read_text()).model_copy(update={"returns": {}}).model_dump_json()
    )
    assert "<h4>Return on capital</h4>" not in render(run, *load_run(run))


def test_the_tabs_show_the_agent_text_as_bullets_and_a_red_team_point_as_a_claim_with_its_evidence(tmp_path):
    """An old file has one text per field. Its sentences become the bullets."""
    run = make_run(tmp_path)
    old = bear()
    old["summary"] = "The price implies strong growth. Regulation is the main risk."
    old["points"][0]["claim"] = (
        "The growth leaves little room for error. The price implies 15% a year. Net 12% is history."
    )
    (run / "MA" / "bear.json").write_text(json.dumps(old))
    card = render(run, *load_run(run)).split('<section class="card" id="MA">')[1]
    assert "<h4>Method reason</h4><ul><li>Test fixture.</li><li>Free cash flow grows each year" in card
    assert "<h3>Thesis</h3><ul><li>Test fixture.</li><li>The scenarios copy the 3 cases in the video.</li></ul>" in card
    assert (
        "<h3>Red team: thesis at risk</h3><ul><li>The price implies strong growth.</li>"
        "<li>Regulation is the main risk.</li></ul>"
    ) in card
    assert (
        "<b>The growth leaves little room for error.</b>"
        "<ul><li>The price implies 15% a year.</li><li>Net 12% is history.</li></ul></li>"
    ) in card
    assert "<b>Regulation can cut interchange fees.</b></li>" in card  # one sentence: no evidence list


@pytest.mark.parametrize(
    "issues, expected",
    [
        (["An ATM program of up to 5% of the shares, filed 2026-11-02."], "<li>An ATM program of up to 5%"),
        ([], "None found in the 10-Q, the 8-Ks, and the 424B and S-3 filings."),
        (None, None),  # a file from before the field
    ],
)
def test_the_thesis_tab_shows_the_planned_share_issues(tmp_path, issues, expected):
    inputs = {k: v for k, v in MA_INPUTS.items() if k != "share_issues"}
    run = make_run(tmp_path, inputs | ({"share_issues": issues} if issues is not None else {}))
    card = render(run, *load_run(run)).split('<section class="card" id="MA">')[1]
    assert ("<h4>Planned share issues</h4>" in card) is (expected is not None)
    if expected:
        assert expected in card


def test_the_site_header_has_a_menu_of_the_review_dates_and_the_report_has_none(tmp_path):
    run = make_run(tmp_path)
    snap, cards = load_run(run)
    page = render(run, snap, cards, ["2026-11-30", "2026-11-29"])
    assert (
        '<span class="when">Review date <span class="run-date">2026-11-29</span><select id="run" aria-label="Review date">'
        '<option value="2026-11-30">2026-11-30</option><option value="2026-11-29" selected>2026-11-29</option>'
    ) in page
    assert '<select id="run"' not in render(run, snap, cards)


def test_the_header_is_only_the_title_the_review_date_and_3_buttons(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    top = page[page.index('<header class="top">') : page.index("</header>")]
    assert '<h1>Stock review <span class="when">Review date 2026-11-29</span></h1>' in top
    assert "<table" not in top and not re.search(r"<p[ >]", top)
    assert re.findall(r'<button id="([\w-]+)"', top) == ["method-btn", "safety-btn", "theme"]
    method = page[page.index('<div id="method" class="panel" popover') :]
    assert "ETFs and non-US stocks do not." in method
    assert "never trades" not in page


def test_the_page_is_one_offline_file_with_no_external_resource(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    assert not re.search(r"<script[^>]+src=|<link[^>]+stylesheet|@import|url\(", page)


def test_each_stock_has_one_tile_that_links_to_its_detail(tmp_path):
    run = make_run(tmp_path)
    snap, cards = load_run(run)
    page = render(run, snap, cards)
    assert page.count('class="tile"') == len(cards) == 3
    for c in cards:
        label = action(c)[0]
        assert re.search(
            rf'<a href="#{c.ticker}" class="tile" data-ticker="{c.ticker}" data-role="holding" '
            rf'data-action="{label}"',
            page,
        )
        assert f'<section class="card" id="{c.ticker}">' in page
    assert '<option value="NOT ANALYZED">Action: ✕ NOT ANALYZED (2)</option>' in page


def test_the_value_ruler_shows_the_price_the_intrinsic_value_the_add_zones_and_the_exit(tmp_path):
    run = make_run(tmp_path)
    _, cards = load_run(run)
    ma = cards[0]
    marks = {m.kind: m for m in ruler_marks(ma)}
    a, lv = ma.analysis, ma.levels
    assert (marks["base"].low, marks["exit"].low) == (a.base, lv.value_exit.price) == (a.base, a.bull)
    assert marks["price"].low == lv.close and marks["zone"].low == lv.add_zones[0].zone.bottom
    page = render(run, None, cards)
    ruler = re.search(r'<div class="ruler has-iv" role="img" aria-label="([^"]+)">(.*?)</div>', page)
    assert f"Now {lv.close:,.2f}" in ruler[1] and "Intrinsic value 607.17" in ruler[1]
    assert "IV 607.17</span>" in ruler[2] and f"Exit ≥ {a.bull:,.2f}</span>" in ruler[2]
    lefts = [float(x) for x in re.findall(r"left:([\d.]+)%", ruler[2])]
    assert lefts and all(0 <= x <= 100 for x in lefts)


def test_a_file_that_breaks_a_changed_rule_asks_for_a_rerun(tmp_path):
    run = make_run(tmp_path)
    old = json.loads((run / "MA" / "inputs.json").read_text()) | {
        "business_type": "cyclical",
        "primary_method": "Mean P/S",
        "discount_rate": None,
    }
    (run / "MA" / "inputs.json").write_text(json.dumps(old))
    snap, cards = load_run(run)
    label, reason = action(cards[0])
    assert label == "NOT ANALYZED" and reason.startswith("Rerun needed: inputs.json does not meet the current rules")
    assert "cyclical allows" in reason and 'data-action="NOT ANALYZED"' in render(run, snap, cards)


def test_agent_text_is_escaped(tmp_path):
    run = make_run(tmp_path, MA_INPUTS | {"variant_view": "Cheap <script>alert(1)</script> at 13.3% growth."})
    page = render(run, *load_run(run))
    assert "<script>alert(1)" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_actions_follow_the_exit_rule_order(tmp_path):
    _, cards = load_run(make_run(tmp_path))
    ma = cards[0]
    lv = ma.levels

    def with_levels(**changes) -> Card:
        return Card(**(vars(ma) | {"levels": LevelPlan.model_validate(lv.model_dump() | changes)}))

    exits = lv.model_dump()["thesis_exit"]
    fired = [t | {"status": TriggerStatus.TRIGGERED} if t["name"] == "debt_to_ebitda" else t for t in exits]
    reached = lv.model_dump()["value_exit"] | {"reached": True}
    review = [t | {"status": TriggerStatus.TRIGGERED} for t in lv.model_dump()["review"]]
    assert action(with_levels(thesis_exit=fired, value_exit=reached))[0] == "EXIT"
    assert "debt_to_ebitda" in action(with_levels(thesis_exit=fired, value_exit=reached))[1]
    assert action(with_levels(value_exit=reached))[0] == "EXIT"
    label, reason = action(with_levels(review=review))
    assert label in {"HOLD", "ADD"} and "Review trigger: drawdown_from_cost" in reason
    assert "The deep dive in this run is the review" in reason
    assert action(ma)[0] in {"HOLD", "ADD"}
    added = Card(**(vars(with_levels(value_exit=reached)) | {"role": "added"}))
    assert action(added)[0] == "WAIT"  # a stock that is not held is never an exit


def test_a_review_note_after_a_hold_without_add_zones_starts_a_new_sentence(tmp_path):
    _, cards = load_run(make_run(tmp_path))
    lv = cards[0].levels.model_dump()
    review = [t | {"status": TriggerStatus.TRIGGERED} if t["name"] == "relative_return" else t for t in lv["review"]]
    card = Card(
        **(
            vars(cards[0])
            | {
                "levels": LevelPlan.model_validate(
                    lv | {"add_zones": [], "no_add_reason": "no intact support zone", "review": review}
                )
            }
        )
    )
    label, reason = action(card)
    assert label == "HOLD"
    assert reason.startswith("No add zone: no intact support zone. Review trigger: relative_return.")


@pytest.mark.parametrize(
    "risk_atr, zone, text",
    [
        (2.0, True, "Stop 520.00, target 681.55."),
        (3.0, True, "Stop 520.00, target 681.55. No new entry: the risk is 3.00 × ATR, above 2 × ATR."),
        (
            2.0,
            False,
            (
                "No support zone below the price. Volatility stop 520.00 (2 × ATR), target 681.55. "
                "No new entry: no support below the price."
            ),
        ),
    ],
)
def test_trade_mode_action_shows_the_stop_and_whether_a_new_entry_is_valid(tmp_path, risk_atr, zone, text):
    _, cards = load_run(make_run(tmp_path))
    lv = cards[0].levels.model_dump()
    trade = {
        "entry": 573.85,
        "stop": 520.0,
        "risk": 53.85,
        "risk_atr": risk_atr,
        "target": 681.55,
        "zone": lv["zones"][0] if zone else None,
        "note": "test",
    }
    card = Card(
        **(
            vars(cards[0])
            | {
                "levels": LevelPlan.model_validate(
                    lv
                    | {
                        "mode": Mode.TRADE,
                        "value": None,
                        "value_exit": None,
                        "add_zones": [],
                        "trade": trade,
                        "no_add_reason": "stop-managed: outside the method",
                    }
                )
            }
        )
    )
    assert action(card) == ("STOP-MANAGED", text)


def test_cli_report_writes_the_same_file_twice(tmp_path, capsys):
    run = make_run(tmp_path)
    assert main(["report", str(run)]) == 0
    files = (tmp_path / "report/2026-11-29.html",)
    first = [f.read_text() for f in files]
    assert main(["report", str(run)]) == 0
    assert [f.read_text() for f in files] == first
    out = capsys.readouterr().out
    assert "3 stock cards" in out
    ma = next(line for line in out.splitlines() if line.startswith("MA "))
    assert "559.91/607.17/719.28" in ma and "719.28" in ma
    assert any(line.startswith("ZZZ ") and "NOT ANALYZED" in line for line in out.splitlines())


def test_a_card_with_an_unmatched_number_shows_a_warning(tmp_path):
    run = make_run(tmp_path, MA_INPUTS | {"variant_view": "Management guides 37% growth."})
    _, cards = load_run(run)
    assert [f.text for f in cards[0].unmatched] == ["37%"]
    page = render(run, None, cards)
    assert "1 of" in page and "have no source" in page
    tile = page.split('<a href="#MA" class="tile"')[1].split("</a>")[0]
    assert "source" not in tile


@pytest.mark.parametrize(
    "missing, tabs",
    [
        ("fundamentals.json", ["value", "exit", "add", "thesis", "red", "data"]),
        ("quality.json", ["value", "exit", "add", "thesis", "red", "data"]),
        ("inputs.json", ["exit", "add", "red", "data"]),
        ("analysis.json", ["exit", "add", "thesis", "red", "data"]),
        ("levels.json", []),
        ("bear.json", ["value", "exit", "add", "thesis", "data"]),
    ],
)
def test_an_incomplete_folder_is_named_and_its_card_shows_the_files_it_has(tmp_path, missing, tabs):
    run = make_run(tmp_path)
    (run / "MA" / missing).unlink()
    _, cards = load_run(run)
    assert action(cards[0]) == ("NOT ANALYZED", f"Incomplete: missing {missing}.")
    card = render(run, None, cards).split('<section class="card" id="MA">')[1].split("</section>")[0]
    assert re.findall(r'data-tab="(\w+)"', card) == tabs
    assert ("<h3>Quality</h3>" in card) == (missing not in ("quality.json", "levels.json"))
    assert ("<h4>Data flags</h4>" in card) == (missing not in ("fundamentals.json", "levels.json"))
    assert ("<h4>Kill criteria</h4>" in card) == (missing not in ("inputs.json", "levels.json"))


def test_a_stock_folder_without_agent_files_shows_the_price_only_levels(tmp_path):
    """lsea levels without analysis.json writes price-only levels: no value and no thesis-exit trigger."""
    run = make_run(tmp_path)
    for name in ("inputs.json", "analysis.json", "bear.json"):
        (run / "MA" / name).unlink()
    b = bars()
    (run / "MA" / "levels.json").write_text(plan_levels("MA", b, b[-1].day, cost=500.0).model_dump_json())
    _, cards = load_run(run)
    assert cards[0].problem == "Incomplete: missing inputs.json, analysis.json, bear.json."
    card = render(run, None, cards).split('<section class="card" id="MA">')[1].split("</section>")[0]
    assert '<p class="warn">Incomplete: missing inputs.json, analysis.json, bear.json.</p>' in card
    assert "Mode " not in card and "Thesis-exit trigger" not in card and "Review trigger" in card
    assert re.findall(r'data-tab="(\w+)"', card) == ["exit", "add", "data"]


def test_a_card_without_levels_or_a_problem_is_not_analyzed_and_has_only_the_data_tab(tmp_path):
    run = make_run(tmp_path)
    card = Card(ticker="MA", role="stock")
    assert action(card) == ("NOT ANALYZED", "No levels file.")
    page = render(run, None, [card]).split('<section class="card" id="MA">')[1].split("</section>")[0]
    assert re.findall(r'data-tab="(\w+)"', page) == ["data"] and 'class="ruler"' not in page


def test_a_moat_downgrade_since_the_last_run_is_a_thesis_exit(tmp_path):
    _, old = load_run(make_run(tmp_path / "old"))
    _, cards = load_run(make_run(tmp_path / "new", MA_INPUTS | {"moat": "narrow"}), previous=old)
    label, reason = action(cards[0])
    assert label == "EXIT" and "moat_downgrade" in reason
    _, upgraded = load_run(make_run(tmp_path / "up"), previous=cards)
    assert "moat_downgrade" not in action(upgraded[0])[1]


def test_a_close_below_the_last_trade_stop_is_a_review_note_not_a_sell(tmp_path):
    _, cards = load_run(make_run(tmp_path))
    lv = cards[0].levels.model_dump()
    trade = {
        "entry": 640.0,
        "stop": 600.0,
        "risk": 40.0,
        "risk_atr": 1.5,
        "target": 720.0,
        "zone": lv["zones"][0],
        "note": "test",
    }
    last = Card(**(vars(cards[0]) | {"levels": LevelPlan.model_validate(lv | {"trade": trade})}))
    now = Card(**(vars(cards[0]) | {"previous": last}))
    label, reason = action(now)
    assert label in {"HOLD", "ADD"} and "600.00" in reason and "not a sell signal" in reason
    assert "The deep dive in this run is the review" in reason


def test_without_a_previous_run_no_stop_check_or_moat_downgrade_fires(tmp_path):
    _, cards = load_run(make_run(tmp_path, MA_INPUTS | {"moat": "narrow"}))
    label, reason = action(cards[0])
    assert label in {"HOLD", "ADD"} and "moat_downgrade" not in reason and "Review trigger" not in reason


OUTSIDE = MA_INPUTS | {
    "business_type": "outside_method",
    "primary_method": None,
    "discount_rate": None,
    "bear": None,
    "base": None,
    "bull": None,
}


def test_a_stop_managed_card_shows_the_stop_and_the_target_and_no_iv(tmp_path):
    run = make_run(tmp_path, OUTSIDE)
    _, cards = load_run(run)
    assert action(cards[0]) == (
        "STOP-MANAGED",
        "Stop 498.10, target 725.35. No new entry: the risk is 18.36 × ATR, above 2 × ATR.",
    )
    assert [m.kind for m in ruler_marks(cards[0])] == ["stop", "target", "price"]
    page = render(run, None, cards)
    tile = page.split('<a href="#MA" class="tile"')[1].split("</a>")[0]
    card = page.split('<section class="card" id="MA">')[1]
    assert 'class="reason"' not in tile and "<dl" not in tile and "Price ÷ IV" not in tile
    head_to_tabs = card.split('<nav class="tabs"')[0]
    assert 'class="reason"' not in head_to_tabs and 'class="meta"' not in head_to_tabs  # the chart follows the header
    assert '<tr class="exit"><th>Stop</th><td>498.10</td>' in card
    assert "<b>Stop-managed:</b>" in page and 'data-tip="IV range' not in page


def test_a_levels_file_from_before_the_volatility_stop_says_there_is_no_stop(tmp_path):
    _, cards = load_run(make_run(tmp_path, OUTSIDE))
    lv = cards[0].levels.model_dump() | {"trade": None}
    card = Card(**(vars(cards[0]) | {"levels": LevelPlan.model_validate(lv)}))
    assert action(card) == ("STOP-MANAGED", "No intact zone below the price, so no stop.")


def test_the_red_team_finding_the_thesis_broken_is_an_exit_and_a_wait_for_an_added_stock(tmp_path):
    run = make_run(tmp_path)
    (run / "MA" / "bear.json").write_text(json.dumps(bear() | {"verdict": "thesis_broken"}))
    _, cards = load_run(run)
    assert action(cards[0]) == ("EXIT", "The red team finds the thesis broken.")
    added = Card(**(vars(cards[0]) | {"role": "added"}))
    assert action(added) == ("WAIT", "The red team finds the thesis broken.")


def test_a_price_in_an_add_zone_is_an_add(tmp_path):
    _, cards = load_run(make_run(tmp_path))
    lv = cards[0].levels
    zone = lv.add_zones[0].zone
    inside = LevelPlan.model_validate(lv.model_dump() | {"close": (zone.bottom + zone.top) / 2})
    assert action(Card(**(vars(cards[0]) | {"levels": inside}))) == ("ADD", "The price is in an add zone.")


def test_a_price_just_below_an_intact_add_zone_waits_for_a_reclaim(tmp_path):
    """One close below a zone, by less than 0.5 x ATR, does not break it. It is no add: buyers must defend the zone first.

    worklog/research/support-levels-for-stock-entries-notes/volume_vwap_and_algorithms.md:308, 331.
    """
    _, cards = load_run(make_run(tmp_path))
    lv = cards[0].levels
    zone = lv.add_zones[0].zone
    under = LevelPlan.model_validate(lv.model_dump() | {"close": zone.bottom - 0.1 * lv.atr})
    reason = (
        f"The price is below the add zone {money(zone.bottom)}–{money(zone.top)}, which is not broken yet. "
        "Do not add yet: add on a close back in the zone (a reclaim). "
        "A break needs 2 closes in a row below the zone, or one close 0.5 × ATR below it."
    )
    assert action(Card(**(vars(cards[0]) | {"levels": under}))) == ("HOLD", reason)


def test_a_card_with_a_problem_and_levels_shows_the_problem_and_the_levels(tmp_path):
    run = make_run(tmp_path)
    (run / "MA" / "bear.json").unlink()
    _, cards = load_run(run)
    page = render(run, None, cards)
    assert f'<p class="warn">{cards[0].problem}</p>' in page
    assert 'data-tab="exit"' in page and 'data-tab="red"' not in page


def test_failed_gates_are_named_in_the_data_tab(tmp_path):
    run = make_run(tmp_path)
    _, cards = load_run(run)
    q = cards[0].quality
    gate, first = next(iter(q.gates.items()))
    failed = q.model_copy(update={"gates": q.gates | {gate: first.model_copy(update={"status": Status.FAIL})}})
    card = Card(**(vars(cards[0]) | {"quality": failed}))
    assert f'<p class="warn">Failed gates: {gate.value}.</p>' in render(run, None, [card, *cards[1:]])


def test_a_source_that_two_agents_cite_is_listed_once(tmp_path):
    run = make_run(tmp_path)
    source = json.loads((run / "MA" / "inputs.json").read_text())["sources"][0]
    point = bear()["points"][0] | {"sources": [source]}
    (run / "MA" / "bear.json").write_text(json.dumps(bear() | {"points": [point, *bear()["points"][1:]]}))
    _, cards = load_run(run)
    data_tab = render(run, None, cards).split('data-pane="data"')[1].split("</section>")[0]
    assert data_tab.count(html.escape(source["claim"])) == 1


def test_a_folder_outside_runs_data_is_not_a_run_folder(tmp_path):
    with pytest.raises(ValueError, match="is not a run folder"):
        runs_root(tmp_path / "2026-12-03")


def test_the_method_section_is_a_popover_of_the_header_button_and_uses_the_engine_values(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    assert '<button id="method-btn" class="icon-btn" type="button" popovertarget="method" ' in page
    method = page[page.index('<div id="method" class="panel" popover') : page.index('<div id="safety"')]
    assert '<h2 id="method-h">Method and assumptions</h2>' in method and 'popovertargetaction="hide"' in method
    assert f"at or below the bear value, and {MOS_MIN:.0%} to {MOS_MAX:.0%} below the IV." in method
    assert f"The price is {REVIEW_DRAWDOWN:.0%} below your cost" in method
    assert "behind the S&amp;P 500 (SPY) over 12 months.</li>" in method and "since you bought" not in method
    assert [h for h in re.findall(r"<h3>([^<]+)</h3>", method) if h.startswith("Limits")] == [
        "Limits: the values",
        "Limits: the data",
        "Limits: the stocks",
    ]
    assert "support zones bounced no more often than random levels." in method
    assert "decision support" not in page


def test_the_shield_button_opens_the_safety_guardrails(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    top = page[page.index('<header class="top">') : page.index("</header>")]
    assert '<button id="safety-btn" class="icon-btn" type="button" popovertarget="safety" ' in top
    assert 'aria-label="Safety guardrails"' in top and "<svg " in top
    safety = page[page.index('<div id="safety" class="panel" popover') : page.index('<div class="toolbar')]
    assert '<h2 id="safety-h">Safety guardrails</h2>' in safety and 'popovertarget="safety"' in safety
    assert "<h3>Your IBKR account is read-only</h3>" in safety and "(the scope mcp.read)" in safety
    assert "never trades" not in page


def test_a_deep_dive_run_without_holdings_has_one_stocks_grid(tmp_path):
    run = make_run(tmp_path)
    (run / "holdings.json").unlink()
    snap, cards = load_run(run)
    assert snap is None and {c.role for c in cards} == {"stock"}
    page = render(run, snap, cards)
    assert f'<h2>Stocks <span class="count">{len(cards)}</span></h2>' in page
    assert "Stocks that you analyzed with /stock-deep-dive." in page
    assert "<h2>Holdings" not in page and "<h2>Watchlist" not in page and 'id="role"' not in page


def test_the_levels_table_gives_each_level_and_its_distance_from_the_price(tmp_path):
    run = make_run(tmp_path)
    _, cards = load_run(run)
    ma = cards[0]
    lv, a = ma.levels, ma.analysis
    zone = lv.add_zones[0].zone
    page = render(run, None, cards)
    tile = page.split('<a href="#MA" class="tile"')[1].split("</a>")[0]
    rows = re.findall(r"<tr class=\"(\w*)\"><th>([^<]+)</th><td>([^<]+)</td><td>([^<]+)</td></tr>", tile)
    assert rows == [
        ("iv", "IV", f"{a.base:,.2f}", f"{a.base / lv.close - 1:+.0%}"),
        ("add", "Add", f"{zone.bottom:,.2f}–{zone.top:,.2f}", f"{zone.top / lv.close - 1:+.0%}"),
        ("exit", "Exit", f"{a.bull:,.2f}", f"{a.bull / lv.close - 1:+.0%}"),
    ]
    inside = (zone.bottom + zone.top) / 2
    exit_hit = Card(**(vars(ma) | {"levels": lv.model_copy(update={"close": inside})}))
    table = render(run, None, [exit_hit]).split('<table class="lv">')[1]
    assert "<td>In zone</td>" in table
    below = Card(**(vars(ma) | {"levels": lv.model_copy(update={"close": zone.bottom * 0.9})}))
    assert f"<td>{zone.bottom / (zone.bottom * 0.9) - 1:+.0%}</td>" in render(run, None, [below])
    reached = lv.model_copy(update={"value_exit": lv.value_exit.model_copy(update={"reached": True})})
    assert "<td>Reached</td>" in render(run, None, [Card(**(vars(ma) | {"levels": reached}))])


def test_a_stop_managed_tile_shows_the_stop_area_and_the_target_and_no_intrinsic_value(tmp_path):
    run = make_run(tmp_path, OUTSIDE)
    _, cards = load_run(run)
    t = cards[0].levels.trade
    tile = render(run, None, cards).split('<a href="#MA" class="tile"')[1].split("</a>")[0]
    assert '<div class="ruler" role="img"' in tile and ">IV " not in tile and '<tr class="iv">' not in tile
    assert f"Stop {t.stop:,.2f}</span>" in tile and f"Target {t.target:,.2f}</span>" in tile
    assert '<tr class="exit"><th>Stop</th>' in tile and '<tr class=""><th>Target</th>' in tile


def test_a_price_only_tile_has_no_ruler_and_no_levels_table(tmp_path):
    run = make_run(tmp_path)
    _, cards = load_run(run)
    b = bars()
    card = Card(**(vars(cards[0]) | {"analysis": None, "levels": plan_levels("MA", b, b[-1].day, cost=500.0)}))
    tile = render(run, None, [card]).split('<a href="#MA" class="tile"')[1].split("</a>")[0]
    assert 'class="ruler' not in tile and 'class="lv"' not in tile


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("close at or below cost x (1 - 0.2)", "Close at or below cost x (1 - 0.2)"),
        ("stop-managed: the business is outside the method", "Stop-managed: the business is outside the method"),
        ("agent check", "Agent check"),
        ("in zone", "In zone"),
        ("eps_growth is missing", "eps_growth is missing"),
        ("quality.json suggests consistent_earnings", "quality.json suggests consistent_earnings"),
        ("iPhone revenue falls", "iPhone revenue falls"),
        ('<span class="st pass">Pass</span>', '<span class="st pass">Pass</span>'),
        ("+18%", "+18%"),
        ("", ""),
    ],
)
def test_a_text_that_starts_with_a_plain_word_gets_a_capital_and_a_code_or_brand_name_keeps_its_case(text, shown):
    assert cap(text) == shown
