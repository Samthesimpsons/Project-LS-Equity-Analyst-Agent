"""Tests for lsea.report and the lsea report command. The run uses the MA fixtures and made-up positions."""

import csv
import html
import itertools
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from lsea.analysis import analyze
from lsea.cli import main
from lsea.contract import AnalystInputs, Fundamentals, StockAnalysis
from lsea.data.edgar import parse_companyfacts
from lsea.data.prices import Bar
from lsea.levels import LevelPlan, Mode, TriggerStatus, plan_levels
from lsea.quality import Status, assess
from lsea.report import Card, action, changes, load_run, money, render, ruler_marks, runs_root, write_journal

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
    assert "<h2>Added stocks" in page and page.count('class="card"') == 5
    assert page.count('data-role="added"') == 2 and page.count('class="tile"') == 5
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


def test_the_card_shows_the_engine_notes_on_the_value(tmp_path):
    run = make_run(tmp_path)
    path = run / "MA" / "analysis.json"
    analysis = StockAnalysis.model_validate_json(path.read_text())
    path.write_text(analysis.model_copy(update={"notes": ["The mean P/E <expanded>."]}).model_dump_json())
    snap, cards = load_run(run)
    assert "<p><b>Engine note:</b> The mean P/E &lt;expanded&gt;.</p>" in render(run, snap, cards)


def test_the_run_facts_are_a_table_at_the_top(tmp_path):
    run = make_run(tmp_path)
    page = render(run, *load_run(run))
    top = page[page.index('<header class="top">') : page.index("</header>")]
    head = ["Run", "Analyst view", "IBKR snapshot", "US stock holdings"]
    assert "<thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead>" in top
    assert "<td>2026-11-29</td><td>2026-08-21</td><td>2026-11-29</td><td>3</td>" in top
    assert "Added stocks" not in top
    assert '<p class="meta">ETFs and non-US stocks are not analyzed.</p>' in top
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
    assert re.search(r'data-filter-action="NOT ANALYZED"[^>]*>.*?<b>2</b>', page)


def test_the_value_ruler_shows_the_price_the_iv_range_and_the_add_zones(tmp_path):
    run = make_run(tmp_path)
    _, cards = load_run(run)
    ma = cards[0]
    marks = {m.kind: m for m in ruler_marks(ma)}
    a, lv = ma.analysis, ma.levels
    assert (marks["band"].low, marks["band"].high, marks["base"].low) == (a.bear, a.bull, a.base)
    assert marks["price"].low == lv.close and marks["zone"].low == lv.add_zones[0].zone.bottom
    page = render(run, None, cards)
    ruler = re.search(r'<div class="ruler" role="img" aria-label="([^"]+)">(.*?)</div>', page)
    assert f"Price {lv.close:,.2f}" in ruler[1] and "IV (base) 607.17" in ruler[1]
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


def test_the_journal_of_a_run_has_one_row_per_stock(tmp_path):
    run = make_run(tmp_path)
    _, cards = load_run(run)
    journal = write_journal(run, cards)
    assert journal == tmp_path / "journal" / "2026-11-29.csv"
    rows = list(csv.DictReader(journal.open()))
    assert [(r["run"], r["ticker"]) for r in rows] == [
        ("2026-11-29", "MA"),
        ("2026-11-29", "YYY"),
        ("2026-11-29", "ZZZ"),
    ]
    ma = cards[0]
    assert rows[0]["base"] == f"{ma.analysis.base:.4f}" and rows[0]["value_exit"] == f"{ma.analysis.bull:.4f}"


def test_cli_report_writes_the_same_file_twice(tmp_path, capsys):
    run = make_run(tmp_path)
    assert main(["report", str(run)]) == 0
    files = (tmp_path / "report/2026-11-29.html", tmp_path / "journal/2026-11-29.csv")
    first = [f.read_text() for f in files]
    assert main(["report", str(run)]) == 0
    assert [f.read_text() for f in files] == first
    out = capsys.readouterr().out
    assert "3 stock cards" in out
    ma = next(line for line in out.splitlines() if line.startswith("MA "))
    assert "559.91/607.17/719.28" in ma and "719.28" in ma
    assert any(line.startswith("ZZZ ") and "NOT ANALYZED" in line for line in out.splitlines())


def test_a_card_with_an_unmatched_number_shows_a_warning(tmp_path):
    run = make_run(tmp_path, MA_INPUTS | {"variant_view": "Management guides 18% growth."})
    _, cards = load_run(run)
    assert [f.text for f in cards[0].unmatched] == ["18%"]
    assert "1 of" in render(run, None, cards) and "have no source" in render(run, None, cards)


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


def test_a_refresh_folder_without_agent_files_shows_the_price_only_levels(tmp_path):
    """A refresh writes price-only levels for a stock with no inputs.json: no value and no thesis-exit trigger."""
    run = make_run(tmp_path)
    for name in ("inputs.json", "analysis.json", "bear.json"):
        (run / "MA" / name).unlink()
    b = bars()
    (run / "MA" / "levels.json").write_text(plan_levels("MA", b, b[-1].day, cost=500.0).model_dump_json())
    _, cards = load_run(run)
    assert cards[0].problem == "Incomplete: missing inputs.json, analysis.json, bear.json."
    card = render(run, None, cards).split('<section class="card" id="MA">')[1].split("</section>")[0]
    assert "Mode price only" in card and "Thesis-exit trigger" not in card and "Review trigger" in card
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
    assert any("moat wide → narrow" in c for c in changes(cards, old))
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


def test_changes_list_new_and_gone_stocks_iv_and_verdict(tmp_path):
    _, old = load_run(make_run(tmp_path / "old"))
    new = make_run(tmp_path / "new", MA_INPUTS | {"base": MA_INPUTS["base"] | {"stage2": 0.10}})
    (new / "MA" / "bear.json").write_text(json.dumps(bear() | {"verdict": "thesis_holds"}))
    snap = json.loads((new / "holdings.json").read_text())
    snap["positions"] = [p for p in snap["positions"] if p["symbol"] != "YYY"]
    snap["positions"].append(position(5, "NEW", "us_stock", 50.0, 60.0))
    (new / "holdings.json").write_text(json.dumps(snap))
    _, cards = load_run(new, previous=old)
    text = "\n".join(changes(cards, old))
    assert "NEW: new in this run." in text and "YYY: not in this run." in text
    assert "MA: IV 607.17 →" in text and "red team thesis at risk → thesis holds" in text
    page = render(new, None, cards, changes(cards, old))
    assert "What changed since the last run" in page and "NEW: new in this run." in page


def test_the_iv_change_from_a_negative_value_has_the_sign_of_the_change(tmp_path):
    """Regression: debt above the discounted cash flows gives a negative IV. A rise from it showed a fall."""
    _, cards = load_run(make_run(tmp_path))
    negative = analyze(MA_FUND.model_copy(update={"debt": 1e7}), cards[0].inputs)
    old = Card(**(vars(cards[0]) | {"analysis": negative}))
    text = "\n".join(changes(cards, [old]))
    assert "MA: IV -10,689.95 → 607.17 (+105.7%)." in text


def test_without_a_previous_run_nothing_changes(tmp_path):
    _, cards = load_run(make_run(tmp_path))
    assert changes(cards, cards) == []
    assert action(cards[0])[0] in {"HOLD", "ADD"}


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
    assert "<dt>Stop</dt><dd>498.10</dd>" in page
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


def test_a_method_change_since_the_last_run_is_listed(tmp_path):
    _, old = load_run(make_run(tmp_path / "old"))
    _, cards = load_run(make_run(tmp_path / "new", OUTSIDE), previous=old)
    assert "MA: method consistent_fcf DFCF-20 → outside_method none." in changes(cards, old)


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
