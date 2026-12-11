"""The engine steps for one stock and for one run. The CLI commands use them."""

import re
from pathlib import Path

from lsea.contract import StockAnalysis
from lsea.data.cache import DataError
from lsea.data.edgar import FinancialHistory, NewFiler, load_history, load_industry
from lsea.data.fred import load_series
from lsea.data.fundamentals import load_fundamentals
from lsea.data.prices import load_prices
from lsea.levels import LevelPlan, plan_levels
from lsea.peers import PeerRow, PeerTable, compare, peer_row
from lsea.quality import QualityReport, assess, assess_new_filer
from lsea.regime import Regime, regime
from lsea.report import (
    DATA,
    Card,
    load_run,
    render,
    render_index,
    report_path,
    runs_root,
)

BENCHMARK = "SPY"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SITE = "site"


def quality_report(ticker: str, refresh: bool = False) -> QualityReport:
    history = load_history(ticker, refresh=refresh)
    industry = load_industry(history.cik, refresh=refresh)
    if isinstance(history, NewFiler):
        return assess_new_filer(history, industry)
    splits = load_prices(history.ticker, refresh=refresh).splits
    return assess(history, industry, splits)


def peer_table(ticker: str, peers: list[str], refresh: bool = False) -> PeerTable:
    """The peer table of a stock. A peer that the engine cannot load gets a row with the error. The stock must load."""
    rows = [peer_row(load_fundamentals(ticker, refresh), quality_report(ticker, refresh))]
    for peer in peers:
        try:
            rows.append(peer_row(load_fundamentals(peer, refresh), quality_report(peer, refresh)))
        except DataError as e:
            rows.append(PeerRow(ticker=peer, error=str(e)))
    return compare(rows)


def fed_regime(refresh: bool = False) -> Regime:
    """The Fed quadrant from FRED: the policy rate (DFF) and the balance sheet (WALCL)."""
    return regime(load_series("DFF", refresh), load_series("WALCL", refresh))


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


def write_report(run: Path, previous: Path | None) -> list[Card]:
    """Write the report of a run. Return the cards.

    previous: the last run folder. The stop check and the moat-downgrade exit compare with it.
    """
    old = load_run(previous)[1] if previous else None
    snap, cards = load_run(run, previous=old)
    path = report_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(run, snap, cards))
    return cards


def review_runs(root: Path) -> list[Path]:
    """The finished reviews under root (runs/), in date order: runs/data/<date> folders with holdings.json and a report.

    A folder with another name is not in the run order. A deep dive has no holdings.json.
    """
    folders = sorted(f for f in (root / DATA).iterdir() if DATE.fullmatch(f.name))
    return [f for f in folders if (f / "holdings.json").exists() and report_path(f).exists()]


def previous_run(run: Path) -> Path | None:
    """The newest finished review that comes before run in the run order (review_runs).

    A ValueError for a folder that is not in runs/data (runs_root).
    """
    root = runs_root(run)
    if not DATE.fullmatch(run.name):
        return None
    done = [f for f in review_runs(root) if f.name < run.name]
    return done[-1] if done else None


def write_site(root: Path) -> list[str]:
    """Write root/site/: one page per finished review, and index.html, which opens the newest. Return the dates.

    Each page is the report of its review, made again with the current code, so all pages have one layout.
    Its header has a menu of all review dates, newest first. The page of a date that is gone is removed.
    """
    runs = review_runs(root)[::-1]
    if not runs:
        raise ValueError(f"no finished review (holdings.json and a report) in {root / DATA}")
    out = root / SITE
    out.mkdir(exist_ok=True)
    for page in out.glob("*.html"):
        page.unlink()
    dates = [r.name for r in runs]
    for run in runs:
        previous = previous_run(run)
        snap, cards = load_run(run, previous=load_run(previous)[1] if previous else None)
        (out / f"{run.name}.html").write_text(render(run, snap, cards, dates))
    (out / "index.html").write_text(render_index(dates[0]))
    return dates
