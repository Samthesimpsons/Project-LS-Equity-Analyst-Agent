"""Valuation inputs (Fundamentals) from a FinancialHistory and a PriceHistory.

v1 rules:
- Values come from the latest fiscal year (FY), not from the trailing twelve months (TTM).
- Per-share values and share counts change to the current share basis of the Yahoo closes:
  a split after the filing date of a value divides the per-share value and multiplies the share count.
- Multiples use the last close on or before each fiscal-year end, for the last YEARS fiscal years.
- The code does not hide a gap. It leaves the value out and adds a flag.
- Debt includes finance lease liabilities. Cash includes noncurrent marketable debt securities.
  Book value is common equity: total equity minus preferred stock.
- Only 10-K filers that report in the price currency get Fundamentals (plan decision 9).
  For a 20-F filer (often an ADR), the price and the per-share values can have different bases.
"""

import math
from bisect import bisect_right
from datetime import date

from lsea.contract import Fundamentals, Source
from lsea.data.cache import DataError
from lsea.data.edgar import OPTIONAL, Concept, Fact, FinancialHistory, load_history
from lsea.data.prices import PriceHistory, load_prices

YEARS = 10
MILLION = 1e6
# [inferred] The span of eps_growth: the same 5 years as the mean multiples.
EPS_GROWTH_YEARS = 5
# A 20-F filer has 4 months after its year end to file. 16 months covers a full year and the filing time.
STALE_DAYS = 490
# Candidates that give cash without short-term investments.
CASH_ONLY = frozenset({
    "us-gaap:CashAndCashEquivalentsAtCarryingValue",
    "us-gaap:Cash",
    "ifrs-full:CashAndCashEquivalents",
})


def load_fundamentals(ticker: str, refresh: bool = False) -> Fundamentals:
    """Load Fundamentals for a US-listed ticker. The ticker is also the Yahoo symbol."""
    return to_fundamentals(load_history(ticker, refresh), load_prices(ticker, refresh))


def to_fundamentals(history: FinancialHistory, prices: PriceHistory) -> Fundamentals:
    """Build the latest-year valuation inputs, the 10-year multiples, the sources, and the flags."""
    by_year = {concept: {f.fy: f for f in facts} for concept, facts in history.series.items()}

    def get(concept: Concept, fy: int) -> Fact | None:
        return by_year.get(concept, {}).get(fy)

    latest = max(fy for years in by_year.values() for fy in years)
    ends = {}
    for years in by_year.values():
        for f in years.values():
            ends[f.fy] = max(ends.get(f.fy, f.end), f.end)
    forms = sorted({f.form for years in by_year.values() for f in years.values() if f.fy == latest})
    if not all(form.startswith("10-K") for form in forms) or prices.currency != history.currency:
        raise DataError(
            f"{history.ticker}: FY{latest} forms {forms}, reporting currency {history.currency}, "
            f"price currency {prices.currency}. v1 analyzes only 10-K filers that report in the price currency."
        )
    as_of, price = prices.closes[-1]
    flags = [f"FY values, not TTM: the latest fiscal year is FY{latest}, which ends {ends[latest]}"]
    if (age := (as_of - ends[latest]).days) > STALE_DAYS:
        flags.append(f"stale: the latest fiscal year ends {ends[latest]}, {age} days before {as_of}")
    flags += [f"concept {c} missing" for c in Concept if c not in by_year and c not in OPTIONAL]

    def split_factor(filed: date) -> float:
        return math.prod(ratio for day, ratio in prices.splits if day > filed)

    derived_shares: set[int] = set()

    def shares(fy: int) -> float | None:
        """Diluted shares in millions, on the current basis."""
        if f := get(Concept.DILUTED_SHARES, fy):
            return f.value * split_factor(f.filed) / MILLION
        income, eps = get(Concept.NET_INCOME, fy), get(Concept.EPS_DILUTED, fy)
        if income and eps and eps.value:
            derived_shares.add(fy)
            return income.value / eps.value * split_factor(eps.filed) / MILLION
        return None

    def eps(fy: int) -> float | None:
        f = get(Concept.EPS_DILUTED, fy)
        return f.value / split_factor(f.filed) if f else None

    def millions(concept: Concept, fy: int) -> float | None:
        f = get(concept, fy)
        return f.value / MILLION if f else None

    def capex(fy: int) -> float | None:
        # CapEx is spend. A few filers tag the payment as a negative number.
        f = get(Concept.CAPEX, fy)
        return abs(f.value) / MILLION if f else None

    def per_share(concept: Concept, fy: int) -> float | None:
        amount, count = millions(concept, fy), shares(fy)
        return amount / count if amount is not None and count else None

    def book_per_share(fy: int) -> float | None:
        equity, count = millions(Concept.EQUITY, fy), shares(fy)
        if equity is None or not count:
            return None
        return (equity - (millions(Concept.PREFERRED_STOCK, fy) or 0.0)) / count

    def margin(fy: int) -> float | None:
        income, revenue = millions(Concept.NET_INCOME, fy), millions(Concept.REVENUE, fy)
        return income / revenue if income is not None and revenue else None

    dates = [day for day, _ in prices.closes]

    def multiple(per_share_value: float | None, fy: int) -> float | None:
        # A year without a value can also have no year end: a young company has fewer than YEARS fiscal years.
        if per_share_value is None or per_share_value == 0:
            return None
        i = bisect_right(dates, ends[fy])
        if i == 0:
            return None
        return prices.closes[i - 1][1] / per_share_value

    def history_of(name: str, value_of) -> list[float]:
        values = {fy: value_of(fy) for fy in range(latest - YEARS + 1, latest + 1)}
        if skipped := [fy for fy, v in values.items() if v is None]:
            flags.append(f"{name} has no value for {_years(skipped)}")
        return [v for v in values.values() if v is not None]

    count = shares(latest)
    if not count:
        raise DataError(
            f"{history.ticker}: no diluted share count and no diluted EPS for FY{latest} in SEC companyfacts. "
            "A company with more than one share class often reports them per share class, which companyfacts "
            "leaves out."
        )

    def balance(concept: Concept) -> float:
        value = millions(concept, latest)
        if value is None:
            flags.append(f"{concept} has no FY{latest} value; it is set to 0")
            return 0.0
        return value

    debt, cash = balance(Concept.TOTAL_DEBT), balance(Concept.CASH)
    if (f := get(Concept.CASH, latest)) and f.tag in CASH_ONLY:
        flags.append(f"cash_and_sti uses {f.tag} only; short-term investments can be missing")
    if leases := millions(Concept.FINANCE_LEASES, latest):
        debt += leases
        flags.append(f"debt includes finance lease liabilities of {leases:,.0f}")
    if securities := millions(Concept.LONG_TERM_INVESTMENTS, latest):
        cash += securities
        flags.append(f"cash includes long-term marketable securities of {securities:,.0f}")
    if preferred := millions(Concept.PREFERRED_STOCK, latest):
        flags.append(f"book value leaves out preferred stock of {preferred:,.0f}")

    ocf, spend = millions(Concept.OCF, latest), capex(latest)
    capex_history = history_of("capex_history", capex)
    pe = history_of("pe_history", lambda fy: multiple(eps(fy), fy))
    ps = history_of("ps_history", lambda fy: multiple(per_share(Concept.REVENUE, fy), fy))
    pb = history_of("pb_history", lambda fy: multiple(book_per_share(fy), fy))
    margins = history_of("margin_history", margin)
    if eps(latest) is not None:
        flags.append("eps_without_nri is GAAP diluted EPS: it includes non-recurring items")
    eps_start, eps_end = eps(latest - EPS_GROWTH_YEARS), eps(latest)
    eps_growth = None
    if eps_start and eps_end and eps_start > 0 and eps_end > 0:
        eps_growth = (eps_end / eps_start) ** (1 / EPS_GROWTH_YEARS) - 1
    else:
        flags.append(
            f"eps_growth has no value: diluted EPS of FY{latest - EPS_GROWTH_YEARS} or FY{latest} "
            "is missing or not positive"
        )
    if derived_shares:
        flags.append(f"diluted shares = net income / diluted EPS for {_years(sorted(derived_shares))}")

    # The filings that reported the latest-year values. Usually this is one annual report.
    filings = {f.url: f for years in by_year.values() for f in years.values() if f.fy == latest}
    sources = [
        Source(
            claim=f"SEC EDGAR companyfacts for {history.name} (CIK {history.cik}), {history.taxonomy} facts",
            url=history.url,
            accessed=history.accessed,
        ),
        *(
            Source(
                claim=f"FY{latest} values: {f.form} filed {f.filed}, read through companyfacts",
                url=url,
                accessed=history.accessed,
            )
            for url, f in sorted(filings.items())
        ),
        Source(
            claim=f"Yahoo Finance close of {prices.symbol}, split-adjusted: {price} {prices.currency}, {as_of}",
            url=prices.url,
            accessed=prices.accessed,
        ),
    ]
    return Fundamentals(
        ticker=history.ticker,
        as_of=as_of,
        price=price,
        currency=history.currency,
        shares=count,
        debt=debt,
        cash=cash,
        fcf=ocf - spend if ocf is not None and spend is not None else None,
        ocf=ocf,
        net_income=millions(Concept.NET_INCOME, latest),
        capex_history=capex_history,
        eps_without_nri=eps(latest),
        eps_growth=eps_growth,
        sales_per_share=per_share(Concept.REVENUE, latest),
        book_per_share=book_per_share(latest),
        pe_history=pe,
        ps_history=ps,
        pb_history=pb,
        margin_history=margins,
        sources=sources,
        flags=flags,
    )


def _years(years: list[int]) -> str:
    """Write sorted years as ranges: [2016, 2017, 2018, 2021] gives "FY2016-FY2018, FY2021"."""
    runs: list[list[int]] = []
    for fy in years:
        if runs and fy == runs[-1][-1] + 1:
            runs[-1].append(fy)
        else:
            runs.append([fy])
    return ", ".join(f"FY{r[0]}" if len(r) == 1 else f"FY{r[0]}-FY{r[-1]}" for r in runs)
