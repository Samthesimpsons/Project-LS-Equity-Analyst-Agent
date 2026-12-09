"""The engine steps for one stock and for one run. The CLI commands use them."""

import re
from pathlib import Path

from lsea.contract import StockAnalysis
from lsea.data.edgar import FinancialHistory, NewFiler, load_history, load_industry
from lsea.data.prices import load_prices
from lsea.levels import LevelPlan, plan_levels
from lsea.quality import QualityReport, assess, assess_new_filer
from lsea.report import (
    DATA,
    Card,
    changes,
    load_run,
    render,
    report_path,
    runs_root,
    write_journal,
)

BENCHMARK = "SPY"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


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


def previous_run(run: Path) -> Path | None:
    """The newest run folder with holdings.json and a report that comes before run in the run order.

    The run order is the date order of the run folders (runs/data/<date>). A folder with another name is not in it.
    """
    folders = sorted(f for f in (runs_root(run) / DATA).iterdir() if DATE.fullmatch(f.name))
    if run not in folders:
        return None
    done = [f for f in folders[: folders.index(run)] if (f / "holdings.json").exists() and report_path(f).exists()]
    return done[-1] if done else None
