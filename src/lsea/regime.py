"""The Fed liquidity quadrant of worklog/stock-analysis-notes.md §4.3. It is information only: no stock action uses it."""

import statistics
from datetime import date, timedelta
from typing import Literal, NamedTuple

from lsea.contract import Source, Strict
from lsea.data.fred import Series

MOVE = 0.15  # a policy move is 0.25 points or more; the daily noise of DFF is a few hundredths [inferred]
HOLD_DAYS = 5  # a move counts when the median of 5 values after it differs from the median of 5 before [inferred]
BALANCE_DAYS = 91  # the balance sheet direction is the change over 13 weeks [inferred]
FLAT_BALANCE = 0.005  # a change below 0.5% in 13 weeks is flat [inferred]

RateDirection = Literal["rising", "falling", "flat"]
BalanceDirection = Literal["increasing", "decreasing", "flat"]


class Quadrant(NamedTuple):
    """One row of the quadrant table of stock-analysis-notes.md:168-173. archetypes: §5.2."""

    rate: str
    balance: str
    liquidity: str
    max_invested: str
    archetype: str
    focus: str


QUADRANTS = {
    "Q1": Quadrant(
        "falling", "increasing", "Highest", "100%, even borrowed money", "D: hyper-growth with losses",
        "Revenue growth only.",
    ),
    "Q2": Quadrant(
        "rising", "increasing", "Mixed", "At most 50%, or stay out",
        "B: about 10% growth, 20× forward P/E, 3× Debt/EBITDA. C also works.", "Growth and profit.",
    ),
    "Q3": Quadrant(
        "falling", "decreasing", "Mixed", "At most 50%, or stay out",
        "C: about 20% growth, 25× forward P/E, 5× Debt/EBITDA. B also works.", "Growth and profit.",
    ),
    "Q4": Quadrant(
        "rising", "decreasing", "Lowest", "At most 20%, or stay out",
        "A: about 5% growth, 10× forward P/E, 1× Debt/EBITDA.", "Profit, high margins, and a low P/E.",
    ),
}  # fmt: skip


class Regime(Strict):
    """The quadrant from the direction of the policy rate (DFF) and of the Fed balance sheet (WALCL).

    rate: the last DFF value in %. last_move: the last policy move in points (+ for a hike), None when no move is in
    the series. rate_direction: the sign of last_move, else flat. balance: the last WALCL value in $ millions.
    balance_change: the change over BALANCE_DAYS. quadrants: one quadrant, or more when a direction is flat.
    """

    rate: float
    rate_date: date
    last_move: float | None
    last_move_date: date | None
    rate_direction: RateDirection
    balance: float
    balance_date: date
    balance_change: float | None
    balance_direction: BalanceDirection
    quadrants: list[str]
    sources: list[Source]


def last_move(values: list[tuple[date, float]]) -> tuple[float, date] | None:
    """The last policy move and its first day: the median of HOLD_DAYS values from that day less the median before.

    A one-day spike does not count, because it moves neither median.
    """
    for i in range(len(values) - 1, 0, -1):
        before = statistics.median(v for _, v in values[max(0, i - HOLD_DAYS) : i])
        after = statistics.median(v for _, v in values[i : i + HOLD_DAYS])
        if abs(values[i][1] - values[i - 1][1]) >= MOVE and abs(after - before) >= MOVE:
            return after - before, values[i][0]
    return None


def balance_change(values: list[tuple[date, float]]) -> float | None:
    """The change of the last value against the last value at or before BALANCE_DAYS earlier."""
    end_day, end = values[-1]
    start = [v for d, v in values if d <= end_day - timedelta(days=BALANCE_DAYS)]
    return end / start[-1] - 1 if start else None


def regime(rate: Series, balance: Series) -> Regime:
    move = last_move(rate.values)
    rate_direction: RateDirection = "flat" if move is None else "rising" if move[0] > 0 else "falling"
    change = balance_change(balance.values)
    balance_direction: BalanceDirection = (
        "flat" if change is None or abs(change) < FLAT_BALANCE else "increasing" if change > 0 else "decreasing"
    )
    rates = [rate_direction] if rate_direction != "flat" else ["rising", "falling"]
    balances = [balance_direction] if balance_direction != "flat" else ["increasing", "decreasing"]
    return Regime(
        rate=rate.values[-1][1],
        rate_date=rate.values[-1][0],
        last_move=move[0] if move else None,
        last_move_date=move[1] if move else None,
        rate_direction=rate_direction,
        balance=balance.values[-1][1],
        balance_date=balance.values[-1][0],
        balance_change=change,
        balance_direction=balance_direction,
        quadrants=[q for q, x in QUADRANTS.items() if x.rate in rates and x.balance in balances],
        sources=[
            Source(claim="Effective federal funds rate (DFF), daily, in %", url=rate.url, accessed=rate.accessed),
            Source(claim="Fed total assets (WALCL), weekly, in $ millions", url=balance.url, accessed=balance.accessed),
        ],
    )
