"""The engine steps for one stock and for one run. The CLI commands and the daily refresh use them."""

import json
import re
import shutil
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.contract import AnalystInputs, HoldingsSnapshot, Kind, StockAnalysis
from lsea.data.cache import DataError
from lsea.data.edgar import FinancialHistory, NewFiler, load_history, load_industry
from lsea.data.fundamentals import load_fundamentals
from lsea.data.prices import load_prices
from lsea.levels import LevelPlan, plan_levels
from lsea.quality import QualityReport, assess, assess_new_filer
from lsea.report import (
    DATA,
    REFRESH,
    REFUSED,
    Card,
    changes,
    load_run,
    render,
    report_path,
    runs_root,
    write_journal,
)
from lsea.valuation import ValuationInputError

BENCHMARK = "SPY"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
AGENT_FILES = ("inputs.json", "bear.json")


def quality_report(ticker: str, refresh: bool = False) -> QualityReport:
    history = load_history(ticker, refresh=refresh)
    industry = load_industry(history.cik, refresh=refresh)
    if isinstance(history, NewFiler):
        return assess_new_filer(history, industry)
    splits = load_prices(history.ticker, refresh=refresh).splits
    return assess(history, industry, splits)


def level_plan(ticker: str, analysis: StockAnalysis | None, cost: float | None, refresh: bool = False) -> LevelPlan:
    prices = load_prices(ticker, refresh=refresh)
    benchmark = load_prices(BENCHMARK, refresh=refresh)
    history = None if analysis is None else load_history(prices.symbol, refresh=refresh)
    return plan_levels(
        prices.symbol,
        prices.bars,
        prices.bars[-1].day,
        benchmark=benchmark.bars,
        analysis=analysis,
        history=history if isinstance(history, FinancialHistory) else None,  # a NewFiler has no annual facts
        cost=cost,
    )


def write_report(run: Path, previous: Path | None) -> tuple[list[Card], list[str] | None]:
    """Write the report and the journal of a run. Return the cards and the changes."""
    old = load_run(previous)[1] if previous else None
    snap, cards = load_run(run, previous=old)
    diff = changes(cards, old) if old is not None else None
    path = report_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(run, snap, cards, diff))
    write_journal(run, cards)
    return cards, diff


def price_date(run: Path) -> date | None:
    """The newest close in the levels.json files of a run folder, or None when it has none."""
    days = []
    for levels in run.glob("*/levels.json"):
        try:
            days.append(date.fromisoformat(json.loads(levels.read_text())["as_of"]))
        except (ValueError, KeyError):
            continue  # a file that a stopped run left half-written
    return max(days, default=None)


def _run_folders(runs: Path) -> list[Path]:
    """Run folders, oldest first: by date, then by the date of their close, then a refresh before a full run.

    A full run during a US session gets the close of the day before. A refresh after the close of that day is newer.
    """
    data = runs / DATA
    named = [
        (f.name, price_date(f) or date.min, folder == data, f)
        for folder in (data, data / REFRESH)
        if folder.is_dir()
        for f in folder.iterdir()
        if DATE.fullmatch(f.name)
    ]
    return [f for *_, f in sorted(named)]


def _done_runs(runs: Path) -> list[Path]:
    """The run folders with holdings.json and a report, oldest first."""
    return [f for f in _run_folders(runs) if (f / "holdings.json").exists() and report_path(f).exists()]


def latest_run(runs: Path) -> Path | None:
    """The newest run folder with holdings.json and a report."""
    done = _done_runs(runs)
    return done[-1] if done else None


def _agent_folders(runs: Path) -> dict[str, Path]:
    """The newest stock folder with inputs.json for each ticker, from any run or deep dive."""
    return {s.name: s for run in _run_folders(runs) for s in sorted(run.iterdir()) if (s / "inputs.json").exists()}


def previous_run(run: Path) -> Path | None:
    """The newest run folder with holdings.json and a report that comes before run in the run order."""
    folders = _run_folders(runs_root(run))
    if run not in folders:
        return None
    done = _done_runs(runs_root(run))
    earlier = [f for f in folders[: folders.index(run)] if f in done]
    return earlier[-1] if earlier else None


def refresh_run(runs: Path, today: date) -> tuple[Path, Path] | None:
    """Make runs/data/refresh/<today> from the latest run with new data. Return (new folder, source run).

    Copy holdings.json of the source run and the newest agent files of each stock. Use no agent and no IBKR access.
    The source is the latest run other than runs/data/refresh/<today>, which this refresh replaces.
    Return None when the latest run has the newest US close (the last SPY bar). The caller writes the report.
    Raise DataError when no run is complete or all stocks fail. The next refresh replaces a folder without a report.
    """
    target = runs / DATA / REFRESH / today.isoformat()
    done = _done_runs(runs) if runs.is_dir() else []
    sources = [run for run in done if run != target]
    if not sources:
        raise DataError(f"No run in {runs}/{DATA}/ has holdings.json and a report. Run /portfolio-review first.")
    newest = load_prices(BENCHMARK, refresh=True).bars[-1].day  # one download; the stocks then read it from the cache
    if (price_date(done[-1]) or date.min) >= newest:
        return None
    source = sources[-1]
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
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
        elif (folder / REFUSED).exists():
            (target / folder.name).mkdir()
            shutil.copy2(folder / REFUSED, target / folder.name / REFUSED)
    if tried and len(errors) == tried:
        shutil.rmtree(target)
        raise DataError(f"All {tried} stocks failed. {errors[0]}")
    return target, source


def _refresh_stock(ticker: str, agent: Path | None, out: Path, cost: float | None) -> str | None:
    """Copy the agent files of one stock and compute its engine files with new data. Return the error, or None.

    On any error, write refused.txt to out and keep the agent files, so that the next refresh tries again.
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
            pass  # the report asks for a rerun when inputs.json breaks a new rule
    try:
        fund = load_fundamentals(ticker, refresh=True)
        files = {"fundamentals": fund, "quality": quality_report(ticker)}
        analysis = None if inputs is None else analyze(fund, inputs)
        if analysis is not None:
            files["analysis"] = analysis
        files["levels"] = level_plan(ticker, analysis, cost)
    # One stock must not stop the refresh of the others.
    except Exception as e:  # noqa: BLE001
        error = str(e) if isinstance(e, (DataError, ValuationInputError, ValueError)) else f"{type(e).__name__}: {e}"
        (out / REFUSED).write_text(f"Refresh failed: {error.rstrip('.')}. Run /portfolio-review to analyze it again.\n")
        return error
    for name, model in files.items():
        (out / f"{name}.json").write_text(model.model_dump_json(indent=2) + "\n")
    return None
