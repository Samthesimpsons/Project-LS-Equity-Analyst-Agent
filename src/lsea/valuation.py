"""Valuation engine: intrinsic value per share from fundamentals.

Code calculates every value. Agents select the method and the growth scenarios.
No function in this module fetches data.

Units: OCF, FCF, net income, debt, and cash are in $ millions.
Shares are in millions. Values are in $ per share.
Rates and growth rates are decimals: 0.0579 = 5.79%.
Histories go from the oldest year to the newest year.

Invalid inputs raise ValuationInputError. Every method applies this rule.
A non-positive base amount or a non-positive share count gives no value.

`[inferred]` marks a formula that the notes in docs/ do not give.
"""

import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum


class Method(StrEnum):
    """Names of the valuation methods. Source: docs/stockoracle/stockoracle-notes.md:165-175."""

    DCF_20 = "DCF-20"
    DFCF_20 = "DFCF-20"
    DNI_20 = "DNI-20"
    DFCF_TERMINAL = "DFCF-Terminal"
    MEAN_PE = "Mean P/E without NRI"
    MEAN_PS = "Mean P/S"
    MEAN_PB = "Mean P/B"
    NORMALIZED_PE = "Normalized P/E"
    PEG = "PEG without NRI"
    PSG = "PSG"


@dataclass(frozen=True)
class Growth:
    """Annual growth rates for the three stages of a discounted model.

    stage1 applies to years 1-5. stage2 applies to years 6-10.
    stage3 applies to years 11-20 in the 20-year models.
    In DFCF-Terminal, stage3 applies to all years after year 10.
    """

    stage1: float
    stage2: float
    stage3: float


@dataclass(frozen=True)
class Balance:
    """Inputs that change total value into value per share.

    debt: total debt without lease obligations, in $ millions.
    cash: cash and short-term investments, in $ millions.
    shares: shares outstanding, in millions.
    Source: docs/cheap-or-expensive/part-2-notes.md:158-162.
    """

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

# Mean multiples and normalized CapEx use the last 5 years.
# Source: docs/cheap-or-expensive/part-2-notes.md:101,105,112-113.
MEAN_YEARS = 5
# Source: docs/cheap-or-expensive/part-2-notes.md:91.
FAIR_PEG = 1.0
# [inferred] Normalized P/E (plan decision 17): a cycle needs 7 to 10 years of earnings, as in the average
# earnings of Graham and Dodd, Security Analysis. The P/E median needs 5 years with a profit.
CYCLE_YEARS = 10
MIN_CYCLE_YEARS = 7
MIN_PE_YEARS = 5
# [inferred]: the notes give no fair PSG. This value copies FAIR_PEG.
FAIR_PSG = 1.0
# Sensitivity steps. Source: docs/plans/portfolio-review-workflow-plan.md, finding LS-2.
RATE_STEPS = (-0.01, -0.005, 0.0, 0.005, 0.01)
GROWTH_STEPS = (-0.03, -0.015, 0.0, 0.015, 0.03)
# The reverse DCF searches for the implied growth rate in this bracket.
IMPLIED_GROWTH_BRACKET = (-0.5, 1.0)


def _require_positive(**values: float) -> None:
    """Raise ValuationInputError if a value is zero, negative, or NaN."""
    for name, value in values.items():
        if not value > 0:
            raise ValuationInputError(f"{name} must be positive, got {value}")


def _discount(flow: float, growth: Growth, r: float, years: int) -> tuple[float, float]:
    """Grow the flow each year, discount each year, and add the years.

    Return the present value of years 1 to `years`, and the flow in the last year.
    """
    pv, cf = 0.0, flow
    for t in range(1, years + 1):
        cf *= 1 + (growth.stage1 if t <= 5 else growth.stage2 if t <= 10 else growth.stage3)
        pv += cf / (1 + r) ** t
    return pv, cf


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
    pv, _ = _discount(flow, growth, r, 20)
    return _per_share(method, pv, flow, growth, r, balance)


def dfcf20(fcf: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DFCF-20: discounted free cash flow over 20 years, with no terminal value.

    Formula: FCF_t = FCF_(t-1) x (1 + g_t).
    g_t is stage1 for years 1-5, stage2 for years 6-10, and stage3 for years 11-20.
    PV = sum of FCF_t / (1 + r)^t for t = 1 to 20.
    Value per share = (PV - debt + cash) / shares.
    FCF = operating cash flow - CapEx.
    Source: docs/cheap-or-expensive/part-2-notes.md:95,111,116,158-178.
    """
    return _discounted_20(Method.DFCF_20, fcf, growth, r, balance)


def dcf20(ocf: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DCF-20: discounted operating cash flow over 20 years, with no terminal value.

    Formula: the dfcf20 formula, with operating cash flow (OCF) as the year-0 flow.
    Use it when OCF is consistent, CapEx is not, and OCF is close to net income.
    Source: docs/cheap-or-expensive/part-2-notes.md:96, docs/stockoracle/stockoracle-notes.md:167.
    [inferred]: the debt and cash step. The notes show this step for DFCF-20 only.
    """
    return _discounted_20(Method.DCF_20, ocf, growth, r, balance)


def dni20(net_income: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DNI-20: discounted net income over 20 years, with no terminal value.

    Formula: the dfcf20 formula, with net income as the year-0 flow.
    Use it for finance firms: insurers, asset managers, and credit card companies.
    Source: docs/cheap-or-expensive/part-2-notes.md:97,104, docs/stockoracle/stockoracle-notes.md:169.
    [inferred]: the debt and cash step. The notes show this step for DFCF-20 only.
    """
    return _discounted_20(Method.DNI_20, net_income, growth, r, balance)


def dfcf_terminal(fcf: float, growth: Growth, r: float, balance: Balance) -> Valuation:
    """DFCF-Terminal: discounted free cash flow over 10 years, plus a terminal value.

    [inferred]: the notes give only the name (docs/stockoracle/stockoracle-notes.md:170).
    This function uses a standard Gordon terminal value.
    Formula: PV10 = sum of FCF_t / (1 + r)^t for t = 1 to 10, as in dfcf20.
    TV = FCF_10 x (1 + stage3) / (r - stage3). TV is the value at the end of year 10.
    Value per share = (PV10 + TV / (1 + r)^10 - debt + cash) / shares.
    The discount rate must be more than stage3.
    """
    _require_positive(flow=fcf, discount_rate=r, shares=balance.shares)
    if not r > growth.stage3:
        raise ValuationInputError(
            f"discount rate {r} must be more than terminal growth {growth.stage3}"
        )
    pv10, fcf10 = _discount(fcf, growth, r, 10)
    terminal = fcf10 * (1 + growth.stage3) / (r - growth.stage3)
    return _per_share(Method.DFCF_TERMINAL, pv10 + terminal / (1 + r) ** 10, fcf, growth, r, balance)


def _mean_multiple(history: Sequence[float], name: str) -> tuple[float, int]:
    """Return the mean of the last MEAN_YEARS multiples, and the count of years.

    Each multiple must be positive. A loss year gives a negative P/E and a misleading mean.
    """
    window = history[-MEAN_YEARS:]
    if not window:
        raise ValuationInputError(f"{name} history is empty")
    _require_positive(**{f"{name}[{i}]": m for i, m in enumerate(window)})
    return sum(window) / len(window), len(window)


def mean_pe(pe_history: Sequence[float], eps_without_nri: float) -> Valuation:
    """Mean P/E without NRI: the mean historical P/E x the current EPS.

    Formula: value = mean P/E of the last 5 years x current EPS without NRI.
    NRI = non-recurring items. Give P/E and EPS without NRI.
    If the history has fewer than 5 years, the mean uses all years in it.
    Source: docs/cheap-or-expensive/part-2-notes.md:90,112, docs/stockoracle/stockoracle-notes.md:172,179.
    """
    _require_positive(eps_without_nri=eps_without_nri)
    mean, years = _mean_multiple(pe_history, "pe")
    return Valuation(
        Method.MEAN_PE,
        mean * eps_without_nri,
        {"mean_pe": mean, "years": years, "eps_without_nri": eps_without_nri},
    )


def mean_ps(ps_history: Sequence[float], sales_per_share: float) -> Valuation:
    """Mean P/S: the mean historical P/S x the current sales per share.

    Formula: value = mean P/S of the last 5 years x current sales per share.
    If the history has fewer than 5 years, the mean uses all years in it.
    Source: docs/cheap-or-expensive/part-2-notes.md:93,103 (when to use the method).
    [inferred]: the formula. The notes give it for mean P/E and mean P/B only
    (docs/cheap-or-expensive/part-2-notes.md:112-113). This function copies that form.
    """
    _require_positive(sales_per_share=sales_per_share)
    mean, years = _mean_multiple(ps_history, "ps")
    return Valuation(
        Method.MEAN_PS,
        mean * sales_per_share,
        {"mean_ps": mean, "years": years, "sales_per_share": sales_per_share},
    )


def mean_pb(pb_history: Sequence[float], book_per_share: float) -> Valuation:
    """Mean P/B: the mean historical P/B x the current book value per share.

    Formula: value = mean P/B of the last 5 years x current book value per share.
    Use it for banks. If the history has fewer than 5 years, the mean uses all years in it.
    Source: docs/cheap-or-expensive/part-2-notes.md:92,105,113.
    """
    _require_positive(book_per_share=book_per_share)
    mean, years = _mean_multiple(pb_history, "pb")
    return Valuation(
        Method.MEAN_PB,
        mean * book_per_share,
        {"mean_pb": mean, "years": years, "book_per_share": book_per_share},
    )


def normalized_pe(margin_history: Sequence[float], pe_history: Sequence[float], sales_per_share: float) -> ValueRange:
    """Normalized P/E for a cyclical company: mid-cycle EPS x the median historical P/E (plan decision 17).

    Formula: value = net margin x current sales per share x median P/E of the last 10 years.
    Base uses the median net margin of the last 10 years. Bear and bull use the lower and the upper quartile.
    The P/E median uses the positive P/E values only: a loss year has no P/E.
    The margins must be positive at the lower quartile. A company with more loss years uses mean P/B.
    [inferred]: the margin quartiles for bear and bull, and the median P/E as the mid-cycle multiple.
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
    """PEG without NRI: the price at which the PEG ratio equals the fair PEG.

    PEG = P/E / EPS growth rate. Fair value is at PEG = 1.
    Formula: value = FAIR_PEG x (eps_growth x 100) x EPS without NRI.
    Source: docs/cheap-or-expensive/part-2-notes.md:91.
    [inferred]: the growth rate is in percent points, as in the usual PEG ratio.
    The notes do not say which growth rate to use. The caller selects it.
    """
    _require_positive(eps_without_nri=eps_without_nri, eps_growth=eps_growth)
    return Valuation(
        Method.PEG,
        FAIR_PEG * eps_growth * 100 * eps_without_nri,
        {"fair_peg": FAIR_PEG, "eps_growth": eps_growth, "eps_without_nri": eps_without_nri},
    )


def psg_value(sales_per_share: float, sales_growth: float) -> Valuation:
    """PSG: the price at which the price-to-sales-growth ratio equals the fair PSG.

    PSG = P/S / sales growth rate in percent points.
    Formula: value = FAIR_PSG x (sales_growth x 100) x sales per share.
    Source: docs/cheap-or-expensive/part-2-notes.md:94 calls PSG the "sales cousin" of PEG.
    [inferred]: the formula and FAIR_PSG = 1. They copy peg_value. The notes give neither.
    """
    _require_positive(sales_per_share=sales_per_share, sales_growth=sales_growth)
    return Valuation(
        Method.PSG,
        FAIR_PSG * sales_growth * 100 * sales_per_share,
        {"fair_psg": FAIR_PSG, "sales_growth": sales_growth, "sales_per_share": sales_per_share},
    )


def normalized_fcf(ocf: float, capex_history: Sequence[float]) -> float:
    """Free cash flow with normalized CapEx: OCF - the mean CapEx of the last 5 years.

    Use it when CapEx jumps for a short time and OCF stays consistent.
    Give CapEx as positive amounts of spend, in $ millions.
    Source: docs/cheap-or-expensive/part-2-notes.md:101-102,281.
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
    """Reverse DCF: find the growth rate that the price implies.

    Find one growth rate g for years 1-10 that makes dfcf20 equal the price.
    Years 11-20 grow at stage3. Bisection searches g in IMPLIED_GROWTH_BRACKET.
    Return None if no g in the bracket gives the price.
    Source: docs/plans/portfolio-review-workflow-plan.md, finding LS-2.
    """
    _require_positive(price=price)

    def value_at(g: float) -> float:
        return dfcf20(fcf, Growth(g, g, stage3), r, balance).value

    low, high = IMPLIED_GROWTH_BRACKET
    if not value_at(low) <= price <= value_at(high):
        return None
    # The value rises with g, because FCF is positive. Thus bisection finds the one root.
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
    """Sensitivity grid: values for 5 discount rates x 5 growth shifts.

    Discount rates: r - 1 to r + 1 percentage point, in steps of 0.5 point.
    Growth shifts: -3 to +3 percentage points, in steps of 1.5 points.
    A shift adds to stage1 and stage2. stage3 does not change.
    values[i][j] is the value per share at discount_rates[i] and growth_shifts[j].
    Source: docs/plans/portfolio-review-workflow-plan.md, finding LS-2.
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
    """Bear, base, and bull values of one method from three growth scenarios.

    Source: docs/cheap-or-expensive/part-1-notes.md:158-164, docs/cheap-or-expensive/part-2-notes.md:282.
    """
    return ValueRange(
        bear=method(flow, bear, r, balance),
        base=method(flow, base, r, balance),
        bull=method(flow, bull, r, balance),
    )
