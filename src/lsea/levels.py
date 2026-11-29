"""Price levels for one stock or ETF: support zones, trend context, add zones, the value exit, and triggers.

Code computes. Agents judge (plan §2). The levels are heuristics: no backtest supports them yet (plan LS-7).
The portfolio is long-only (plan Part 5, decision 4). No function in this module gives a short signal.

Rules:
- All functions are pure. No function in this module fetches data.
- Each function uses only the bars on or before as_of (point in time, plan D6).
- All zone tolerances are multiples of ATR(14) at as_of.
- Each parameter cites its source line in docs/, or says [inferred].
  "report" is docs/research/support-levels-for-stock-entries.md.
  "plan" is docs/plans/portfolio-review-workflow-plan.md.
"""

import math
from bisect import bisect_right
from collections.abc import Sequence
from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import model_validator

from lsea.contract import AnalystInputs, BusinessType, Moat, StockAnalysis, Strict
from lsea.data.edgar import Concept, FinancialHistory
from lsea.data.prices import Bar
from lsea.quality import DEBT_TO_EBITDA_MAX, GateName, Status, debt_gates

# Support detector: the pipeline table of the report, lines 174-191.
ATR_DAYS = 14  # report line 177: ATR(14) on daily bars. [inferred] Wilder smoothing.
MINOR_PIVOT = 5  # report line 178: a pivot low has 5 bars on each side
MAJOR_PIVOT = 10  # report line 179: 10 bars on each side on daily bars
LOOKBACK = 250  # report line 181: 250 daily bars
MERGE_ATR = 0.5  # report line 182: a pivot joins a zone within 0.5 x ATR of the previous pivot
PAD_ATR = 0.25  # report line 183: 0.25 x ATR on each side of a zone
MAX_WIDTH_ATR = 1.5  # report line 183: cap the zone width at 1.5 x ATR (the report marks the cap inferred)
MIN_TOUCHES = 2  # report line 184: 2 touches = "probationary" (StockCharts)
SIGNIFICANT_TOUCHES = 3  # report line 184: 3 touches = significant (Khoo)
DECAY_DAYS = 90  # report line 185: H = 60-120 trading days. [inferred] the midpoint.
BREAK_ATR = 0.5  # report line 189: one close below the zone low - 0.5 x ATR breaks the zone
BREAK_CLOSES = 2  # report line 189: or two closes below the zone low. [inferred] two closes in a row.

# Trade mode: report line 193.
STOP_ATR = 0.25  # stop = zone low - max(0.25 x ATR, 0.5% of the price)
STOP_PRICE = 0.005
TARGET_R = 2.0  # target at least 2R: report line 42 (Khoo, "at least double") and line 193
MAX_RISK_ATR = 2.0  # report line 193: skip the trade when entry - stop is more than 2 x ATR
# [inferred] With no intact zone below the close, the stop is the widest stop that the trade rules allow.
VOLATILITY_STOP_ATR = MAX_RISK_ATR

# Trend context: plan LS-6 (plan line 174).
YEAR_DAYS = 252  # [inferred] trading days in 52 weeks and in 12 months
HALF_YEAR_DAYS = 126  # [inferred] trading days in 6 months
SMA_DAYS = (50, 150, 200)  # report line 18: Khoo uses the 50, 150, and 200-day SMAs
# Clear downtrend: "lower highs and lower lows", report line 75 (Khoo). [inferred] the test: the last 2 major
# pivot highs and the last 2 major pivot lows in the lookback fall, and the close is below the last pivot high.
# [inferred] Breakdown: a close below the last major pivot low, with the close below the 50, 150, and 200-day
# SMAs (report line 18), also counts. A fall with no bounce makes no new pivot, so the pivot test alone lags.

# Level rules: plan §3.4, plan lines 124-129.
MOS_WIDE = 0.15  # plan line 124 [inferred]: margin of safety for a wide moat
MOS_OTHER = 0.30  # plan line 124 [inferred]: margin of safety for all other moats
# Plan decision 17: a cyclical company gets MOS_OTHER with any moat. A moat does not stop a cycle from
# cutting the earnings.
CYCLICAL_MOS = (
    "cyclical: the margin of safety is 30% for any moat, because the cycle can cut the earnings "
    "(plan decision 17)"
)
TRANCHE = 1 / 3  # plan line 126 [inferred]: one tranche per zone, 1/3 of the target size
MAX_ADD_ZONES = 3  # plan line 126 [inferred]: at most 3 tranches
FALL_YEARS = 2  # plan line 128: revenue and OCF fall for 2 years in a row
FALL_RULE = f"revenue and OCF both fall in each of the last {FALL_YEARS} fiscal years (plan line 128)"
# [inferred] OCF of a bank or a financial firm holds loan, deposit, and insurance float flows. Net income replaces it.
INCOME_FALL_RULE = (
    f"revenue and net income both fall in each of the last {FALL_YEARS} fiscal years (plan line 128; "
    "net income replaces OCF for banks and financial firms)"
)
INCOME_TYPES = frozenset({BusinessType.BANK, BusinessType.FINANCIAL})
LEVERAGE_RULE = f"Debt/EBITDA above {DEBT_TO_EBITDA_MAX}: the debt gate fails (plan line 128)"
# Review triggers: plan PM-3 (plan line 156).
REVIEW_DRAWDOWN = 0.20  # the close is at or below cost x (1 - 0.20)
# [inferred] the relative return over the holding window (12 months when the start is unknown) is at or
# below -15%. The plan names the sector ETF. The caller gives the benchmark (the CLI gives SPY).
REVIEW_RELATIVE = 0.15

MILLION = 1e6
HEURISTIC = "Heuristic levels: no backtest against random levels supports them yet (plan LS-7, risks)."
BROKEN = "A broken zone is candidate resistance (report line 191). It is not support, and it is not a short signal."
REVIEW = "A review trigger forces a new deep dive. It is not a sell signal (plan PM-3)."
VALUE_EXIT = (
    "Sell the position when the price is way above the IV: at or above the bull value (plan decision 13; "
    "part-1-notes.md:121, 209; part-2-notes.md:63). Do not sell only because the price reaches the base value "
    "(part-1-notes.md:233)."
)
TRADE = (
    "Stop-managed, not investment mode: the business is outside the method, so no value sets the levels. "
    "Khoo trades such stocks with a stop and a target of at least 2R (part-1-notes.md:210; report lines 42, 65-67). "
    f"The entry is the close at as_of, for reference. A risk above {MAX_RISK_ATR} x ATR is no new entry "
    "(line 193). For a held position, a close below the stop forces a new deep dive. "
    "It is not a sell signal (plan decision 12)."
)
NO_ZONE = (
    f"No intact support zone lies below the close, so the stop is {VOLATILITY_STOP_ATR:g} x ATR below the close: "
    "the widest stop that the trade rules allow (report line 193). It is no new entry: Khoo does not buy "
    "without support, because \"cheap can get cheaper\" (report line 48)."
)


class Mode(StrEnum):
    INVESTMENT = "investment"  # a StockAnalysis with a value: add zones, value exit, thesis exit
    TRADE = "trade"  # stop-managed: business type outside_method. A stop and a target, not investment mode
    PRICE_ONLY = "price_only"  # no StockAnalysis (for example an ETF): zones and trend only


class Strength(StrEnum):
    SIGNIFICANT = "significant"  # SIGNIFICANT_TOUCHES or more touches
    PROBATIONARY = "probationary"  # MIN_TOUCHES touches


class Zone(Strict):
    """One support zone from confirmed pivot lows in the lookback.

    bottom and top include the padding. touches: the dates of the pivot lows in the zone.
    major_touches: the count of touches that are also major pivots (MAJOR_PIVOT bars on each side).
    score: sum of exp(-age / DECAY_DAYS) over the touches. age: the count of bars from the touch to as_of.
    broken_on: the date of the close that broke the zone, or None. A broken zone is not support.
    """

    bottom: float
    top: float
    strength: Strength
    touches: list[date]
    major_touches: int
    score: float
    broken_on: date | None


class Return(Strict):
    """The return of the stock and of the benchmark from the last close on or before start, to as_of.

    relative = (1 + stock) / (1 + benchmark) - 1: the change of the price ratio stock / benchmark. [inferred]
    benchmark and relative are None without a benchmark close on or before start.
    """

    window: str
    start: date
    stock: float
    benchmark: float | None
    relative: float | None


class Trend(Strict):
    """Trend context (plan LS-6). A value is None, or a list or dict leaves it out, when the bars are too few.

    from_52w_high: close / (highest high of the last YEAR_DAYS bars) - 1.
    above_sma: True when the close is above the SMA.
    """

    high_52w: float | None
    from_52w_high: float | None
    returns: list[Return]
    sma: dict[int, float]
    above_sma: dict[int, bool]
    clear_downtrend: bool | None
    downtrend_note: str


class ValueLevels(Strict):
    """The values from the StockAnalysis. mos_price = base x (1 - margin_of_safety)."""

    base: float
    bull: float | None
    moat: Moat
    margin_of_safety: float
    mos_price: float


class AddZone(Strict):
    """A zone to add at. from_close: zone top / close - 1. tranche: the share of the target size.

    needs_demand_sign: True in a clear downtrend. Then wait for a demand sign first, for example a reclaim
    of the zone or a bounce candle in the zone (plan LS-6; report line 75).
    """

    zone: Zone
    from_close: float
    tranche: float
    needs_demand_sign: bool


class ValueExit(Strict):
    """Sell the whole position at or above price (the bull value). from_close: price / close - 1."""

    price: float
    from_close: float
    reached: bool
    note: str


class TriggerStatus(StrEnum):
    TRIGGERED = "triggered"
    CLEAR = "clear"
    UNKNOWN = "unknown"  # the code cannot evaluate the rule: an input is missing
    AGENT_CHECK = "agent_check"  # the rule needs judgment, so the analyst agent checks it


class Trigger(Strict):
    """One thesis-exit or review trigger. values: the inputs and the measured value."""

    name: str
    status: TriggerStatus
    rule: str
    values: dict[str, float]
    note: str = ""


class TradePlan(Strict):
    """A stop-managed plan (trade mode in plan line 129). risk = entry - stop (1R). risk_atr = risk / ATR. target = entry + 2R.

    zone: the support zone under the stop, or None when no intact zone lies below the close. Then the stop is
    the volatility stop, VOLATILITY_STOP_ATR x ATR below the close.
    """

    entry: float
    stop: float
    risk: float
    risk_atr: float
    target: float
    zone: Zone | None
    note: str

    @property
    def new_entry(self) -> bool:
        """True when a support zone lies below the close and the risk is at most MAX_RISK_ATR x ATR."""
        return self.zone is not None and self.risk_atr <= MAX_RISK_ATR


class LevelPlan(Strict):
    """The levels of one stock or ETF at as_of. Code computes every number.

    as_of: the date of the last bar on or before the requested date.
    zones: all zones, highest first, with broken zones. add_zones: highest first.
    no_add_reason: the reason for no add zone. It is empty if and only if add_zones has a zone (plan D3).
    """

    ticker: str
    as_of: date
    close: float
    atr: float
    mode: Mode
    zones: list[Zone]
    trend: Trend
    value: ValueLevels | None
    add_zones: list[AddZone]
    no_add_reason: str
    value_exit: ValueExit | None
    thesis_exit: list[Trigger]
    review: list[Trigger]
    trade: TradePlan | None
    notes: list[str]

    @model_validator(mode="after")
    def _add_zones_or_a_reason(self) -> Self:
        if bool(self.add_zones) == bool(self.no_add_reason):
            raise ValueError("give add zones or a reason for no add zone, not both and not neither")
        return self


# --- support zones ------------------------------------------------------------------------


def support_zones(bars: Sequence[Bar], as_of: date) -> list[Zone]:
    """Support zones at as_of, highest first, from the bars on or before as_of.

    1. Find the confirmed pivot lows (MINOR_PIVOT bars on each side) of the last LOOKBACK bars.
    2. Sort them by price. A pivot joins the zone of the previous pivot when it is within MERGE_ATR x ATR
       of it, and the padded zone stays within MAX_WIDTH_ATR x ATR. Otherwise it starts a new zone.
    3. Pad each zone by PAD_ATR x ATR. Keep zones with MIN_TOUCHES or more touches.
    4. Score each zone by its touches, with a decay by age.
    5. After the last touch, mark the zone broken on one close below bottom - BREAK_ATR x ATR,
       or on BREAK_CLOSES closes in a row below the bottom.
    """
    cut = _cut(bars, as_of)
    return _zones(cut, _atr(cut))


def _cut(bars: Sequence[Bar], as_of: date) -> list[Bar]:
    cut = [b for b in bars if b.day <= as_of]
    if len(cut) < ATR_DAYS:
        raise ValueError(f"{len(cut)} bars on or before {as_of}; the levels need at least {ATR_DAYS}")
    return cut


def _atr(bars: Sequence[Bar]) -> float:
    """ATR(ATR_DAYS) at the last bar. The first value is the mean true range; then Wilder smoothing."""
    true_range = [bars[0].high - bars[0].low] + [
        max(b.high - b.low, abs(b.high - prev.close), abs(b.low - prev.close)) for prev, b in zip(bars, bars[1:])
    ]
    value = sum(true_range[:ATR_DAYS]) / ATR_DAYS
    for tr in true_range[ATR_DAYS:]:
        value = (value * (ATR_DAYS - 1) + tr) / ATR_DAYS
    return value


def _pivot_lows(bars: Sequence[Bar], k: int) -> list[int]:
    """Indices of confirmed pivot lows: the low is below the k lows before it and not above the k lows after it."""
    lows = [b.low for b in bars]
    return [
        i for i in range(k, len(lows) - k)
        if lows[i] < min(lows[i - k:i]) and lows[i] <= min(lows[i + 1:i + k + 1])
    ]


def _pivot_highs(bars: Sequence[Bar], k: int) -> list[int]:
    """Indices of confirmed pivot highs: the mirror of _pivot_lows."""
    highs = [b.high for b in bars]
    return [
        i for i in range(k, len(highs) - k)
        if highs[i] > max(highs[i - k:i]) and highs[i] >= max(highs[i + 1:i + k + 1])
    ]


def _zones(cut: list[Bar], atr: float) -> list[Zone]:
    first = len(cut) - LOOKBACK
    pivots = sorted((i for i in _pivot_lows(cut, MINOR_PIVOT) if i >= first), key=lambda i: cut[i].low)
    groups: list[list[int]] = []
    for i in pivots:
        group = groups[-1] if groups else None
        if (
            group
            and cut[i].low - cut[group[-1]].low <= MERGE_ATR * atr
            and cut[i].low - cut[group[0]].low + 2 * PAD_ATR * atr <= MAX_WIDTH_ATR * atr
        ):
            group.append(i)
        else:
            groups.append([i])
    major = set(_pivot_lows(cut, MAJOR_PIVOT))
    zones = [_zone(cut, sorted(g), atr, major) for g in groups if len(g) >= MIN_TOUCHES]
    return sorted(zones, key=lambda z: z.top, reverse=True)


def _zone(cut: list[Bar], group: list[int], atr: float, major: set[int]) -> Zone:
    lows = [cut[i].low for i in group]
    bottom, top = min(lows) - PAD_ATR * atr, max(lows) + PAD_ATR * atr
    last = len(cut) - 1
    return Zone(
        bottom=bottom,
        top=top,
        strength=Strength.SIGNIFICANT if len(group) >= SIGNIFICANT_TOUCHES else Strength.PROBATIONARY,
        touches=[cut[i].day for i in group],
        major_touches=sum(i in major for i in group),
        score=sum(math.exp(-(last - i) / DECAY_DAYS) for i in group),
        broken_on=_break(cut[group[-1] + 1:], bottom, atr),
    )


def _break(after: Sequence[Bar], bottom: float, atr: float) -> date | None:
    """The date of the first close that breaks a zone with this bottom, or None."""
    run = 0
    for b in after:
        run = run + 1 if b.close < bottom else 0
        if b.close < bottom - BREAK_ATR * atr or run >= BREAK_CLOSES:
            return b.day
    return None


# --- trend context ------------------------------------------------------------------------


def trend_context(bars: Sequence[Bar], as_of: date, benchmark: Sequence[Bar] | None = None) -> Trend:
    """Trend context at as_of (plan LS-6). benchmark: the bars of the benchmark, for example SPY."""
    cut = _cut(bars, as_of)
    return _trend(cut, _bench(benchmark, as_of))


def _bench(benchmark: Sequence[Bar] | None, as_of: date) -> list[Bar] | None:
    return None if benchmark is None else [b for b in benchmark if b.day <= as_of]


def _close_on(bars: Sequence[Bar], day: date) -> float | None:
    """The last close on or before day, or None."""
    i = bisect_right([b.day for b in bars], day)
    return bars[i - 1].close if i else None


def _return(cut: list[Bar], bench: list[Bar] | None, start: date, window: str) -> Return | None:
    first = _close_on(cut, start)
    if first is None:
        return None
    stock = cut[-1].close / first - 1
    base = _close_on(bench, start) if bench else None
    if base is None:
        return Return(window=window, start=start, stock=stock, benchmark=None, relative=None)
    benchmark = bench[-1].close / base - 1
    relative = (1 + stock) / (1 + benchmark) - 1
    return Return(window=window, start=start, stock=stock, benchmark=benchmark, relative=relative)


def _trend(cut: list[Bar], bench: list[Bar] | None) -> Trend:
    close = cut[-1].close
    high = max(b.high for b in cut[-YEAR_DAYS:]) if len(cut) >= YEAR_DAYS else None
    returns = []
    for days, window in ((HALF_YEAR_DAYS, "6m"), (YEAR_DAYS, "12m")):
        if len(cut) > days and (r := _return(cut, bench, cut[-1 - days].day, window)):
            returns.append(r)
    sma = {days: sum(b.close for b in cut[-days:]) / days for days in SMA_DAYS if len(cut) >= days}
    down, note = _downtrend(cut, sma)
    return Trend(
        high_52w=high,
        from_52w_high=close / high - 1 if high else None,
        returns=returns,
        sma=sma,
        above_sma={days: close > value for days, value in sma.items()},
        clear_downtrend=down,
        downtrend_note=note,
    )


def _downtrend(cut: list[Bar], sma: dict[int, float]) -> tuple[bool | None, str]:
    first = len(cut) - LOOKBACK
    highs = [i for i in _pivot_highs(cut, MAJOR_PIVOT) if i >= first]
    lows = [i for i in _pivot_lows(cut, MAJOR_PIVOT) if i >= first]
    if len(highs) < 2 or len(lows) < 2:
        return None, (
            f"{len(highs)} major pivot highs and {len(lows)} major pivot lows in the last {LOOKBACK} bars; "
            "the rule needs 2 of each"
        )
    h1, h2 = (cut[i].high for i in highs[-2:])
    l1, l2 = (cut[i].low for i in lows[-2:])
    close = cut[-1].close
    note = f"pivot highs {h1:.2f} then {h2:.2f}; pivot lows {l1:.2f} then {l2:.2f}; close {close:.2f}"
    if h2 < h1 and l2 < l1 and close < h2:
        return True, note
    if close < l2 and len(sma) == len(SMA_DAYS) and all(close < v for v in sma.values()):
        return True, note + "; breakdown: the close is below the last pivot low and below the 50, 150, and 200-day SMAs"
    return False, note


# --- level plan ---------------------------------------------------------------------------


def plan_levels(
    ticker: str,
    bars: Sequence[Bar],
    as_of: date,
    *,
    benchmark: Sequence[Bar] | None = None,
    analysis: StockAnalysis | None = None,
    history: FinancialHistory | None = None,
    cost: float | None = None,
    held_since: date | None = None,
) -> LevelPlan:
    """The levels of one stock or ETF at as_of, from the bars on or before as_of.

    analysis: the StockAnalysis. Without it, the plan has zones and trend only (for example an ETF).
    With business type outside_method, the plan is stop-managed: a stop, a target, and the thesis-exit triggers.
    Otherwise it is an investment plan: add zones, value exit, and thesis-exit triggers. A cyclical company is an
    investment plan with a margin of safety of MOS_OTHER for any moat (plan decision 17).
    history: the company facts for the thesis-exit triggers. The caller gives facts known at as_of.
    cost: the cost basis per share (Position.average_price). With a cost, the plan has review triggers.
    held_since: the start of the holding window for the relative review trigger. None: 12 months.
    """
    if analysis is not None and analysis.ticker != ticker:
        raise ValueError(f"the analysis is for {analysis.ticker}, not for {ticker}")
    if cost is not None and cost <= 0:
        raise ValueError(f"cost {cost} must be above 0")
    cut = _cut(bars, as_of)
    bench = _bench(benchmark, as_of)
    atr = _atr(cut)
    close = cut[-1].close
    zones = _zones(cut, atr)
    trend = _trend(cut, bench)
    notes = [HEURISTIC, BROKEN]
    value = value_exit = trade = None
    add_zones: list[AddZone] = []
    thesis: list[Trigger] = []
    if analysis is None:
        mode, reason = Mode.PRICE_ONLY, "no value: no StockAnalysis, so price levels and trend only"
    elif analysis.inputs.business_type is BusinessType.OUTSIDE_METHOD:
        reason = "stop-managed: the business is outside the method, so it has no value"
        mode = Mode.TRADE
        trade = _trade(close, atr, zones)
        thesis = _thesis_exit(history, analysis.inputs)
    else:
        if analysis.base is None:
            raise ValueError(f"the analysis of {ticker} has no base value")
        mode = Mode.INVESTMENT
        cyclical = analysis.inputs.business_type is BusinessType.CYCLICAL
        mos = MOS_WIDE if analysis.inputs.moat is Moat.WIDE and not cyclical else MOS_OTHER
        if cyclical:
            notes.append(CYCLICAL_MOS)
        value = ValueLevels(
            base=analysis.base, bull=analysis.bull, moat=analysis.inputs.moat,
            margin_of_safety=mos, mos_price=analysis.base * (1 - mos),
        )
        add_zones, reason = _add_zones(close, zones, value, trend.clear_downtrend)
        value_exit = _value_exit(close, analysis.bull)
        if value_exit is None:
            notes.append("no positive bull value, so no value exit")
        thesis = _thesis_exit(history, analysis.inputs)
    return LevelPlan(
        ticker=ticker,
        as_of=cut[-1].day,
        close=close,
        atr=atr,
        mode=mode,
        zones=zones,
        trend=trend,
        value=value,
        add_zones=add_zones,
        no_add_reason=reason,
        value_exit=value_exit,
        thesis_exit=thesis,
        review=_review(cut, bench, cost, held_since) if cost is not None else [],
        trade=trade,
        notes=notes,
    )


def _add_zones(
    close: float, zones: list[Zone], value: ValueLevels, downtrend: bool | None
) -> tuple[list[AddZone], str]:
    """Add zones: intact zones with top <= the margin-of-safety price. [inferred] the MAX_ADD_ZONES best scores."""
    mos = value.mos_price
    if mos <= 0:
        return [], f"base value {value.base:.2f} <= 0, so no margin-of-safety price"
    intact = [z for z in zones if z.broken_on is None]
    if not intact:
        return [], f"no intact support zone with {MIN_TOUCHES} or more touches in the last {LOOKBACK} bars"
    fit = [z for z in intact if z.top <= mos]
    if not fit:
        where = f"price {close:.2f} and all" if close > mos else f"price {close:.2f} is below it, but all"
        return [], f"{where} {len(intact)} intact zones above the margin-of-safety price {mos:.2f}"
    best = sorted(fit, key=lambda z: z.score, reverse=True)[:MAX_ADD_ZONES]
    return [
        AddZone(zone=z, from_close=z.top / close - 1, tranche=TRANCHE, needs_demand_sign=downtrend is True)
        for z in sorted(best, key=lambda z: z.top, reverse=True)
    ], ""


def _value_exit(close: float, bull: float | None) -> ValueExit | None:
    if bull is None or bull <= 0:
        return None
    return ValueExit(price=bull, from_close=bull / close - 1, reached=close >= bull, note=VALUE_EXIT)


def _thesis_exit(history: FinancialHistory | None, inputs: AnalystInputs) -> list[Trigger]:
    """The thesis-exit triggers of plan line 128. Code evaluates two. The agent or a later phase checks two."""
    moat = inputs.moat
    flow = Concept.NET_INCOME if inputs.business_type in INCOME_TYPES else Concept.OCF
    name, rule = ("revenue_and_net_income_fall", INCOME_FALL_RULE) if flow is Concept.NET_INCOME else (
        "revenue_and_ocf_fall", FALL_RULE)
    if history is None:
        code = [
            Trigger(name=n, status=TriggerStatus.UNKNOWN, rule=r, values={}, note="no FinancialHistory")
            for n, r in ((name, rule), ("debt_to_ebitda", LEVERAGE_RULE))
        ]
    else:
        code = [_falls(history, flow, name, rule), _leverage(history)]
    return code + [
        Trigger(
            name="moat_downgrade", status=TriggerStatus.AGENT_CHECK, rule="the moat rank falls (plan line 128)",
            values={}, note=f"needs judgment; the moat in this analysis is {moat}",
        ),
        Trigger(
            name="value_trap", status=TriggerStatus.UNKNOWN,
            rule="the value falls on each run, a value trap (plan line 128)",
            values={}, note="needs the values of earlier runs (journal, plan phase P8)",
        ),
    ]


def _falls(history: FinancialHistory, flow: Concept, name: str, rule: str) -> Trigger:
    fy = max(f.fy for facts in history.series.values() for f in facts)
    years = range(fy - FALL_YEARS, fy + 1)
    values: dict[str, float] = {}
    fell: dict[Concept, bool | None] = {}
    for concept in (Concept.REVENUE, flow):
        series = {f.fy: f.value / MILLION for f in history.series.get(concept, [])}
        known = [series.get(y) for y in years]
        values |= {f"{concept}_fy{y}": series[y] for y in years if y in series}
        fell[concept] = None if None in known else all(b < a for a, b in zip(known, known[1:]))
    if None in fell.values():
        gone = ", ".join(c for c, f in fell.items() if f is None)
        status, note = TriggerStatus.UNKNOWN, f"no value in each of FY{fy - FALL_YEARS}-FY{fy} for {gone}"
    else:
        status = TriggerStatus.TRIGGERED if all(fell.values()) else TriggerStatus.CLEAR
        note = f"FY{fy - FALL_YEARS}-FY{fy}, millions"
    return Trigger(name=name, status=status, rule=rule, values=values, note=note)


def _leverage(history: FinancialHistory) -> Trigger:
    gate = debt_gates(history)[GateName.DEBT_TO_EBITDA]
    status = {
        Status.FAIL: TriggerStatus.TRIGGERED, Status.PASS: TriggerStatus.CLEAR, Status.UNKNOWN: TriggerStatus.UNKNOWN,
    }[gate.status]
    values = dict(gate.inputs) | ({"debt_to_ebitda": gate.value} if gate.value is not None else {})
    return Trigger(name="debt_to_ebitda", status=status, rule=LEVERAGE_RULE, values=values, note=gate.note)


def _review(cut: list[Bar], bench: list[Bar] | None, cost: float, held_since: date | None) -> list[Trigger]:
    """The review triggers of plan PM-3 for a position with this cost basis."""
    close = cut[-1].close
    drawdown = Trigger(
        name="drawdown_from_cost",
        status=TriggerStatus.TRIGGERED if close <= cost * (1 - REVIEW_DRAWDOWN) else TriggerStatus.CLEAR,
        rule=f"close at or below cost x (1 - {REVIEW_DRAWDOWN})",
        values={"cost": cost, "close": close, "change": close / cost - 1},
        note=REVIEW,
    )
    rule = f"relative return against the benchmark at or below -{REVIEW_RELATIVE}, since held_since or for 12 months"
    if held_since is not None:
        r = _return(cut, bench, held_since, f"since {held_since}")
    else:
        r = _return(cut, bench, cut[-1 - YEAR_DAYS].day, "12m") if len(cut) > YEAR_DAYS else None
    if r is None or r.relative is None:
        relative = Trigger(
            name="relative_return", status=TriggerStatus.UNKNOWN, rule=rule, values={},
            note=f"needs a stock close and a benchmark close on or before the start. {REVIEW}",
        )
    else:
        relative = Trigger(
            name="relative_return",
            status=TriggerStatus.TRIGGERED if r.relative <= -REVIEW_RELATIVE else TriggerStatus.CLEAR,
            rule=rule,
            values={"stock": r.stock, "benchmark": r.benchmark, "relative": r.relative},
            note=f"window {r.window}, from {r.start}. {REVIEW}",
        )
    return [drawdown, relative]


def _trade(close: float, atr: float, zones: list[Zone]) -> TradePlan:
    """Stop below the nearest intact zone at or below the close, minus the buffer of report line 193.

    With no such zone, the stop is the volatility stop: VOLATILITY_STOP_ATR x ATR below the close.
    """
    below = [z for z in zones if z.broken_on is None and z.bottom < close]
    zone = max(below, key=lambda z: z.top) if below else None
    if zone:
        stop, note = zone.bottom - max(STOP_ATR * atr, STOP_PRICE * close), TRADE
    else:
        stop, note = close - VOLATILITY_STOP_ATR * atr, f"{TRADE} {NO_ZONE}"
    risk = close - stop
    return TradePlan(
        entry=close, stop=stop, risk=risk, risk_atr=risk / atr, target=close + TARGET_R * risk, zone=zone, note=note
    )
