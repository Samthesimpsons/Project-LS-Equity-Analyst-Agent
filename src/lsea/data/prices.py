"""Daily closes from Yahoo Finance through yfinance (free and unofficial)."""

from datetime import date, timedelta

from lsea.contract import Strict
from lsea.data.cache import DataError, cached

PRICES_TTL = timedelta(days=1)
# The page where a person can check the closes. yfinance reads the same data from the Yahoo chart API.
PRICE_URL = "https://finance.yahoo.com/quote/{symbol}/history/"


class PriceHistory(Strict):
    """Daily closes of one Yahoo symbol, oldest first.

    Yahoo adjusts the closes for splits, not for dividends.
    splits: (date, ratio) pairs. Ratio 4.0 means that one share became 4 shares on that date.
    """

    symbol: str
    currency: str
    url: str
    accessed: date
    closes: list[tuple[date, float]]
    splits: list[tuple[date, float]]


def load_prices(symbol: str, refresh: bool = False) -> PriceHistory:
    """Load the full daily history of a Yahoo symbol, for example "MSFT" or "CSPX.L"."""
    symbol = symbol.upper()  # one cache entry per symbol, whatever the case of the input
    data, fetched = cached(f"prices/{symbol}.json", PRICES_TTL, refresh, lambda: _download(symbol))
    return PriceHistory(symbol=symbol, url=PRICE_URL.format(symbol=symbol), accessed=fetched.date(), **data)


def _download(symbol: str) -> dict:
    import yfinance as yf  # yfinance loads pandas. Only this function needs it.

    ticker = yf.Ticker(symbol)
    frame = ticker.history(period="max", auto_adjust=False, actions=True)
    if frame.empty:
        raise DataError(f"Yahoo Finance has no prices for {symbol}")
    # A dividend on a day without trading gives a row with no close.
    closes = frame["Close"].dropna()
    return {
        "currency": ticker.history_metadata["currency"],
        "closes": [(day.date().isoformat(), float(close)) for day, close in closes.items()],
        "splits": [(day.date().isoformat(), float(r)) for day, r in frame["Stock Splits"].items() if r],
    }
