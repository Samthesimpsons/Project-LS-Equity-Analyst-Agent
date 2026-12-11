"""Live tests of the data layer. They download from SEC EDGAR, Yahoo Finance, and FRED."""

import time
from datetime import date

import pytest

from lsea.data.cache import DataError
from lsea.data.edgar import Concept, load_history
from lsea.data.fred import load_series
from lsea.data.fundamentals import to_fundamentals
from lsea.data.prices import load_prices

pytestmark = pytest.mark.live

TICKERS = ["AAPL", "MSFT", "GOOG", "NVDA", "MA", "META", "JPM", "MU", "PGR"]
CORE = {Concept.REVENUE, Concept.NET_INCOME, Concept.EPS_DILUTED, Concept.OCF, Concept.EQUITY}


@pytest.mark.parametrize("ticker", TICKERS)
def test_ticker_loads_without_a_manual_fix(ticker):
    start = time.perf_counter()
    history = load_history(ticker, refresh=True)
    fund = to_fundamentals(history, load_prices(ticker, refresh=True))
    seconds = time.perf_counter() - start
    missing = [c.value for c in Concept if c not in history.series]
    loaded = len(Concept) - len(missing)
    print(f"\n{ticker}: {seconds:.1f} s, {loaded}/{len(Concept)} concepts, missing {missing}")
    for flag in fund.flags:
        print(f"  flag: {flag}")
    assert CORE <= set(history.series)
    assert fund.shares > 0 and fund.price > 0


def test_a_20f_adr_is_refused_with_a_clear_reason():
    history = load_history("TSM", refresh=True)
    assert set(history.series) >= CORE
    with pytest.raises(DataError, match="20-F"):
        to_fundamentals(history, load_prices("TSM", refresh=True))


@pytest.mark.parametrize(("series", "low", "high"), [("DFF", 0.0, 20.0), ("WALCL", 1e6, 2e7)])
def test_fred_series_load_with_recent_values(series, low, high):
    s = load_series(series, refresh=True)
    day, value = s.values[-1]
    print(f"\n{series}: {len(s.values)} values, last {day} {value}")
    assert (date.today() - day).days <= 14 and low < value < high
