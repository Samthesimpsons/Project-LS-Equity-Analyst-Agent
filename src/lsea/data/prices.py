"""Daily prices from Yahoo Finance through yfinance (free and unofficial)."""

from datetime import date, timedelta
from typing import NamedTuple

from lsea.contract import Strict
from lsea.data.cache import DataError, cached

PRICES_TTL = timedelta(days=1)
# The page where a person can check the closes. yfinance reads the same data from the Yahoo chart API.
PRICE_URL = "https://finance.yahoo.com/quote/{symbol}/history/"


class Bar(NamedTuple):
    """One daily bar. Yahoo adjusts open, high, low, and close for splits, not for dividends."""

    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class PriceHistory(Strict):
    """Daily closes and bars of one Yahoo symbol, oldest first.

    Yahoo adjusts the closes for splits, not for dividends.
    splits: (date, ratio) pairs. Ratio 4.0 means that one share became 4 shares on that date.
    bars: the daily OHLCV bars. A row without open, high, low, or close is not a bar.
    """

    symbol: str
    currency: str
    url: str
    accessed: date
    closes: list[tuple[date, float]]
    splits: list[tuple[date, float]]
    bars: list[Bar] = []


def load_prices(symbol: str, refresh: bool = False) -> PriceHistory:
    """Load the full daily history of a Yahoo symbol, for example "MSFT" or "CSPX.L"."""
    symbol = symbol.upper()  # one cache entry per symbol, whatever the case of the input
    name = f"prices/{symbol}.json.gz"
    data, fetched = cached(name, PRICES_TTL, refresh, lambda: _download(symbol))
    if "bars" not in data:  # An entry from before the bars field has closes only. Download again.
        data, fetched = cached(name, PRICES_TTL, True, lambda: _download(symbol))
    return PriceHistory(symbol=symbol, url=PRICE_URL.format(symbol=symbol), accessed=fetched.date(), **data)


def _download(symbol: str) -> dict:
    import yfinance as yf  # yfinance loads pandas. Only this function needs it.

    ticker = yf.Ticker(symbol)
    frame = ticker.history(period="max", auto_adjust=False, actions=True)
    if frame.empty:
        raise DataError(f"Yahoo Finance has no prices for {symbol}")
    # A dividend on a day without trading gives a row with no close.
    closes = frame["Close"].dropna()
    rows = frame.dropna(subset=["Open", "High", "Low", "Close"])
    volume = rows["Volume"].fillna(0)
    return {
        "currency": ticker.history_metadata["currency"],
        "closes": [(day.date().isoformat(), float(close)) for day, close in closes.items()],
        "splits": [(day.date().isoformat(), float(r)) for day, r in frame["Stock Splits"].items() if r],
        "bars": [
            (day.date().isoformat(), float(o), float(h), float(lo), float(c), float(v))
            for day, o, h, lo, c, v in zip(
                rows.index, rows["Open"], rows["High"], rows["Low"], rows["Close"], volume, strict=True
            )
        ],
    }
