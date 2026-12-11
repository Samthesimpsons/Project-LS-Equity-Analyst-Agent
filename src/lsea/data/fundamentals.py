"""Valuation inputs (Fundamentals) from a FinancialHistory and a PriceHistory."""

import math
from bisect import bisect_right
from datetime import date

from lsea.contract import Fundamentals, Source
from lsea.data.cache import DataError
from lsea.data.edgar import OPTIONAL, QUARTER_CONCEPTS, Concept, Fact, FinancialHistory, NewFiler, load_history
from lsea.data.prices import PriceHistory, load_prices
from lsea.levels import ATR_DAYS

YEARS = 10
NEW_LISTING_DAYS = 730
MILLION = 1e6
EPS_GROWTH_YEARS = 5
STALE_DAYS = 490
PARENT_SHARE_MIN = 0.5  # [inferred] below this share of the equity, debt and cash are the parent share
GAINS_TAX = 0.21  # [inferred] the US federal rate: EPS without NRI leaves out investment gains after this tax
CASH_ONLY = frozenset(
    {
        "us-gaap:CashAndCashEquivalentsAtCarryingValue",
        "us-gaap:Cash",
        "ifrs-full:CashAndCashEquivalents",
    }
)


def load_fundamentals(ticker: str, refresh: bool = False) -> Fundamentals:
    """Load Fundamentals for a US-listed ticker. The ticker is also the Yahoo symbol."""
    history, prices = load_history(ticker, refresh), load_prices(ticker, refresh)
    if isinstance(history, NewFiler):
        return new_listing_fundamentals(history, prices)
    return to_fundamentals(history, prices)


def to_fundamentals(history: FinancialHistory, prices: PriceHistory) -> Fundamentals:
    """Build the latest valuation inputs, the 10-year multiples, the sources, and the flags.

    When a 10-Q follows the latest fiscal year, the flows are TTM: the year, plus the year to date, less the same span
    a year before. The balance sheet and the diluted shares of the last 3 months then come from that 10-Q. A value
    that the 10-Q does not give comes from the year, with a flag. The 10-year histories use fiscal years.
    A gap gives a flag, not a guessed value. CapEx is positive spend.
    Per-share values and share counts use the split basis of the closes.
    Multiples use the last close up to each year end. Debt includes finance leases.
    Cash includes noncurrent marketable debt securities. When noncontrolling interests own most of the equity, debt
    and cash are the parent share. EPS and margins leave out investment gains after tax.
    Book value excludes preferred stock. Book value per share
    uses the common shares at the year end, else the diluted shares.
    Only 10-K filers that report in the price currency get Fundamentals.
    """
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
            f"price currency {prices.currency}. Version 1 analyzes only 10-K filers that report in the price currency."
        )
    as_of, price = prices.closes[-1]
    interim = history.interim
    end = next(iter(interim.values())).value.end if interim else ends[latest]
    if interim:
        flags = [
            (
                f"TTM values to {end}: FY{latest}, plus the year to date of the 10-Q, less the same span a year before. "
                f"Balance sheet values are at {end}. The diluted shares are for the 3 months to {end}"
            )
        ]
    else:
        flags = [f"FY values: no 10-Q follows FY{latest}, which ends {ends[latest]}"]
    if (age := (as_of - end).days) > STALE_DAYS:
        flags.append(f"stale: the latest values end {end}, {age} days before {as_of}")
    flags += [f"concept {c} missing" for c in Concept if c not in by_year and c not in OPTIONAL]

    def split_factor(filed: date) -> float:
        return math.prod(ratio for day, ratio in prices.splits if day > filed)

    derived_shares: set[int] = set()

    def shares(fy: int) -> float | None:
        """Diluted shares in millions, on the current basis. A count of 0 is missing, as in the quality flags."""
        if (f := get(Concept.DILUTED_SHARES, fy)) and f.value > 0:
            return f.value * split_factor(f.filed) / MILLION
        income, eps = get(Concept.NET_INCOME, fy), get(Concept.EPS_DILUTED, fy)
        if income and eps and eps.value:
            derived_shares.add(fy)
            return income.value / eps.value * split_factor(eps.filed) / MILLION
        return None

    gain_years: set[int] = set()

    def gains_after_tax(fy: int) -> float:
        """The investment gains of a year after tax, in millions. Missing gives 0."""
        f = get(Concept.INVESTMENT_GAINS, fy)
        return f.value / MILLION * (1 - GAINS_TAX) if f else 0.0

    def eps(fy: int) -> float | None:
        """Diluted EPS without the investment gains after tax, on the current basis."""
        f = get(Concept.EPS_DILUTED, fy)
        if not f:
            return None
        value = f.value / split_factor(f.filed)
        if (gains := gains_after_tax(fy)) and (count := shares(fy)):
            gain_years.add(fy)
            value -= gains / count
        return value

    def millions(concept: Concept, fy: int) -> float | None:
        f = get(concept, fy)
        return f.value / MILLION if f else None

    def as_millions(f: Fact) -> float:
        return f.value / MILLION

    def as_eps(f: Fact) -> float:
        return f.value / split_factor(f.filed)

    def as_shares(f: Fact) -> float:
        return f.value * split_factor(f.filed) / MILLION

    from_year: dict[str, None] = {}  # the concepts that a 10-Q exists for, but that use the year value

    def recent(concept: Concept, convert=as_millions) -> float | None:
        """The latest value: TTM for a flow, the 10-Q value for a balance, else the value of the latest year."""
        year, part = get(concept, latest), interim.get(concept)
        if part is None:
            if interim and year:
                from_year[concept] = None
            return convert(year) if year else None
        if part.prior is None:
            return convert(part.value)
        return convert(year) + convert(part.value) - convert(part.prior) if year else None

    def capex(fy: int) -> float | None:
        f = get(Concept.CAPEX, fy)
        return abs(f.value) / MILLION if f else None

    def per_share(concept: Concept, fy: int) -> float | None:
        amount, count = millions(concept, fy), shares(fy)
        return amount / count if amount is not None and count else None

    diluted_book: set[int] = set()

    def book_shares(fy: int) -> float | None:
        """Common shares at the year end in millions, on the current basis, else the diluted shares."""
        if (f := get(Concept.SHARES_OUTSTANDING, fy)) and f.value > 0:
            return f.value * split_factor(f.filed) / MILLION
        diluted_book.add(fy)
        return shares(fy)

    def book_per_share(fy: int) -> float | None:
        equity, count = millions(Concept.EQUITY, fy), book_shares(fy)
        if equity is None or not count:
            return None
        return (equity - (millions(Concept.PREFERRED_STOCK, fy) or 0.0)) / count

    def margin(fy: int) -> float | None:
        """Net income without the investment gains after tax, over revenue."""
        income, revenue = millions(Concept.NET_INCOME, fy), millions(Concept.REVENUE, fy)
        if income is None or not revenue:
            return None
        if gains := gains_after_tax(fy):
            gain_years.add(fy)
            income -= gains
        return income / revenue

    dates = [day for day, _ in prices.closes]

    def multiple(per_share_value: float | None, fy: int) -> float | None:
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

    if (part := interim.get(Concept.DILUTED_SHARES)) and part.value.value > 0:
        count = as_shares(part.value)
    else:
        count = shares(latest)
        if interim:
            from_year[Concept.DILUTED_SHARES] = None
    if not count:
        raise DataError(
            f"{history.ticker}: no diluted share count and no diluted EPS for FY{latest} in SEC companyfacts. "
            "A company with more than one share class often reports them per share class, which companyfacts "
            "leaves out."
        )

    def balance(concept: Concept) -> float:
        value = recent(concept)
        if value is None:
            flags.append(f"{concept} has no FY{latest} value; it is set to 0")
            return 0.0
        return value

    debt, cash = balance(Concept.TOTAL_DEBT), balance(Concept.CASH)
    cash_fact = interim[Concept.CASH].value if Concept.CASH in interim else get(Concept.CASH, latest)
    if cash_fact and cash_fact.tag in CASH_ONLY:
        flag = f"cash_and_sti uses {cash_fact.tag} only; short-term investments can be missing"
        if investments := recent(Concept.GENERIC_INVESTMENTS):
            flag += f". The generic Investments tag holds {investments:,.0f}, which can be short-term or long-term"
        flags.append(flag)
    if leases := recent(Concept.FINANCE_LEASES):
        debt += leases
        flags.append(f"debt includes finance lease liabilities of {leases:,.0f}")
    if securities := recent(Concept.LONG_TERM_INVESTMENTS):
        cash += securities
        flags.append(f"cash includes long-term marketable securities of {securities:,.0f}")
    parent, total = recent(Concept.EQUITY), recent(Concept.TOTAL_EQUITY)
    if parent and total and 0 < parent < PARENT_SHARE_MIN * total:
        share = parent / total
        debt, cash = debt * share, cash * share
        flags.append(
            f"debt and cash are {share:.1%} of the consolidated values: the parent share of the equity. "
            "Noncontrolling interests own the rest"
        )
    if preferred := recent(Concept.PREFERRED_STOCK):
        flags.append(f"book value leaves out preferred stock of {preferred:,.0f}")

    ocf, spend = recent(Concept.OCF), recent(Concept.CAPEX)
    spend = abs(spend) if spend is not None else None
    income, revenue, latest_eps = (
        recent(Concept.NET_INCOME),
        recent(Concept.REVENUE),
        recent(Concept.EPS_DILUTED, as_eps),
    )
    capex_history = history_of("capex_history", capex)
    pe = history_of("pe_history", lambda fy: multiple(eps(fy), fy))
    ps = history_of("ps_history", lambda fy: multiple(per_share(Concept.REVENUE, fy), fy))
    pb = history_of("pb_history", lambda fy: multiple(book_per_share(fy), fy))
    book, equity = None, recent(Concept.EQUITY)
    book_count = recent(Concept.SHARES_OUTSTANDING, as_shares)
    if not book_count:
        book_count = count
        diluted_book.add(latest)
    if equity is not None:
        book = (equity - (preferred or 0.0)) / book_count
    if diluted_book:
        flags.append(f"book value per share uses diluted shares for {_years(sorted(diluted_book))}: no year-end count")
    margins = history_of("margin_history", margin)
    if latest_eps is not None:
        if gains := recent(Concept.INVESTMENT_GAINS):
            latest_eps -= gains * (1 - GAINS_TAX) / count
            flags.append(
                f"eps_without_nri is diluted EPS less investment gains of {gains:,.0f} after a {GAINS_TAX:.0%} tax. "
                "Other NRI stay"
            )
        else:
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
    if gain_years:
        flags.append(
            "pe_history, eps_growth, and margin_history leave out investment gains after tax for "
            + _years(sorted(gain_years))
        )
    if derived_shares:
        flags.append(f"diluted shares = net income / diluted EPS for {_years(sorted(derived_shares))}")
    if from_year:
        flags.append(f"{', '.join(from_year)}: FY{latest} values, because the 10-Q for {end} has no matching value")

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
        *(
            Source(
                claim=f"Values to {f.end}: {f.form} filed {f.filed}, read through companyfacts",
                url=url,
                accessed=history.accessed,
            )
            for url, f in sorted({p.value.url: p.value for p in interim.values()}.items())
        ),
        _close_source(prices),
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
        net_income=income,
        sbc=recent(Concept.SBC),
        revenue=revenue,
        operating_income=recent(Concept.OPERATING_INCOME),
        d_and_a=recent(Concept.D_AND_A),
        preferred_stock=preferred,
        capex_history=capex_history,
        eps_without_nri=latest_eps,
        eps_growth=eps_growth,
        sales_per_share=revenue / count if revenue is not None else None,
        book_per_share=book,
        pe_history=pe,
        ps_history=ps,
        pb_history=pb,
        margin_history=margins,
        sources=sources,
        flags=flags,
    )


def new_listing_fundamentals(filer: NewFiler, prices: PriceHistory) -> Fundamentals:
    """The Fundamentals of a new listing: a NewFiler with closes for at most NEW_LISTING_DAYS days.

    No method fits without 10-K history, so the stock is outside_method: a stop and a target.
    The stop needs ATR_DAYS daily bars. shares, debt, and cash come from the latest 10-Q, on the split basis of the
    closes: debt with finance leases (as for a 10-K), cash without long-term securities. None without a 10-Q value.
    A longer price history means a holding-company change: its annual history is under the old CIK.
    """
    first, (as_of, price) = prices.closes[0][0], prices.closes[-1]
    if (as_of - first).days > NEW_LISTING_DAYS:
        raise DataError(
            f"{filer.ticker}: no 10-K facts in SEC companyfacts for {filer.name} (CIK {filer.cik}), but closes since "
            f"{first}. After a holding-company change, the annual history is under the old CIK. v1 does not join them."
        )
    if (n := len(prices.bars)) < ATR_DAYS:
        raise DataError(
            f"{filer.ticker}: a new listing. It has {n} of the {ATR_DAYS} daily bars that its stop needs. "
            f"Run it again when it has {ATR_DAYS}."
        )
    if filer.currency not in (None, prices.currency):
        raise DataError(
            f"{filer.ticker}: 10-Q currency {filer.currency}, price currency {prices.currency}. "
            "v1 analyzes only filers that report in the price currency."
        )
    q = filer.quarter

    def millions(concept: Concept) -> float | None:
        f = q.get(concept)
        return f.value / MILLION if f else None

    shares = millions(Concept.DILUTED_SHARES)
    if shares is not None:
        shares *= math.prod(r for day, r in prices.splits if day > q[Concept.DILUTED_SHARES].filed)

    flags = [
        (
            f"new listing: SEC companyfacts has no 10-K facts yet, and the first close is {first}. No method fits "
            "without 10-K history, so the stock is outside_method until the first 10-K."
        )
    ]
    if q:
        end = next(iter(q.values())).end
        flags.append(
            f"shares, debt, and cash come from the 10-Q for the quarter that ends {end}: "
            "cash without long-term securities"
        )
        flags += [f"{c} has no value in that 10-Q" for c in QUARTER_CONCEPTS if c not in q and c not in OPTIONAL]
    else:
        flags.append("no 10-Q value for shares, debt, or cash yet: they are unknown")
    debt = millions(Concept.TOTAL_DEBT)
    if debt is not None and (leases := millions(Concept.FINANCE_LEASES)):
        debt += leases
        flags.append(f"debt includes finance lease liabilities of {leases:,.0f}")
    filings = {f.url: f for f in q.values()}
    sources = [
        Source(
            claim=f"SEC EDGAR companyfacts for {filer.name} (CIK {filer.cik})", url=filer.url, accessed=filer.accessed
        ),
        *(
            Source(
                claim=f"10-Q values: {f.form} filed {f.filed}, read through companyfacts",
                url=url,
                accessed=filer.accessed,
            )
            for url, f in sorted(filings.items())
        ),
        _close_source(prices),
    ]
    return Fundamentals(
        ticker=filer.ticker,
        as_of=as_of,
        price=price,
        currency=prices.currency,
        shares=shares,
        debt=debt,
        cash=millions(Concept.CASH),
        sources=sources,
        flags=flags,
    )


def _close_source(prices: PriceHistory) -> Source:
    as_of, price = prices.closes[-1]
    return Source(
        claim=f"Yahoo Finance close of {prices.symbol}, split-adjusted: {price} {prices.currency}, {as_of}",
        url=prices.url,
        accessed=prices.accessed,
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
