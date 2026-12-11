"""A stock against its peers: multiples, growth, and returns, with the rules of stock-analysis-notes.md §2-3."""

import statistics

from lsea.contract import Fundamentals, Strict
from lsea.quality import QualityReport, RankName

FAST_GROWTH = 0.10  # at or above it, the notes compare forward EV/EBITDA (stock-analysis-notes.md:137-138)
MIN_R2 = 0.8  # trust the P/E-growth line only at this R2 or above (stock-analysis-notes.md:72)
MIN_POINTS = 5
MAX_PEERS = 10  # the notes use about 10 companies of the same industry (stock-analysis-notes.md:70)
METRICS = ("ev_to_ebitda", "pe", "eps_growth", "revenue_growth", "operating_margin", "roic", "fcf_yield")
TRAILING = (
    "All multiples and growth rates are trailing. Defiant Gatekeeper uses forward P/E and the 5-year EPS forecast. "
    "Free data has no forecast."
)
NO_MINORITY = "EV leaves out minority interest: SEC companyfacts in this engine has no such value."
GAAP_EBITDA = (
    "EBITDA is GAAP operating income plus D&A. A write-down or a gain on a sale changes it. "
    "Check a multiple far from the median before you use it."
)


class PeerRow(Strict):
    """One company. Amounts are in millions. A value is None when the data cannot give it.

    ev = market cap + debt (with finance leases) + preferred stock - cash. ebitda = operating income + D&A.
    revenue_growth: the yearly growth over the quality window. eps_growth: the 5-year EPS growth.
    roic: the median ROIC of quality.json. error: why the engine has no data for the company.
    """

    ticker: str
    name: str = ""
    market_cap: float | None = None
    ev: float | None = None
    ebitda: float | None = None
    ev_to_ebitda: float | None = None
    pe: float | None = None
    eps_growth: float | None = None
    revenue_growth: float | None = None
    operating_margin: float | None = None
    roic: float | None = None
    fcf_yield: float | None = None
    error: str = ""


class Regression(Strict):
    """The least-squares line P/E = intercept + slope x eps_growth over the companies with both values.

    fitted_pe: the line at the stock growth. trusted: r2 >= MIN_R2.
    """

    points: int
    intercept: float
    slope: float
    r2: float
    fitted_pe: float | None
    trusted: bool


class PeerTable(Strict):
    """The stock (rows[0]) and its peers. medians: of the peers with a value, without the stock.

    premiums: the stock value / the peer median - 1, for ev_to_ebitda and pe.
    """

    ticker: str
    rows: list[PeerRow]
    medians: dict[str, float | None]
    premiums: dict[str, float | None]
    regression: Regression | None
    notes: list[str]


def _ratio(top: float | None, bottom: float | None) -> float | None:
    return top / bottom if top is not None and bottom is not None and bottom > 0 else None


def peer_row(fund: Fundamentals, quality: QualityReport) -> PeerRow:
    cap = fund.price * fund.shares if fund.shares is not None else None
    ebitda = (
        fund.operating_income + fund.d_and_a if fund.operating_income is not None and fund.d_and_a is not None else None
    )
    ev = None
    if cap is not None and fund.debt is not None and fund.cash is not None:
        ev = cap + fund.debt + (fund.preferred_stock or 0.0) - fund.cash
    growth = quality.ranks[RankName.GROWTH].measures.get("revenue")
    roic = quality.returns.get("roic")
    return PeerRow(
        ticker=fund.ticker,
        name=quality.name,
        market_cap=cap,
        ev=ev,
        ebitda=ebitda,
        ev_to_ebitda=_ratio(ev, ebitda),
        pe=_ratio(fund.price, fund.eps_without_nri),
        eps_growth=fund.eps_growth,
        revenue_growth=growth.value if growth else None,
        operating_margin=_ratio(fund.operating_income, fund.revenue),
        roic=roic.value if roic else None,
        fcf_yield=_ratio(fund.fcf, cap),
    )


def compare(rows: list[PeerRow]) -> PeerTable:
    """The peer table of rows[0], with the notes of the peer rules."""
    stock, peers = rows[0], [r for r in rows[1:] if not r.error]
    medians = {}
    for m in METRICS:
        values = [v for r in peers if (v := getattr(r, m)) is not None]
        medians[m] = statistics.median(values) if values else None
    premiums = {m: _ratio(getattr(stock, m), medians[m]) for m in ("ev_to_ebitda", "pe")}
    premiums = {m: v - 1 if v is not None else None for m, v in premiums.items()}
    notes = [TRAILING, NO_MINORITY, GAAP_EBITDA]
    if stock.revenue_growth is not None:
        if stock.revenue_growth < FAST_GROWTH:
            notes.append(
                f"Revenue grows {stock.revenue_growth:.1%} a year, below {FAST_GROWTH:.0%}. "
                "Then the trailing EV/EBITDA against the peers is the right test."
            )
        else:
            notes.append(
                f"Revenue grows {stock.revenue_growth:.1%} a year, at or above {FAST_GROWTH:.0%}. "
                "Then Defiant Gatekeeper uses forward EV/EBITDA. The trailing multiple looks too high for a fast grower."
            )
    regression = _regression(rows, notes)
    notes += [f"{r.error} The table leaves out this peer." for r in rows[1:] if r.error]
    return PeerTable(
        ticker=stock.ticker, rows=rows, medians=medians, premiums=premiums, regression=regression, notes=notes
    )


def _regression(rows: list[PeerRow], notes: list[str]) -> Regression | None:
    points = [(r.eps_growth, r.pe) for r in rows if not r.error and r.eps_growth is not None and r.pe is not None]
    if len(points) < MIN_POINTS:
        notes.append(f"P/E against growth: {len(points)} companies with both values; the line needs {MIN_POINTS}.")
        return None
    xs, ys = [x for x, _ in points], [y for _, y in points]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        notes.append("P/E against growth: the values do not vary, so the line has no meaning.")
        return None
    slope = sum((x - mx) * (y - my) for x, y in points) / sxx
    intercept = my - slope * mx
    r2 = slope**2 * sxx / syy
    stock = rows[0]
    fitted = intercept + slope * stock.eps_growth if stock.eps_growth is not None else None
    trusted = r2 >= MIN_R2
    if not trusted:
        notes.append(
            f"P/E against growth: R2 is {r2:.2f}, below {MIN_R2}. Growth does not explain the P/E in this group."
        )
    else:
        notes.append(f"P/E against growth: R2 is {r2:.2f}, so growth explains the P/E in this group.")
        if fitted is not None and stock.pe is not None and fitted > 0:
            notes.append(
                f"At its growth, the line gives a P/E of {fitted:.1f}. "
                f"The stock trades at {stock.pe:.1f}, {stock.pe / fitted - 1:+.0%} against the line."
            )
    return Regression(points=len(points), intercept=intercept, slope=slope, r2=r2, fitted_pe=fitted, trusted=trusted)
