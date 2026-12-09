"""Offline tests for the run order (the previous run) and the CLI on the made-up run of test_report."""

import shutil
from pathlib import Path

import pytest
from test_report import make_run

from lsea.cli import main
from lsea.pipeline import previous_run, write_report
from lsea.report import report_path


@pytest.fixture
def runs(tmp_path, monkeypatch) -> Path:
    """runs/ with one full run (data/2026-11-29) that has a report. The working folder is tmp_path, as for the CLI."""
    folder = tmp_path / "runs"
    run = make_run(folder)
    write_report(run, None)
    monkeypatch.chdir(tmp_path)
    return folder


def make_done_run(runs: Path, name: str, report: bool = True) -> Path:
    """A run folder with holdings.json and (with report) a report."""
    run = runs / "data" / name
    run.mkdir(parents=True)
    (run / "holdings.json").write_text("")
    if report:
        report_path(run).parent.mkdir(parents=True, exist_ok=True)
        report_path(run).write_text("")
    return run


def test_the_previous_run_is_the_newest_earlier_run_folder_with_a_report(tmp_path):
    first = make_done_run(tmp_path, "2026-11-29")
    make_done_run(tmp_path, "2026-11-30", report=False)
    (tmp_path / "data/refresh/2026-11-30").mkdir(parents=True)  # a daily refresh of an older version is not a run
    today = make_done_run(tmp_path, "2026-12-01")
    assert previous_run(today) == first
    assert previous_run(first) is None


def test_a_folder_that_is_not_in_the_run_order_has_no_previous_run(tmp_path):
    make_done_run(tmp_path, "2026-11-29")
    assert previous_run(make_done_run(tmp_path, "eval-2026-12-01")) is None


def test_cli_check_snapshot_prints_the_positions_and_kinds(runs, capsys):
    assert main(["check-snapshot", "runs/data/2026-11-29/holdings.json"]) == 0
    assert capsys.readouterr().out == "OK: 4 positions; kinds: index_etf, us_stock\n"


def test_cli_report_with_the_previous_run_writes_the_review_date_and_what_changed(runs, capsys):
    shutil.copytree(runs / "data/2026-11-29", runs / "data/2026-11-30")
    assert main(["report", "runs/data/2026-11-30", "--previous", "runs/data/2026-11-29"]) == 0
    out = capsys.readouterr().out
    assert "OK: runs/report/2026-11-30.html: 3 stock cards; journal runs/journal/2026-11-30.csv" in out
    assert out.endswith("WHAT CHANGED SINCE 2026-11-29\nNo change.\n")
    page = (runs / "report/2026-11-30.html").read_text()
    assert "<title>Stock review · 2026-11-30</title>" in page
    assert "<th>Review date</th>" in page and "<td>2026-11-30</td>" in page
    assert "2026-11-30,MA," in (runs / "journal/2026-11-30.csv").read_text()
