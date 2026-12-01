"""The engine steps for one stock and for one run. The CLI commands and the daily refresh use them.

The daily refresh (`lsea refresh`) uses no agent and no IBKR access. It copies the holdings snapshot and the
agent files (inputs.json, bear.json) of the latest run, downloads new data, and computes the engine files again.
"""

import re
import shutil
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.contract import AnalystInputs, HoldingsSnapshot, Kind, StockAnalysis
from lsea.data.cache import DataError
from lsea.data.edgar import load_history, load_industry
from lsea.data.fundamentals import load_fundamentals
from lsea.data.prices import load_prices
from lsea.levels import LevelPlan, plan_levels
from lsea.quality import QualityReport, assess
from lsea.report import REFUSED, Card, changes, load_run, render, write_journal
from lsea.valuation import ValuationInputError

# The benchmark of the trend context and the relative review trigger (plan LS-6, PM-3).
BENCHMARK = "SPY"
# A run folder: "2026-11-29" from /portfolio-review, or "2026-11-30-refresh" from lsea refresh.
RUN_NAME = re.compile(r"(?P<day>\d{4}-\d{2}-\d{2})(?P<refresh>-refresh)?")
AGENT_FILES = ("inputs.json", "bear.json")


def quality_report(ticker: str, refresh: bool = False) -> QualityReport:
    history = load_history(ticker, refresh=refresh)
    industry = load_industry(history.cik, refresh=refresh)
    splits = load_prices(history.ticker, refresh=refresh).splits  # for the dilution flag
    return assess(history, industry, splits)


def level_plan(ticker: str, analysis: StockAnalysis | None, cost: float | None, refresh: bool = False) -> LevelPlan:
    prices = load_prices(ticker, refresh=refresh)
    benchmark = load_prices(BENCHMARK, refresh=refresh)
    history = None if analysis is None else load_history(prices.symbol, refresh=refresh)  # for the thesis-exit triggers
    return plan_levels(
        prices.symbol, prices.bars, prices.bars[-1].day, benchmark=benchmark.bars,
        analysis=analysis, history=history, cost=cost,
    )


def write_report(run: Path, previous: Path | None) -> tuple[list[Card], list[str] | None]:
    """Write run/report.html and update the journal next to the run folders. Return the cards and the changes."""
    old = load_run(previous)[1] if previous else None
    snap, cards = load_run(run, previous=old)
    diff = changes(cards, old) if old is not None else None
    (run / "report.html").write_text(render(run, snap, cards, diff))
    write_journal(run.parent / "journal.csv", run, cards)
    return cards, diff


def _run_folders(runs: Path) -> list[Path]:
    """Run folders, oldest first. A refresh is older than a full run or a deep dive of the same day."""
    named = [(m["day"], m["refresh"] is None, f) for f in runs.iterdir() if (m := RUN_NAME.fullmatch(f.name))]
    return [f for _, _, f in sorted(named)]


def latest_run(runs: Path) -> Path | None:
    """The newest run folder with holdings.json and report.html."""
    done = [f for f in _run_folders(runs) if (f / "holdings.json").exists() and (f / "report.html").exists()]
    return done[-1] if done else None


def _agent_folders(runs: Path) -> dict[str, Path]:
    """The newest stock folder with inputs.json for each ticker, from any run or deep dive."""
    return {s.name: s for run in _run_folders(runs) for s in sorted(run.iterdir()) if (s / "inputs.json").exists()}


def refresh_run(runs: Path, today: date) -> tuple[Path, Path] | None:
    """Make runs/<today>-refresh from the latest run with new data. Return (new folder, latest run).

    Return None when the latest run is from today. The caller writes the report. A refresh folder without
    report.html is the leftover of a failed refresh, and the next refresh replaces it.
    """
    source = latest_run(runs) if runs.is_dir() else None
    if source is None:
        raise DataError(f"No folder in {runs}/ has holdings.json and report.html. Run /portfolio-review first.")
    if RUN_NAME.fullmatch(source.name)["day"] == today.isoformat():
        return None
    load_prices(BENCHMARK, refresh=True)  # one download; the stocks then read it from the cache
    target = runs / f"{today.isoformat()}-refresh"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir()
    shutil.copy2(source / "holdings.json", target / "holdings.json")
    snap = HoldingsSnapshot.model_validate_json((source / "holdings.json").read_text())
    costs = {p.ticker: p.average_price for p in snap.positions if p.kind is Kind.US_STOCK}
    agents = _agent_folders(runs)
    tried, errors = 0, []
    for folder in sorted(source.iterdir()):
        agent = agents.get(folder.name)
        if (folder / "fundamentals.json").exists() or agent:
            tried += 1
            if error := _refresh_stock(folder.name, agent, target / folder.name, costs.get(folder.name)):
                errors.append(f"{folder.name}: {error}")
        elif (folder / REFUSED).exists():  # lsea fundamentals refused the stock in the full run: no data to refresh
            (target / folder.name).mkdir()
            shutil.copy2(folder / REFUSED, target / folder.name / REFUSED)
    if tried and len(errors) == tried:  # a data source is down: keep no folder, so that the next refresh tries again
        shutil.rmtree(target)
        raise DataError(f"All {tried} stocks failed. {errors[0]}")
    return target, source


def _refresh_stock(ticker: str, agent: Path | None, out: Path, cost: float | None) -> str | None:
    """Copy the agent files of one stock and compute its engine files with new data. Return the error, or None.

    On an error, out gets refused.txt with the error, and keeps the agent files, so that the next refresh tries again.
    """
    out.mkdir()
    for name in AGENT_FILES:
        if agent and (agent / name).exists():
            shutil.copy2(agent / name, out / name)
    inputs = None
    if (out / "inputs.json").exists():
        try:
            inputs = AnalystInputs.model_validate_json((out / "inputs.json").read_text())
        except ValidationError:
            pass  # the file breaks a rule that changed after the full run: the report asks for a rerun
    try:
        fund = load_fundamentals(ticker, refresh=True)
        files = {"fundamentals": fund, "quality": quality_report(ticker)}
        analysis = None if inputs is None else analyze(fund, inputs)
        if analysis is not None:
            files["analysis"] = analysis
        files["levels"] = level_plan(ticker, analysis, cost)
    except (DataError, ValuationInputError, ValueError) as e:
        (out / REFUSED).write_text(f"Refresh failed: {str(e).rstrip('.')}. Run /portfolio-review to analyze it again.\n")
        return str(e)
    for name, model in files.items():
        (out / f"{name}.json").write_text(model.model_dump_json(indent=2) + "\n")
    return None
