"""Tests for the workflow review numbers (scripts/review_metrics.py) on the made-up run of test_report."""

import json
from pathlib import Path

import pytest
import review_metrics
from test_report import make_run

from lsea.contract import AnalystInputs, Moat, StockAnalysis
from lsea.peers import PeerRow, compare
from lsea.report import load_run


def update(path: Path, model, **changes) -> None:
    path.write_text(model.model_validate_json(path.read_text()).model_copy(update=changes).model_dump_json())


@pytest.fixture
def runs(tmp_path) -> tuple[Path, Path]:
    """The last run (moat wide) and the new run (moat narrow, a peer table, and the given price)."""
    last = make_run(tmp_path / "last")
    run = make_run(tmp_path / "new")
    update(run / "MA" / "inputs.json", AnalystInputs, moat=Moat.NARROW)
    rows = [PeerRow(ticker="MA", pe=30.0), PeerRow(ticker="V", pe=25.0)]
    (run / "MA" / "peers.json").write_text(compare(rows).model_dump_json())
    return last, run


def test_the_process_table_counts_the_rule_checks_and_marks_a_stock_without_analysis(runs):
    cards = load_run(runs[1])[1]
    lines = review_metrics.process(cards)
    inputs = json.loads((runs[1] / "MA" / "inputs.json").read_text())
    kills = inputs["kill_criteria"]
    with_digit = sum(any(ch.isdigit() for ch in k) for k in kills)
    sec = sum("sec.gov" in s["url"] for s in inputs["sources"])
    ma = next(line for line in lines if line.startswith("| MA |"))
    assert ma.startswith(f"| MA | HOLD | 0 | {sec} of {len(inputs['sources'])} | {with_digit} of {len(kills)} |")
    assert ma.endswith("| yes | 1/1/1 | thesis_at_risk |")
    assert "| ZZZ | NOT ANALYZED | — | — | — | — | — | — | — |" in lines


def test_the_judgment_table_gives_the_inputs_of_the_judgment_checks(runs):
    lines = review_metrics.judgment(load_run(runs[1])[1])
    assert len(lines) == 3  # the head, the rule, and MA only
    cells = lines[2].split(" | ")
    assert cells[:4] == ["| MA", "DFCF-20", "5.8%", "narrow"]
    assert cells[-1] == "+20.0% |"  # P/E 30 against the peer median 25


@pytest.mark.parametrize(
    ("price", "place"),
    [
        (400.0, "below the last bear, at or below a last add zone"),
        (600.0, "below the last base"),
        (800.0, "above the last bull"),
    ],
)
def test_the_change_table_compares_with_the_last_run(runs, price, place):
    last, run = runs
    update(run / "MA" / "analysis.json", StockAnalysis, price=price)
    cards = load_run(run, previous=load_run(last)[1])[1]
    lines = review_metrics.change(cards)
    assert len(lines) == 3  # ZZZ and YYY have no analysis in either run
    assert lines[2].startswith(f"| MA | {price / 573.85 - 1:+.1%} | +0.0% | wide → narrow | HOLD → ")
    assert lines[2].endswith(f"| thesis_at_risk → thesis_at_risk | {place} |")


def test_the_change_table_shows_one_moat_when_it_did_not_change(runs):
    last = runs[0]
    cards = load_run(last, previous=load_run(last)[1])[1]
    assert "| +0.0% | +0.0% | wide | HOLD → HOLD |" in review_metrics.change(cards)[2]


@pytest.mark.parametrize("previous", [False, True])
def test_main_prints_the_summary_and_the_tables(runs, previous, capsys):
    last, run = runs
    assert review_metrics.main([str(run), *(["--previous", str(last)] if previous else [])]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# Review numbers: 2026-11-29\n\n- Stocks: 3. With agent files: 1. Not analyzed: 2.")
    assert "- Red-team verdicts: thesis_at_risk 1." in out and "- Stocks without peers.json: 0." in out
    assert "## Process" in out and "## Judgment inputs" in out
    assert ("## Change since 2026-11-29" in out) is previous
