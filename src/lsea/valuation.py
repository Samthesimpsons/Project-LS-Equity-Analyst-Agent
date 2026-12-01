"""Valuation engine: intrinsic value per share from fundamentals. No function fetches data.

Flows, debt, and cash are in $ millions. Shares are in millions. Values are in $ per share. Rates are decimals.
Histories go from the oldest year to the newest. Mean multiples use the last MEAN_YEARS years, or all years when fewer.
Invalid inputs, for example a non-positive base amount or share count, raise ValuationInputError.
Sources: docs/cheap-or-expensive/part-{1,2}-notes.md, docs/stockoracle/stockoracle-notes.md, and finding LS-2 of
docs/plans/portfolio-review-workflow-plan.md.
Inferred (no source): CYCLE_YEARS, MIN_CYCLE_YEARS, MIN_PE_YEARS, the normalized_pe quartiles, the mean_ps formula,
the debt and cash step of dcf20 and dni20, and the percent-point growth of peg_value.
"""

import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum


class Method(StrEnum):
    """Names of the valuation methods."""

    DCF_20 = "DCF-20"
    DFCF_20 = "DFCF-20"
    DNI_20 = "DNI-20"
    MEAN_PE = "Mean P/E without NRI"
    MEAN_PS = "Mean P/S"
    MEAN_PB = "Mean P/B"
    NORMALIZED_PE = "Normalized P/E"
    PEG = "PEG without NRI"


@dataclass(frozen=True)
class Growth:
    """Annual growth rates of a discounted model: stage1 for years 1-5, stage2 for 6-10, stage3 for 11-20."""

    stage1: float
    stage2: float
    stage3: float


@dataclass(frozen=True)
class Balance:
    """Total debt without leases, cash with short-term investments, and shares outstanding."""

    debt: float
    cash: float
    shares: float


@dataclass(frozen=True)
class Valuation:
    """The result of one method: the method name, the value per share, and the inputs."""

    method: Method
    value: float
    inputs: dict[str, float]


@dataclass(frozen=True)
class ValueRange:
    """The values of one method for a bear, a base, and a bull growth scenario."""

    bear: Valuation
    base: Valuation
    bull: Valuation


class ValuationInputError(ValueError):
    """An input makes a method give a misleading value."""


type DiscountModel = Callable[[float, Growth, float, Balance], Valuation]

MEAN_YEARS = 5
FAIR_PEG = 1.0
CYCLE_YEARS = 10
MIN_CYCLE_YEARS = 7
MIN_PE_YEARS = 5
RATE_STEPS = (-0.01, -0.005, 0.0, 0.005, 0.01)
GROWTH_STEPS = (-0.03, -0.015, 0.0, 0.015, 0.03)
IMPLIED_GROWTH_BRACKET = (-0.5, 1.0)


def _require_positive(**values: float) -> None:
    """Raise ValuationInputError if a value is zero, negative, or NaN."""
    for name, value in values.items():
        if not value > 0:
            raise ValuationInputError(f"{name} must be positive, got {value}")


def _discount(flow: float, growth: Growth, r: float) -> float:
    """Present value of 20 years of the flow, grown by stage and discounted at r."""
    pv, cf = 0.0, flow
    for t in range(1, 21):
        cf *= 1 + (growth.stage1 if t <= 5 else growth.stage2 if t <= 10 else growth.stage3)
        pv += cf / (1 + r) ** t
    return pv


def _per_share(
    method: Method, pv: float, flow: float, growth: Growth, r: float, balance: Balance
) -> Valuation:
    """Subtract debt, add cash, and divide by shares."""
    return Valuation(
        method=method,
        value=(pv - balance.debt + balance.cash) / balance.shares,
        inputs={
            "flow": flow,
            "growth_stage1": growth.stage1,
            "growth_stage2": growth.stage2,
            "growth_stage3": growth.stage3,
            "discount_rate": r,
            "debt": balance.debt,
            "cash": balance.cash,
            "shares": balance.shares,
        },
    )


def _discounted_20(
    method: Method, flow: float, growth: Growth, r: float, balance: Balance
) -> Valuation:
    _require_positive(flow=flow, discount_rate=r, shares=balance.shares)
    return _per_share(method, _discount(flow, growth, r), flow, growth, r, balance)


def dfcf20(fcf: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DFCF-20: FCF (OCF - CapEx) grown by stage and discounted at r for 20 years, with no terminal value.

    Value per share = (PV - debt + cash) / shares.
    """
    return _discounted_20(Method.DFCF_20, fcf, growth, r, balance)


def dcf20(ocf: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DCF-20: the dfcf20 formula with OCF as the year-0 flow.

    Use it when OCF is consistent, CapEx is not, and OCF is close to net income.
    """
    return _discounted_20(Method.DCF_20, ocf, growth, r, balance)


def dni20(net_income: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DNI-20: the dfcf20 formula with net income as the year-0 flow. Use it for finance firms."""
    return _discounted_20(Method.DNI_20, net_income, growth, r, balance)


def _mean_multiple(history: Sequence[float], name: str) -> tuple[float, int]:
    """The mean and the year count of the last MEAN_YEARS multiples. A loss year (multiple <= 0) raises."""
    window = history[-MEAN_YEARS:]
    if not window:
        raise ValuationInputError(f"{name} history is empty")
    _require_positive(**{f"{name}[{i}]": m for i, m in enumerate(window)})
    return sum(window) / len(window), len(window)


def mean_pe(pe_history: Sequence[float], eps_without_nri: float) -> Valuation:
    """Mean P/E x current EPS, both without NRI (non-recurring items)."""
    _require_positive(eps_without_nri=eps_without_nri)
    mean, years = _mean_multiple(pe_history, "pe")
    return Valuation(
        Method.MEAN_PE,
        mean * eps_without_nri,
        {"mean_pe": mean, "years": years, "eps_without_nri": eps_without_nri},
    )


def mean_ps(ps_history: Sequence[float], sales_per_share: float) -> Valuation:
    """Mean P/S x current sales per share."""
    _require_positive(sales_per_share=sales_per_share)
    mean, years = _mean_multiple(ps_history, "ps")
    return Valuation(
        Method.MEAN_PS,
        mean * sales_per_share,
        {"mean_ps": mean, "years": years, "sales_per_share": sales_per_share},
    )


def mean_pb(pb_history: Sequence[float], book_per_share: float) -> Valuation:
    """Mean P/B x current book value per share. Use it for banks."""
    _require_positive(book_per_share=book_per_share)
    mean, years = _mean_multiple(pb_history, "pb")
    return Valuation(
        Method.MEAN_PB,
        mean * book_per_share,
        {"mean_pb": mean, "years": years, "book_per_share": book_per_share},
    )


def normalized_pe(margin_history: Sequence[float], pe_history: Sequence[float], sales_per_share: float) -> ValueRange:
    """Normalized P/E for a cyclical company (plan decision 17): net margin x sales per share x median P/E.

    The margin is the median (base) or the lower or upper quartile (bear, bull) of the last CYCLE_YEARS years.
    The P/E median skips loss years. A non-positive lower-quartile margin raises: use mean P/B.
    """
    _require_positive(sales_per_share=sales_per_share)
    margins = list(margin_history[-CYCLE_YEARS:])
    if len(margins) < MIN_CYCLE_YEARS:
        raise ValuationInputError(f"normalized P/E needs {MIN_CYCLE_YEARS} years of net margins, got {len(margins)}")
    pe = [m for m in pe_history[-CYCLE_YEARS:] if m > 0]
    if len(pe) < MIN_PE_YEARS:
        raise ValuationInputError(f"normalized P/E needs {MIN_PE_YEARS} positive P/E values, got {len(pe)}")
    low, mid, high = statistics.quantiles(margins, n=4, method="inclusive")
    if low <= 0:
        raise ValuationInputError(
            f"the lower-quartile net margin is {low:.1%}: too many loss years for normalized P/E; use mean P/B"
        )
    multiple = statistics.median(pe)

    def value(margin: float) -> Valuation:
        return Valuation(Method.NORMALIZED_PE, margin * sales_per_share * multiple, {
            "margin": margin, "pe": multiple, "years": len(margins), "pe_years": len(pe),
            "sales_per_share": sales_per_share,
        })

    return ValueRange(bear=value(low), base=value(mid), bull=value(high))


def peg_value(eps_without_nri: float, eps_growth: float) -> Valuation:
    """PEG without NRI: the price at which P/E / EPS growth equals FAIR_PEG.

    The growth is in percent points (eps_growth x 100), as in the usual PEG ratio. The caller selects the growth.
    """
    _require_positive(eps_without_nri=eps_without_nri, eps_growth=eps_growth)
    return Valuation(
        Method.PEG,
        FAIR_PEG * eps_growth * 100 * eps_without_nri,
        {"fair_peg": FAIR_PEG, "eps_growth": eps_growth, "eps_without_nri": eps_without_nri},
    )


def normalized_fcf(ocf: float, capex_history: Sequence[float]) -> float:
    """FCF with normalized CapEx: OCF - the mean CapEx of the last MEAN_YEARS years. CapEx is positive spend.

    Use it when CapEx jumps for a short time and OCF stays consistent.
    """
    window = capex_history[-MEAN_YEARS:]
    if not window:
        raise ValuationInputError("capex history is empty")
    if not all(c >= 0 for c in window):
        raise ValuationInputError(f"capex must be positive spend, got {list(window)}")
    return ocf - sum(window) / len(window)


def reverse_dcf(
    price: float, fcf: float, r: float, stage3: float, balance: Balance
) -> float | None:
    """Reverse DCF: the one growth rate g for years 1-10 at which dfcf20 equals the price.

    Years 11-20 grow at stage3. The value rises with g (FCF > 0), so bisection in IMPLIED_GROWTH_BRACKET finds g.
    None: no g in the bracket gives the price.
    """
    _require_positive(price=price)

    def value_at(g: float) -> float:
        return dfcf20(fcf, Growth(g, g, stage3), r, balance).value

    low, high = IMPLIED_GROWTH_BRACKET
    if not value_at(low) <= price <= value_at(high):
        return None
    for _ in range(100):
        mid = (low + high) / 2
        if value_at(mid) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def sensitivity_grid(
    method: DiscountModel, flow: float, growth: Growth, r: float, balance: Balance
) -> dict[str, list[float] | list[list[float]]]:
    """Values per share for the discount rates r + RATE_STEPS x the growth shifts GROWTH_STEPS.

    A shift adds to stage1 and stage2, not to stage3. values[i][j] is at discount_rates[i] and growth_shifts[j].
    """
    rates = [r + step for step in RATE_STEPS]
    values = [
        [
            method(
                flow,
                replace(growth, stage1=growth.stage1 + shift, stage2=growth.stage2 + shift),
                rate,
                balance,
            ).value
            for shift in GROWTH_STEPS
        ]
        for rate in rates
    ]
    return {"discount_rates": rates, "growth_shifts": list(GROWTH_STEPS), "values": values}


def value_range(
    method: DiscountModel,
    flow: float,
    r: float,
    balance: Balance,
    *,
    bear: Growth,
    base: Growth,
    bull: Growth,
) -> ValueRange:
    """Bear, base, and bull values of one method from three growth scenarios."""
    return ValueRange(
        bear=method(flow, bear, r, balance),
        base=method(flow, base, r, balance),
        bull=method(flow, bull, r, balance),
    )
