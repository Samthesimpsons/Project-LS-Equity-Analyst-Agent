"""Offline tests for the run order (the previous run) and the CLI on the made-up run of test_report."""

import shutil
from pathlib import Path

import pytest
from test_report import make_run

from lsea import pipeline
from lsea.cli import main
from lsea.pipeline import previous_run, write_report, write_site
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


def test_cli_report_with_the_previous_run_writes_the_review_date_and_no_comparison(runs, capsys):
    shutil.copytree(runs / "data/2026-11-29", runs / "data/2026-11-30")
    assert main(["report", "runs/data/2026-11-30", "--previous", "runs/data/2026-11-29"]) == 0
    out = capsys.readouterr().out
    assert "OK: runs/report/2026-11-30.html: 3 stock cards; journal runs/journal/2026-11-30.csv" in out
    assert "CHANGED" not in out
    page = (runs / "report/2026-11-30.html").read_text()
    assert "<title>Stock review · 2026-11-30</title>" in page and "What changed" not in page
    assert '<span class="when">Review date 2026-11-30</span>' in page
    assert "2026-11-30,MA," in (runs / "journal/2026-11-30.csv").read_text()


def test_the_site_has_a_page_per_finished_review_with_a_date_menu_and_an_index_for_the_newest(runs, monkeypatch):
    shutil.copytree(runs / "data/2026-11-29", runs / "data/2026-11-30")
    write_report(runs / "data/2026-11-30", runs / "data/2026-11-29")
    shutil.copytree(runs / "data/2026-11-29", runs / "data/2026-12-01")  # not finished: no report yet
    (runs / "data/2026-12-02/MA").mkdir(parents=True)  # a deep dive: no holdings.json
    (runs / "site").mkdir()
    (runs / "site/2026-01-01.html").write_text("")  # the page of a run folder that is gone
    calls = []
    real = pipeline.load_run
    monkeypatch.setattr(
        pipeline,
        "load_run",
        lambda run, previous=None: calls.append((run.name, previous is not None)) or real(run, previous),
    )
    assert write_site(runs) == ["2026-11-30", "2026-11-29"]
    assert sorted(p.name for p in (runs / "site").iterdir()) == ["2026-11-29.html", "2026-11-30.html", "index.html"]
    assert ("2026-11-30", True) in calls and ("2026-11-29", False) in calls  # the stop check reads the last review
    page = (runs / "site/2026-11-29.html").read_text()
    menu = '<option value="2026-11-30">2026-11-30</option><option value="2026-11-29" selected>2026-11-29</option>'
    assert f'<select id="run" aria-label="Review date">{menu}</select>' in page
    index = (runs / "site/index.html").read_text()
    assert "location.replace('2026-11-30.html' + location.hash)" in index
    assert '<meta http-equiv="refresh" content="0; url=2026-11-30.html">' in index


def test_the_site_needs_a_finished_review(tmp_path):
    make_done_run(tmp_path, "2026-11-29", report=False)
    with pytest.raises(ValueError, match="no finished review"):
        write_site(tmp_path)


def test_cli_site_writes_the_site_and_names_the_reviews(runs, capsys):
    assert main(["site"]) == 0
    assert capsys.readouterr().out == "OK: runs/site: reviews 2026-11-29; index.html opens 2026-11-29\n"
    assert main(["site", "nowhere"]) == 1
    assert capsys.readouterr().err.startswith("lsea site: ")
