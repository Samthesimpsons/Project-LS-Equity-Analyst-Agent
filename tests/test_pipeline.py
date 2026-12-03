"""Offline tests for the daily refresh (lsea refresh) on the made-up run of test_report."""

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest
from test_report import FIXTURES, MA_FUND, bars, make_run

from lsea.cli import main
from lsea.data.cache import DataError
from lsea.data.edgar import parse_companyfacts
from lsea.data.prices import Bar, PriceHistory
from lsea.levels import LevelPlan
from lsea.pipeline import latest_run, previous_run, price_date, refresh_run, write_report
from lsea.report import load_run, report_path

TODAY = date.today()
MA_HISTORY = parse_companyfacts(
    json.loads((FIXTURES / "companyfacts_ma.json").read_text()), "MA", "https://data.sec.gov/test", date(2026, 11, 29)
)
NEW = 10.0


class Calls(list):
    """The (source, ticker, refresh) calls to the fake data sources. A ticker in `fail` raises DataError.

    The fake prices add `new_days` weekday bars after the bars of the made-up run, so the refresh finds a newer close.
    """

    fail: set[str]
    crash: set[str]
    new_days: int


def weekdays_after(day: date, n: int) -> list[date]:
    out = []
    while len(out) < n:
        day += timedelta(days=1)
        if day.weekday() < 5:
            out.append(day)
    return out


@pytest.fixture
def fake_data(monkeypatch) -> Calls:
    calls, fail = Calls(), set()

    def prices(symbol, refresh=False):
        calls.append(("prices", symbol, refresh))
        b = [Bar(x.day, x.open + NEW, x.high + NEW, x.low + NEW, x.close + NEW, x.volume) for x in bars()]
        b += [b[-1]._replace(day=day) for day in weekdays_after(b[-1].day, calls.new_days)]
        return PriceHistory(
            symbol=symbol.upper(),
            currency="USD",
            url="https://example.test",
            accessed=TODAY,
            closes=[(x.day, x.close) for x in b],
            splits=[],
            bars=b,
        )

    def fundamentals(ticker, refresh=False):
        calls.append(("fundamentals", ticker, refresh))
        if ticker in fail:
            raise DataError(f"{ticker}: no data.")
        if ticker in calls.crash:
            raise TimeoutError("The read operation timed out")
        return MA_FUND.model_copy(update={"ticker": ticker})

    monkeypatch.setattr("lsea.pipeline.load_prices", prices)
    monkeypatch.setattr("lsea.pipeline.load_fundamentals", fundamentals)
    monkeypatch.setattr("lsea.pipeline.load_history", lambda ticker, refresh=False: MA_HISTORY)
    monkeypatch.setattr("lsea.pipeline.load_industry", lambda cik, refresh=False: None)
    calls.fail, calls.crash, calls.new_days = fail, set(), 1
    return calls


@pytest.fixture
def runs(tmp_path, monkeypatch) -> Path:
    """runs/ with one full run (data/2026-11-29) that has a report. The working folder is tmp_path, as for the CLI."""
    folder = tmp_path / "runs"
    run = make_run(folder)
    write_report(run, None)
    monkeypatch.chdir(tmp_path)
    return folder


def test_refresh_copies_the_snapshot_and_agent_files_and_computes_the_engine_files_again(runs, fake_data, capsys):
    assert main(["refresh"]) == 0
    new, old = runs / f"data/refresh/{TODAY}", runs / "data/2026-11-29"
    for name in ("holdings.json", "MA/inputs.json", "MA/bear.json", "ZZZ/refused.txt"):
        assert (new / name).read_bytes() == (old / name).read_bytes(), name
    old_close = LevelPlan.model_validate_json((old / "MA/levels.json").read_text()).close
    assert LevelPlan.model_validate_json((new / "MA/levels.json").read_text()).close == old_close + NEW
    assert ("fundamentals", "MA", True) in fake_data and ("prices", "SPY", True) in fake_data
    assert "ZZZ" not in {ticker for _, ticker, _ in fake_data}
    page = (runs / f"report/refresh/{TODAY}.html").read_text()
    assert f"<td>{TODAY}-refresh</td><td>2026-08-21</td><td>2026-11-29</td>" in page
    assert f"{TODAY}-refresh,MA," in (runs / f"journal/refresh/{TODAY}.csv").read_text()
    out = capsys.readouterr().out
    assert f"OK: runs/report/refresh/{TODAY}.html: 3 stock cards" in out
    assert "WHAT CHANGED SINCE 2026-11-29" in out


def test_a_second_refresh_on_the_same_day_changes_nothing(runs, fake_data, capsys):
    assert main(["refresh"]) == 0
    report = (runs / f"report/refresh/{TODAY}.html").read_text()
    assert main(["refresh"]) == 0
    assert "Up to date" in capsys.readouterr().out
    assert (runs / f"report/refresh/{TODAY}.html").read_text() == report


def test_no_refresh_when_the_latest_run_has_the_newest_close(runs, fake_data, capsys):
    fake_data.new_days = 0
    assert main(["refresh"]) == 0
    assert "Up to date: the latest run has the newest US close." in capsys.readouterr().out
    assert fake_data == [("prices", "SPY", True)]
    assert not (runs / "data/refresh").exists()


def test_no_refresh_without_a_complete_run(tmp_path, fake_data):
    with pytest.raises(DataError, match="Run /portfolio-review first"):
        refresh_run(tmp_path / "runs", TODAY)
    assert fake_data == []


def test_a_full_run_of_today_with_an_old_close_gets_a_refresh(runs, fake_data):
    """A /portfolio-review during a US session gets the close of the day before. The refresh after the close is new."""
    (runs / "data/2026-11-29").rename(runs / f"data/{TODAY}")
    (runs / "report/2026-11-29.html").rename(runs / f"report/{TODAY}.html")
    run, source = refresh_run(runs, TODAY)
    assert (run, source) == (runs / f"data/refresh/{TODAY}", runs / f"data/{TODAY}")
    write_report(run, source)
    assert latest_run(runs) == run
    assert price_date(run) == weekdays_after(bars()[-1].day, 1)[0]


def test_a_refresh_of_today_with_an_old_close_is_made_again_from_the_run_before(runs, fake_data):
    run, _ = refresh_run(runs, TODAY)
    write_report(run, runs / "data/2026-11-29")
    fake_data.new_days = 2
    again, source = refresh_run(runs, TODAY)
    assert (again, source) == (run, runs / "data/2026-11-29")
    assert price_date(again) == weekdays_after(bars()[-1].day, 2)[-1]
    assert (again / "holdings.json").exists() and (again / "MA/inputs.json").exists()


def test_a_refresh_folder_without_a_report_is_replaced(runs, fake_data):
    leftover = runs / f"data/refresh/{TODAY}"
    leftover.mkdir(parents=True)
    (leftover / "half.json").write_text("{")
    assert main(["refresh"]) == 0
    assert not (leftover / "half.json").exists() and (runs / f"report/refresh/{TODAY}.html").exists()


def test_when_every_stock_fails_no_folder_is_left(runs, fake_data, capsys):
    fake_data.fail.add("MA")
    assert main(["refresh"]) == 1
    assert "All 1 stocks failed. MA: MA: no data." in capsys.readouterr().err
    assert not (runs / f"data/refresh/{TODAY}").exists()


def test_a_failed_stock_keeps_its_agent_files_and_the_next_refresh_tries_again(runs, fake_data):
    mb = runs / "data/2026-11-29/MB"
    shutil.copytree(runs / "data/2026-11-29/MA", mb)
    for name in ("inputs.json", "bear.json"):
        (mb / name).write_text(json.dumps(json.loads((mb / name).read_text()) | {"ticker": "MB"}))
    fake_data.fail.add("MB")
    run, _ = refresh_run(runs, TODAY)
    write_report(run, None)
    assert (
        run / "MB/refused.txt"
    ).read_text() == "Refresh failed: MB: no data. Run /portfolio-review to analyze it again.\n"
    assert (run / "MB/inputs.json").exists() and (run / "MA/levels.json").exists()
    fake_data.fail.clear()
    fake_data.new_days = 2
    tomorrow, source = refresh_run(runs, TODAY + timedelta(days=1))
    assert source == run
    assert (tomorrow / "MB/levels.json").exists() and not (tomorrow / "MB/refused.txt").exists()


def make_done_run(runs: Path, name: str, close: str | None = None, report: bool = True) -> Path:
    """A run folder with holdings.json, a report, and (with close) one levels.json with that as_of date."""
    run = runs / "data" / name
    run.mkdir(parents=True)
    (run / "holdings.json").write_text("")
    if close:
        (run / "MA").mkdir()
        (run / "MA/levels.json").write_text(json.dumps({"as_of": close}))
    if report:
        report_path(run).parent.mkdir(parents=True, exist_ok=True)
        report_path(run).write_text("")
    return run


def test_the_latest_run_is_a_full_run_before_a_refresh_of_the_same_day(tmp_path):
    for name in ("2026-11-29", "refresh/2026-11-30", "2026-11-30", "eval-2026-12-01"):
        make_done_run(tmp_path, name)
    make_done_run(tmp_path, "2026-12-02", report=False)
    assert latest_run(tmp_path) == tmp_path / "data/2026-11-30"


def test_a_refresh_with_a_newer_close_is_after_the_full_run_of_the_same_day(tmp_path):
    make_done_run(tmp_path, "2026-12-03", close="2026-12-01")
    refresh = make_done_run(tmp_path, "refresh/2026-12-03", close="2026-12-02")
    assert latest_run(tmp_path) == refresh


def test_the_previous_run_mixes_full_runs_and_refreshes_in_run_order(tmp_path):
    full = make_done_run(tmp_path, "2026-11-29")
    refresh = make_done_run(tmp_path, "refresh/2026-11-30")
    make_done_run(tmp_path, "refresh/2026-11-29", report=False)
    today = make_done_run(tmp_path, "2026-11-30")
    assert previous_run(today) == refresh
    assert previous_run(refresh) == full
    assert previous_run(full) is None


def test_a_half_written_levels_file_has_no_close(tmp_path):
    run = make_done_run(tmp_path, "2026-12-03", close="2026-12-01")
    (run / "MB").mkdir()
    (run / "MB/levels.json").write_text('{"as_of": "2026-')
    assert price_date(run) == date(2026, 12, 1)


def test_an_unexpected_error_in_one_stock_does_not_stop_the_refresh(runs, fake_data):
    mb = runs / "data/2026-11-29/MB"
    shutil.copytree(runs / "data/2026-11-29/MA", mb)
    fake_data.crash.add("MB")
    run, _ = refresh_run(runs, TODAY)
    assert (run / "MA/levels.json").exists()
    assert (run / "MB/refused.txt").read_text() == (
        "Refresh failed: TimeoutError: The read operation timed out. Run /portfolio-review to analyze it again.\n"
    )


def test_an_agent_file_that_breaks_a_changed_rule_gets_new_data_and_a_rerun_note(runs, fake_data):
    inputs = runs / "data/2026-11-29/MA/inputs.json"
    inputs.write_text(json.dumps(json.loads(inputs.read_text()) | {"discount_rate": 0.5}))
    run, _ = refresh_run(runs, TODAY)
    assert (run / "MA/levels.json").exists() and not (run / "MA/analysis.json").exists()
    assert not (run / "MA/refused.txt").exists()
    card = next(c for c in load_run(run)[1] if c.ticker == "MA")
    assert card.problem.startswith("Rerun needed: inputs.json does not meet the current rules")


def test_a_deep_dive_after_the_latest_run_gives_the_agent_files(runs, fake_data):
    deep = runs / "data/2026-11-30/MA"  # /stock-deep-dive writes no holdings.json and no report
    shutil.copytree(runs / "data/2026-11-29/MA", deep)
    for name in ("inputs.json", "bear.json"):
        (deep / name).write_text(json.dumps(json.loads((deep / name).read_text()) | {"as_of": "2026-11-30"}))
    run, source = refresh_run(runs, date(2026, 12, 1))
    assert source == runs / "data/2026-11-29"
    for name in ("inputs.json", "bear.json"):
        assert (run / "MA" / name).read_bytes() == (deep / name).read_bytes()


def test_a_folder_that_is_not_in_the_run_order_has_no_previous_run(tmp_path):
    make_done_run(tmp_path, "2026-11-29")
    assert previous_run(make_done_run(tmp_path, "eval-2026-12-01")) is None


def test_a_stock_without_agent_files_gets_only_new_engine_files(runs, fake_data):
    for name in ("inputs.json", "bear.json"):
        (runs / "data/2026-11-29/MA" / name).unlink()
    run, _ = refresh_run(runs, TODAY)
    assert sorted(p.name for p in (run / "MA").iterdir()) == ["fundamentals.json", "levels.json", "quality.json"]


def test_cli_check_snapshot_prints_the_positions_and_kinds(runs, capsys):
    assert main(["check-snapshot", "runs/data/2026-11-29/holdings.json"]) == 0
    assert capsys.readouterr().out == "OK: 4 positions; kinds: index_etf, us_stock\n"
