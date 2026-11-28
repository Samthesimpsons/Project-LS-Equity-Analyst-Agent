"""Live check of the data layer (plan phase P3): 10 tickers load without a manual fix.

The tickers include a bank (JPM), a cyclical (MU), and an insurer (PGR).
An ADR that files a 20-F (TSM) must give a clear refusal (plan decision 9).
These tests download from SEC EDGAR and Yahoo Finance, so the default test run leaves them out.
Run them with: uv run pytest -m live -s
"""

import time

import pytest

from lsea.data.cache import DataError
from lsea.data.edgar import Concept, load_history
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
    assert set(history.series) >= CORE  # The IFRS facts still parse.
    with pytest.raises(DataError, match="20-F"):
        to_fundamentals(history, load_prices("TSM", refresh=True))
