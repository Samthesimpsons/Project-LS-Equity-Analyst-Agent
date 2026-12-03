"""Daily prices from Yahoo Finance through yfinance (free and unofficial)."""

from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

from pydantic import Field

from lsea.contract import Strict
from lsea.data.cache import DataError, cached

PRICES_TTL = timedelta(days=1)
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
    """Daily closes and bars of one Yahoo symbol, oldest first. Yahoo adjusts them for splits, not for dividends.

    splits: (date, ratio) pairs. Ratio 4.0 means that one share became 4 shares on that date.
    bars: only the rows with open, high, low, and close.
    """

    symbol: str
    currency: str
    url: str
    accessed: date
    closes: list[tuple[date, float]]
    splits: list[tuple[date, float]]
    bars: list[Bar] = Field(default_factory=list)


def load_prices(symbol: str, refresh: bool = False) -> PriceHistory:
    """Load the full daily history of a Yahoo symbol, for example "MSFT" or "CSPX.L".

    The symbol is not case-sensitive. An old cache entry without bars causes a new download.
    """
    symbol = symbol.upper()
    name = f"prices/{symbol}.json.gz"
    data, fetched = cached(name, PRICES_TTL, refresh, lambda: _download(symbol))
    if "bars" not in data:
        data, fetched = cached(name, PRICES_TTL, True, lambda: _download(symbol))
    return PriceHistory(symbol=symbol, url=PRICE_URL.format(symbol=symbol), accessed=fetched.date(), **data)


def _download(symbol: str) -> dict:
    import yfinance as yf  # yfinance loads pandas, so only this function imports it.

    ticker = yf.Ticker(symbol)
    try:
        frame = ticker.history(period="max", auto_adjust=False, actions=True)
        metadata = ticker.history_metadata
    # yfinance raises its own error types, for example on a rate limit.
    except Exception as e:  # noqa: BLE001
        raise DataError(f"Yahoo Finance: {type(e).__name__}: {e}") from None
    session = metadata.get("currentTradingPeriod", {}).get("regular", {})
    if "end" in session and datetime.now(UTC) < session["end"]:  # the bar of an open session is not a close
        frame = frame[frame.index < session["end"].normalize()]
    if frame.empty:
        raise DataError(f"Yahoo Finance has no prices for {symbol}")
    closes = frame["Close"].dropna()
    rows = frame.dropna(subset=["Open", "High", "Low", "Close"])
    if rows.empty:
        raise DataError(f"Yahoo Finance has no complete daily bar (open, high, low, close) for {symbol}")
    volume = rows["Volume"].fillna(0)
    return {
        "currency": metadata["currency"],
        "closes": [(day.date().isoformat(), float(close)) for day, close in closes.items()],
        "splits": [(day.date().isoformat(), float(r)) for day, r in frame["Stock Splits"].items() if r],
        "bars": [
            (day.date().isoformat(), float(o), float(h), float(lo), float(c), float(v))
            for day, o, h, lo, c, v in zip(
                rows.index, rows["Open"], rows["High"], rows["Low"], rows["Close"], volume, strict=True
            )
        ],
    }
