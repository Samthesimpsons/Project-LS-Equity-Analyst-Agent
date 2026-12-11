"""Daily and weekly series from FRED (St. Louis Fed), from the free CSV download. It needs no API key."""

import http.client
import urllib.error
import urllib.request
from datetime import date, timedelta

from lsea.contract import Strict
from lsea.data.cache import DataError, cached

FRED_TTL = timedelta(hours=12)
FRED_YEARS = 3
CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={start}"
PAGE_URL = "https://fred.stlouisfed.org/series/{series}"


class Series(Strict):
    """The values of one FRED series, oldest first. A missing value ("." or empty) is not in values."""

    series: str
    url: str
    accessed: date
    values: list[tuple[date, float]]


def load_series(series: str, refresh: bool = False) -> Series:
    """The last FRED_YEARS years of a FRED series, for example "DFF". A cache entry is used for FRED_TTL."""
    data, fetched = cached(f"fred/{series}.json", FRED_TTL, refresh, lambda: _download(series))
    values = [(date.fromisoformat(d), v) for d, v in data]
    if not values:
        raise DataError(f"FRED has no values for {series}")
    return Series(series=series, url=PAGE_URL.format(series=series), accessed=fetched.date(), values=values)


def _download(series: str) -> list[tuple[str, float]]:
    start = date.today() - timedelta(days=365 * FRED_YEARS)
    url = CSV_URL.format(series=series, start=start.isoformat())
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read().decode()
    except urllib.error.HTTPError as e:
        raise DataError(f"{url}: HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise DataError(f"{url}: {e.reason}") from None
    except (OSError, http.client.HTTPException) as e:  # for example a timeout or a cut connection during the read
        raise DataError(f"{url}: {type(e).__name__}: {e}") from None
    lines = body.strip().splitlines()
    if not lines or lines[0].split(",")[-1] != series:
        raise DataError(f"{url}: the answer is not the CSV of {series}")
    rows = [line.split(",") for line in lines[1:]]
    return [(d, float(v)) for d, v in rows if v not in ("", ".")]
