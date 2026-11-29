"""The idea screen (plan P10): the S&P 500 plus a watchlist, through the "High Quality Compounders" filters.

Source of the filters: the StockOracle preset in plan §3.5 (ROE >= 12%, Piotroski F-Score >= 5, average
volume >= 0.1 million, all debt gates passed, price below base value). The code computes each filter with the
same data loaders as a deep dive. The top candidates then get a full deep dive by the agents.

The screen value is [inferred]: the screen has no analyst, so the code picks the method from the business-type
suggestion and the growth from the company history. It ranks the candidates. It is not an intrinsic value.
"""

import csv
import io
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from pathlib import Path

from pydantic import Field

from lsea.analysis import MODELS, _flow, _relative_range
from lsea.contract import DISCOUNTED_METHODS, BusinessType, HoldingsSnapshot, Kind, Strict
from lsea.data.cache import DataError, cached
from lsea.data.edgar import Concept, FinancialHistory, Industry, load_history, load_industry
from lsea.data.fundamentals import to_fundamentals
from lsea.data.prices import PriceHistory, load_prices
from lsea.quality import RankName, Status, _latest, _table, assess
from lsea.valuation import Balance, Growth, Method, ValuationInputError

UNIVERSE_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
UNIVERSE_TTL = timedelta(days=7)

ROE_MIN = 0.12
PIOTROSKI_MIN = 5
VOLUME_MIN = 100_000.0  # shares a day
VOLUME_DAYS = 63  # [inferred] about 3 months of trading days

# The screen value [inferred]. rules.md gives the defaults: 8% discount rate, 4% in stage 3.
SCREEN_RATE = 0.08
GROWTH_CAP = 0.15  # the base growth stays below the bull cap of 25% (rules.md section 3)
FADE = 0.75  # stage 2 = 0.75 x stage 1, as in the MA example: 12% then 9% (part-2-notes.md:165)
STAGE3 = 0.04
# One method per business type. Cyclicals are trade only (plan decision 11); outside_method has no value.
SCREEN_METHOD = {
    BusinessType.CONSISTENT_FCF: Method.DFCF_20,
    BusinessType.TEMPORARY_CAPEX: Method.DFCF_20,
    BusinessType.CONSISTENT_OCF: Method.DCF_20,
    BusinessType.CONSISTENT_EARNINGS: Method.MEAN_PE,
    BusinessType.FINANCIAL: Method.DNI_20,
    BusinessType.BANK: Method.MEAN_PB,
    BusinessType.UNPROFITABLE_GROWTH: Method.MEAN_PS,
}

RULE_NAMES = ("ROE", "Piotroski", "average volume", "debt gates", "no screen value", "price", "no data")
RULES = [
    f"ROE (net income / equity, latest fiscal year) >= {ROE_MIN:.0%}",
    f"Piotroski F-Score >= {PIOTROSKI_MIN} of 9 (a test with a missing input gives no point)",
    f"average volume of the last {VOLUME_DAYS} trading days >= {VOLUME_MIN:,.0f} shares",
    "all 4 debt gates pass (an unknown gate is not a pass)",
    f"price below the screen value: the method of the suggested business type; discounted methods use the "
    f"10-year OCF growth (net income growth for DNI-20) capped at {GROWTH_CAP:.0%} for years 1-5, "
    f"{FADE} x that for years 6-10, {STAGE3:.0%} after, at {SCREEN_RATE:.0%} [inferred]",
]


class Candidate(Strict):
    """One screened stock. failed: each filter that fails, or the data error. An empty list is a pass."""

    ticker: str
    source: str  # "S&P 500" or "watchlist"
    name: str = ""
    price: float | None = None
    roe: float | None = None
    piotroski: int | None = None
    piotroski_known: int = 0
    avg_volume: float | None = None
    business_type: BusinessType | None = None
    method: Method | None = None
    growth: float | None = None
    value: float | None = None
    price_to_value: float | None = None
    held: bool = False
    failed: list[str] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failed


class Screen(Strict):
    """The screen result. candidates: the passed stocks first, lowest price ÷ value first, then the rest."""

    as_of: date
    universe_url: str
    universe_accessed: date
    rules: list[str]
    screened: int
    passed: int
    seconds: float
    candidates: list[Candidate]
    deep_dive: list[str]  # the top passed stocks that are not held; the report shows them as new ideas

    def failed_by_rule(self) -> dict[str, int]:
        """How many stocks fail each rule. A stock can fail more than one rule."""
        out: dict[str, int] = {}
        for c in self.candidates:
            for rule in {next((r for r in RULE_NAMES if f.startswith(r)), f) for f in c.failed}:
                out[rule] = out.get(rule, 0) + 1
        return out


# --- Piotroski F-Score --------------------------------------------------------------------


def piotroski(history: FinancialHistory) -> dict[str, bool | None]:
    """The 9 tests of the Piotroski F-Score for the latest fiscal year against the year before (Piotroski 2000).

    None: an input is missing. [inferred]: leverage is total debt / total assets; without gross profit, the
    margin test uses the operating margin; the share test uses the diluted share count.
    """
    t = _table(history)
    fy = _latest(t)

    def v(concept: Concept, year: int) -> float | None:
        return t.get(concept, {}).get(year)

    def ratio(a: Concept, b: Concept, year: int, b_year: int | None = None) -> float | None:
        x, y = v(a, year), v(b, year if b_year is None else b_year)
        return x / y if x is not None and y else None

    def above(x: float | None, y: float | None) -> bool | None:
        return None if x is None or y is None else x > y

    margin = Concept.GROSS_PROFIT if v(Concept.GROSS_PROFIT, fy) is not None else Concept.OPERATING_INCOME
    return {
        "net_income_positive": above(v(Concept.NET_INCOME, fy), 0.0),
        "ocf_positive": above(v(Concept.OCF, fy), 0.0),
        "roa_up": above(ratio(Concept.NET_INCOME, Concept.TOTAL_ASSETS, fy, fy - 1),
                        ratio(Concept.NET_INCOME, Concept.TOTAL_ASSETS, fy - 1, fy - 2)),
        "ocf_above_net_income": above(v(Concept.OCF, fy), v(Concept.NET_INCOME, fy)),
        "leverage_down": above(ratio(Concept.TOTAL_DEBT, Concept.TOTAL_ASSETS, fy - 1),
                               ratio(Concept.TOTAL_DEBT, Concept.TOTAL_ASSETS, fy)),
        "current_ratio_up": above(ratio(Concept.CURRENT_ASSETS, Concept.CURRENT_LIABILITIES, fy),
                                  ratio(Concept.CURRENT_ASSETS, Concept.CURRENT_LIABILITIES, fy - 1)),
        "no_new_shares": None if None in (s := (v(Concept.DILUTED_SHARES, fy), v(Concept.DILUTED_SHARES, fy - 1)))
        else s[0] <= s[1],
        "gross_margin_up": above(ratio(margin, Concept.REVENUE, fy), ratio(margin, Concept.REVENUE, fy - 1)),
        "asset_turnover_up": above(ratio(Concept.REVENUE, Concept.TOTAL_ASSETS, fy, fy - 1),
                                   ratio(Concept.REVENUE, Concept.TOTAL_ASSETS, fy - 1, fy - 2)),
    }


# --- one stock ----------------------------------------------------------------------------


def screen_one(
    ticker: str, source: str, history: FinancialHistory, prices: PriceHistory, industry: Industry | None = None
) -> Candidate:
    """Apply each filter to one stock. A failed filter does not stop the others: the result lists all of them."""
    fund = to_fundamentals(history, prices)
    quality = assess(history, industry, prices.splits)
    c: dict = {"ticker": ticker, "source": source, "name": history.name, "price": fund.price}
    failed = c["failed"] = []

    t = _table(history)
    fy = _latest(t)
    income, equity = t.get(Concept.NET_INCOME, {}).get(fy), t.get(Concept.EQUITY, {}).get(fy)
    roe = c["roe"] = income / equity if income is not None and equity and equity > 0 else None
    if roe is None or roe < ROE_MIN:
        failed.append(f"ROE {'unknown' if roe is None else f'{roe:.1%}'} (rule >= {ROE_MIN:.0%})")

    tests = piotroski(history)
    score = c["piotroski"] = sum(x is True for x in tests.values())
    known = c["piotroski_known"] = sum(x is not None for x in tests.values())
    if score < PIOTROSKI_MIN:
        failed.append(f"Piotroski {score} of 9, {known} tests known (rule >= {PIOTROSKI_MIN})")

    recent = prices.bars[-VOLUME_DAYS:]
    volume = c["avg_volume"] = sum(b.volume for b in recent) / len(recent) if recent else None
    if volume is None or volume < VOLUME_MIN:
        failed.append(f"average volume {volume or 0:,.0f} (rule >= {VOLUME_MIN:,.0f})")

    if bad := [f"{name} {gate.status}" for name, gate in quality.gates.items() if gate.status is not Status.PASS]:
        failed.append(f"debt gates not all passed: {', '.join(bad)}")

    business = c["business_type"] = quality.suggestion.business_type
    method = c["method"] = SCREEN_METHOD.get(business)
    if method is None:
        why = "trade only, plan decision 11" if business is BusinessType.CYCLICAL else "no method fits"
        failed.append(f"no screen value: {business} ({why})")
        return Candidate(**c)
    try:
        if method in DISCOUNTED_METHODS:
            measure = "net_income" if method is Method.DNI_20 else "ocf"
            g = c["growth"] = min(max(quality.ranks[RankName.GROWTH].measures[measure].value or 0.0, 0.0), GROWTH_CAP)
            balance = Balance(debt=fund.debt, cash=fund.cash, shares=fund.shares)
            model = MODELS[method]
            value = model(_flow(fund, method, business), Growth(g, g * FADE, STAGE3), SCREEN_RATE, balance).value
        else:
            value = _relative_range(fund, method)[1]
    except ValuationInputError as e:
        failed.append(f"no screen value: {e}")
        return Candidate(**c)
    c["value"] = value
    ratio = c["price_to_value"] = fund.price / value if value > 0 else None
    if ratio is None or ratio >= 1:
        failed.append(f"price {fund.price:,.2f} is not below the screen value {value:,.2f}")
    return Candidate(**c)


# --- the whole screen ---------------------------------------------------------------------


def _load(ticker: str) -> tuple[FinancialHistory, PriceHistory, Industry]:
    history = load_history(ticker)
    return history, load_prices(ticker), load_industry(history.cik)


def screen(
    entries: Iterable[tuple[str, str]],
    held: set[str],
    top: int,
    load: Callable[[str], tuple[FinancialHistory, PriceHistory, Industry | None]] | None = None,
    universe: tuple[str, date] = (UNIVERSE_URL, date.today()),
) -> Screen:
    """Screen each (ticker, source) once. The top passed stocks that are not held get a deep dive."""
    load = load or _load
    start, out, seen = time.monotonic(), [], set()
    entries = [(t, s) for t, s in entries if not (t in seen or seen.add(t))]
    for i, (ticker, source) in enumerate(entries, 1):
        try:
            c = screen_one(ticker, source, *load(ticker))
        except (DataError, ValuationInputError, ValueError) as e:
            c = Candidate(ticker=ticker, source=source, failed=[f"no data: {e}"])
        out.append(c.model_copy(update={"held": ticker in held}))
        if i % 25 == 0:
            print(f"screen: {i} of {len(entries)}", file=sys.stderr)
    passed = sorted((c for c in out if c.passed), key=lambda c: c.price_to_value)
    rest = sorted((c for c in out if not c.passed), key=lambda c: c.ticker)
    return Screen(
        as_of=date.today(), universe_url=universe[0], universe_accessed=universe[1], rules=RULES,
        screened=len(out), passed=len(passed), seconds=round(time.monotonic() - start, 1),
        candidates=passed + rest, deep_dive=[c.ticker for c in passed if not c.held][:top],
    )


def load_universe(refresh: bool = False) -> tuple[list[str], date]:
    """The S&P 500 tickers in the SEC and Yahoo form (BRK.B -> BRK-B). Use the cache for 7 days."""

    def fetch() -> str:
        try:
            with urllib.request.urlopen(UNIVERSE_URL, timeout=60) as response:
                return response.read().decode()
        except urllib.error.URLError as e:
            raise DataError(f"{UNIVERSE_URL}: {e}") from None

    text, fetched = cached("universe/sp500.json", UNIVERSE_TTL, refresh, fetch)
    return [row["Symbol"].replace(".", "-") for row in csv.DictReader(io.StringIO(text))], fetched.date()


def read_watchlist(path: Path) -> list[str]:
    """One ticker per line. A '#' starts a comment."""
    lines = (line.split("#")[0].strip() for line in path.read_text().splitlines())
    return [line.upper().replace(".", "-") for line in lines if line]


def run(folder: Path, watchlist: Path | None, top: int) -> Screen:
    """Screen the S&P 500 and the watchlist. Skip the US stocks in folder/holdings.json for the deep dives."""
    tickers, accessed = load_universe()
    entries = [(t, "S&P 500") for t in tickers] + [(t, "watchlist") for t in (read_watchlist(watchlist) if watchlist else [])]
    held = set()
    if (folder / "holdings.json").exists():
        snap = HoldingsSnapshot.model_validate_json((folder / "holdings.json").read_text())
        held = {p.ticker for p in snap.positions if p.kind is Kind.US_STOCK}
    result = screen(entries, held, top, universe=(UNIVERSE_URL, accessed))
    (folder / "screen.json").write_text(result.model_dump_json(indent=2))
    return result
