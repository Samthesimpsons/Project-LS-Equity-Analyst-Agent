"""Tests for the daily refresh (lsea refresh): new data, the same agent files, no agent.

The data sources are fakes, so no test downloads. The run folder is the made-up run of test_report.
"""

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest

from lsea.cli import main
from lsea.data.cache import DataError
from lsea.data.edgar import parse_companyfacts
from lsea.data.prices import Bar, PriceHistory
from lsea.levels import LevelPlan
from lsea.pipeline import latest_run, refresh_run, write_report
from lsea.report import load_run
from test_report import FIXTURES, MA_FUND, bars, make_run

TODAY = date.today()
MA_HISTORY = parse_companyfacts(json.loads((FIXTURES / "companyfacts_ma.json").read_text()), "MA",
                                "https://data.sec.gov/test", date(2026, 11, 29))
NEW = 10.0  # the fake new data: each bar is 10 higher than in the source run


class Calls(list):
    """The (source, ticker, refresh) calls to the fake data sources. A ticker in `fail` raises DataError."""

    fail: set[str]


@pytest.fixture
def fake_data(monkeypatch) -> Calls:
    calls, fail = Calls(), set()

    def prices(symbol, refresh=False):
        calls.append(("prices", symbol, refresh))
        b = [Bar(x.day, x.open + NEW, x.high + NEW, x.low + NEW, x.close + NEW, x.volume) for x in bars()]
        return PriceHistory(symbol=symbol.upper(), currency="USD", url="https://example.test", accessed=TODAY,
                            closes=[(x.day, x.close) for x in b], splits=[], bars=b)

    def fundamentals(ticker, refresh=False):
        calls.append(("fundamentals", ticker, refresh))
        if ticker in fail:
            raise DataError(f"{ticker}: no data.")
        return MA_FUND.model_copy(update={"ticker": ticker})

    monkeypatch.setattr("lsea.pipeline.load_prices", prices)
    monkeypatch.setattr("lsea.pipeline.load_fundamentals", fundamentals)
    monkeypatch.setattr("lsea.pipeline.load_history", lambda ticker, refresh=False: MA_HISTORY)
    monkeypatch.setattr("lsea.pipeline.load_industry", lambda cik, refresh=False: None)
    calls.fail = fail
    return calls


@pytest.fixture
def runs(tmp_path, monkeypatch) -> Path:
    """runs/ with one full run (2026-11-29) that has a report. The working folder is tmp_path, as for the CLI."""
    folder = tmp_path / "runs"
    run = make_run(folder)
    write_report(run, None)
    monkeypatch.chdir(tmp_path)
    return folder


def test_refresh_copies_the_snapshot_and_agent_files_and_computes_the_engine_files_again(runs, fake_data, capsys):
    assert main(["refresh"]) == 0
    new, old = runs / f"{TODAY}-refresh", runs / "2026-11-29"
    for name in ("holdings.json", "MA/inputs.json", "MA/bear.json", "ZZZ/refused.txt"):
        assert (new / name).read_bytes() == (old / name).read_bytes(), name
    old_close = LevelPlan.model_validate_json((old / "MA/levels.json").read_text()).close
    assert LevelPlan.model_validate_json((new / "MA/levels.json").read_text()).close == old_close + NEW
    assert ("fundamentals", "MA", True) in fake_data and ("prices", "SPY", True) in fake_data
    assert "ZZZ" not in {ticker for _, ticker, _ in fake_data}  # refused in the full run: nothing to download
    page = (new / "report.html").read_text()
    assert f"Run {TODAY}-refresh · Analyst view 2026-08-21 · IBKR snapshot 2026-11-29" in page
    assert f"{TODAY}-refresh,MA," in (runs / "journal.csv").read_text()
    out = capsys.readouterr().out
    assert f"OK: runs/{TODAY}-refresh/report.html: 3 stock cards" in out
    assert "WHAT CHANGED SINCE 2026-11-29" in out


def test_a_second_refresh_on_the_same_day_changes_nothing(runs, fake_data, capsys):
    assert main(["refresh"]) == 0
    report = (runs / f"{TODAY}-refresh/report.html").read_text()
    assert main(["refresh"]) == 0
    assert "Up to date" in capsys.readouterr().out
    assert (runs / f"{TODAY}-refresh/report.html").read_text() == report


def test_no_refresh_after_a_full_run_of_today(runs, fake_data):
    (runs / "2026-11-29").rename(runs / TODAY.isoformat())
    assert refresh_run(runs, TODAY) is None
    assert fake_data == []


def test_a_refresh_folder_without_a_report_is_replaced(runs, fake_data):
    leftover = runs / f"{TODAY}-refresh"
    leftover.mkdir()
    (leftover / "half.json").write_text("{")
    assert main(["refresh"]) == 0
    assert not (leftover / "half.json").exists() and (leftover / "report.html").exists()


def test_when_every_stock_fails_no_folder_is_left(runs, fake_data, capsys):
    fake_data.fail.add("MA")
    assert main(["refresh"]) == 1
    assert "All 1 stocks failed. MA: MA: no data." in capsys.readouterr().err
    assert not (runs / f"{TODAY}-refresh").exists()


def test_a_failed_stock_keeps_its_agent_files_and_the_next_refresh_tries_again(runs, fake_data):
    mb = runs / "2026-11-29/MB"  # a second stock with complete files
    shutil.copytree(runs / "2026-11-29/MA", mb)
    for name in ("inputs.json", "bear.json"):
        (mb / name).write_text(json.dumps(json.loads((mb / name).read_text()) | {"ticker": "MB"}))
    fake_data.fail.add("MB")
    run, _ = refresh_run(runs, TODAY)
    write_report(run, None)
    assert (run / "MB/refused.txt").read_text() == "Refresh failed: MB: no data. Run /portfolio-review to analyze it again.\n"
    assert (run / "MB/inputs.json").exists() and (run / "MA/levels.json").exists()
    fake_data.fail.clear()
    tomorrow, source = refresh_run(runs, TODAY + timedelta(days=1))
    assert source == run
    assert (tomorrow / "MB/levels.json").exists() and not (tomorrow / "MB/refused.txt").exists()


def test_the_latest_run_is_a_full_run_before_a_refresh_of_the_same_day(tmp_path):
    for name in ("2026-11-29", "2026-11-30-refresh", "2026-11-30", "eval-2026-12-01", "2026-12-02"):
        (tmp_path / name).mkdir()
        if name != "2026-12-02":  # no report: not a finished run
            for file in ("holdings.json", "report.html"):
                (tmp_path / name / file).write_text("")
    assert latest_run(tmp_path) == tmp_path / "2026-11-30"


def test_an_agent_file_that_breaks_a_changed_rule_gets_new_data_and_a_rerun_note(runs, fake_data):
    inputs = runs / "2026-11-29/MA/inputs.json"
    inputs.write_text(json.dumps(json.loads(inputs.read_text()) | {"discount_rate": 0.5}))  # breaks the rate rule
    run, _ = refresh_run(runs, TODAY)
    assert (run / "MA/levels.json").exists() and not (run / "MA/analysis.json").exists()
    assert not (run / "MA/refused.txt").exists()
    card = next(c for c in load_run(run)[1] if c.ticker == "MA")
    assert card.problem.startswith("Rerun needed: inputs.json does not meet the current rules")


def test_a_deep_dive_after_the_latest_run_gives_the_agent_files(runs, fake_data):
    deep = runs / "2026-11-30/MA"  # /stock-deep-dive writes no holdings.json and no report
    shutil.copytree(runs / "2026-11-29/MA", deep)
    for name in ("inputs.json", "bear.json"):
        (deep / name).write_text(json.dumps(json.loads((deep / name).read_text()) | {"as_of": "2026-11-30"}))
    run, source = refresh_run(runs, date(2026, 12, 1))
    assert source == runs / "2026-11-29"
    for name in ("inputs.json", "bear.json"):
        assert (run / "MA" / name).read_bytes() == (deep / name).read_bytes()
