"""Price levels for one stock or ETF: support zones, trend context, add zones, the value exit, and triggers."""

import itertools
import math
from bisect import bisect_right
from collections.abc import Sequence
from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import model_validator

from lsea.contract import INCOME_TYPES, AnalystInputs, BusinessType, Moat, StockAnalysis, Strict
from lsea.data.edgar import Concept, FinancialHistory
from lsea.data.prices import Bar
from lsea.quality import DEBT_TO_EBITDA_MAX, GateName, Status, debt_gates

ATR_DAYS = 14
MINOR_PIVOT = 5
MAJOR_PIVOT = 10
LOOKBACK = 250
MERGE_ATR = 0.5
PAD_ATR = 0.25
MAX_WIDTH_ATR = 1.5
MIN_TOUCHES = 2
SIGNIFICANT_TOUCHES = 3
DECAY_DAYS = 90
BREAK_ATR = 0.5
BREAK_CLOSES = 2

STOP_ATR = 0.25
STOP_PRICE = 0.005
TARGET_R = 2.0
MAX_RISK_ATR = 2.0
VOLATILITY_STOP_ATR = MAX_RISK_ATR

YEAR_DAYS = 252
HALF_YEAR_DAYS = 126
SMA_DAYS = (50, 150, 200)

MOS_MIN = 0.15  # the lowest margin: the old margin of a wide moat
MOS_MAX = 0.30  # the highest margin: the old margin of the other moats
CYCLICAL_MOS = "cyclical: the margin of safety is 30% for any moat, because the cycle can cut the earnings"
NO_MOAT_MOS = "no moat: the margin of safety is 30%"
NO_BEAR_MOS = "no bear value: the margin of safety is 30%"
TRANCHE = 1 / 3
MAX_ADD_ZONES = 3
FALL_YEARS = 2
FALL_RULE = f"revenue and OCF both fall in each of the last {FALL_YEARS} fiscal years"
INCOME_FALL_RULE = (
    f"revenue and net income both fall in each of the last {FALL_YEARS} fiscal years. "
    "For banks and financial firms, net income replaces OCF."
)
LEVERAGE_RULE = f"Debt/EBITDA above {DEBT_TO_EBITDA_MAX}: the debt gate fails"
REVIEW_DRAWDOWN = 0.20
REVIEW_RELATIVE = 0.15

MILLION = 1e6
HEURISTIC = "Heuristic levels: in a 10-year test of US stocks, support zones bounced no more often than random levels."
BROKEN = "A broken zone is candidate resistance (report line 191). It is not support, and it is not a short signal."
REVIEW = "A review trigger forces a new deep dive. It is not a sell signal."
VALUE_EXIT = (
    "Sell the position at or above the bull value (part-1-notes.md:121, 209; "
    "part-2-notes.md:63). At that price, the stock is expensive. "
    "Do not sell only because the price reaches the IV (part-1-notes.md:233)."
)
TRADE = (
    "Stop-managed, not investment mode: the business is outside the method, so no value sets the levels. "
    "Khoo trades such stocks with a stop and a target of at least 2R (part-1-notes.md:210; report lines 42, 65-67). "
    f"The entry is the close at as_of, for reference. A risk above {MAX_RISK_ATR} x ATR is no new entry "
    "(line 193). For a held position, a close below the stop forces a new deep dive. "
    "It is not a sell signal."
)
NO_ZONE = (
    f"No intact support zone lies below the close. The stop is {VOLATILITY_STOP_ATR:g} x ATR below the close: "
    "the widest stop that the trade rules allow (report line 193). It is no new entry: Khoo does not buy "
    'without support, because "cheap can get cheaper" (report line 48).'
)


class Mode(StrEnum):
    """INVESTMENT: levels from a value. TRADE: a stop and a target (outside_method). PRICE_ONLY: no StockAnalysis."""

    INVESTMENT = "investment"
    TRADE = "trade"
    PRICE_ONLY = "price_only"


class Strength(StrEnum):
    """SIGNIFICANT: SIGNIFICANT_TOUCHES or more touches. PROBATIONARY: MIN_TOUCHES or more."""

    SIGNIFICANT = "significant"
    PROBATIONARY = "probationary"


class Zone(Strict):
    """One support zone from confirmed pivot lows. bottom and top include the padding.

    score: the sum of exp(-age / DECAY_DAYS) over the touches, with age in bars to as_of.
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

    relative = (1 + stock) / (1 + benchmark) - 1. benchmark and relative are None without a benchmark close.
    """

    window: str
    start: date
    stock: float
    benchmark: float | None
    relative: float | None


class Trend(Strict):
    """Trend context. from_52w_high = close / 52-week high - 1.

    With too few bars, a value is None, and a list or dict does not include the entry.
    """

    high_52w: float | None
    from_52w_high: float | None
    returns: list[Return]
    sma: dict[int, float]
    above_sma: dict[int, bool]
    clear_downtrend: bool | None
    downtrend_note: str


class ValueLevels(Strict):
    """The values from the StockAnalysis. mos_price = base x (1 - margin_of_safety). mos_reason: why that margin.

    bear and mos_reason are None and "" in a file from before the range-based margin.
    """

    base: float
    bull: float | None
    moat: Moat
    margin_of_safety: float
    mos_price: float
    bear: float | None = None
    mos_reason: str = ""


class AddZone(Strict):
    """A zone to add at. from_close = zone top / close - 1. tranche: the share of the target size.

    needs_demand_sign: True in a clear downtrend. Then wait for a reclaim of the zone or a bounce candle in it.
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
    """UNKNOWN: an input is missing. AGENT_CHECK: the rule needs judgment, so the analyst agent checks it."""

    TRIGGERED = "triggered"
    CLEAR = "clear"
    UNKNOWN = "unknown"
    AGENT_CHECK = "agent_check"


class Trigger(Strict):
    """One thesis-exit or review trigger. values: the inputs and the measured value."""

    name: str
    status: TriggerStatus
    rule: str
    values: dict[str, float]
    note: str = ""


class TradePlan(Strict):
    """A stop-managed plan. risk = entry - stop (1R). target = entry + TARGET_R x risk.

    zone: the support zone under the stop. None: no intact zone is below the close, so the stop is the volatility stop.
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
    """The levels of one stock or ETF at as_of. as_of is the date of the last bar on or before the requested date.

    zones (with the broken zones) and add_zones go highest first.
    no_add_reason is empty if and only if add_zones has a zone.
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


def support_zones(bars: Sequence[Bar], as_of: date) -> list[Zone]:
    """Support zones at as_of, highest first, from the pivot lows (MINOR_PIVOT) of the last LOOKBACK bars.

    Pivots sorted by price merge within MERGE_ATR x ATR. Padding: PAD_ATR x ATR. Width: at most MAX_WIDTH_ATR x ATR.
    A zone needs MIN_TOUCHES. A later close below bottom - BREAK_ATR x ATR, or BREAK_CLOSES in a row, breaks it.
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
        max(b.high - b.low, abs(b.high - prev.close), abs(b.low - prev.close)) for prev, b in itertools.pairwise(bars)
    ]
    value = sum(true_range[:ATR_DAYS]) / ATR_DAYS
    for tr in true_range[ATR_DAYS:]:
        value = (value * (ATR_DAYS - 1) + tr) / ATR_DAYS
    return value


def _pivot_lows(bars: Sequence[Bar], k: int) -> list[int]:
    """Indices of confirmed pivot lows. A pivot low is below the k lows before it and not above the k lows after it."""
    lows = [b.low for b in bars]
    return [
        i for i in range(k, len(lows) - k) if lows[i] < min(lows[i - k : i]) and lows[i] <= min(lows[i + 1 : i + k + 1])
    ]


def _pivot_highs(bars: Sequence[Bar], k: int) -> list[int]:
    """Indices of confirmed pivot highs: the mirror of _pivot_lows."""
    highs = [b.high for b in bars]
    return [
        i
        for i in range(k, len(highs) - k)
        if highs[i] > max(highs[i - k : i]) and highs[i] >= max(highs[i + 1 : i + k + 1])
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
        broken_on=_break(cut[group[-1] + 1 :], bottom, atr),
    )


def _break(after: Sequence[Bar], bottom: float, atr: float) -> date | None:
    """The date of the first close that breaks a zone with this bottom, or None."""
    run = 0
    for b in after:
        run = run + 1 if b.close < bottom else 0
        if b.close < bottom - BREAK_ATR * atr or run >= BREAK_CLOSES:
            return b.day
    return None


def trend_context(bars: Sequence[Bar], as_of: date, benchmark: Sequence[Bar] | None = None) -> Trend:
    """Trend context at as_of. benchmark: the bars of the benchmark, for example SPY."""
    cut = _cut(bars, as_of)
    return _trend(cut, _bench(benchmark, as_of))


def _bench(benchmark: Sequence[Bar] | None, as_of: date) -> list[Bar] | None:
    return None if benchmark is None else [b for b in benchmark if b.day <= as_of]


def _close_on(bars: Sequence[Bar], day: date) -> float | None:
    """The last close on or before day, or None."""
    i = bisect_right([b.day for b in bars], day)
    return bars[i - 1].close if i else None


def _return(cut: list[Bar], bench: list[Bar] | None, days: int, window: str) -> Return:
    """The return over the last days bars, also against the benchmark. cut has more than days bars."""
    start = cut[-1 - days].day
    stock = cut[-1].close / cut[-1 - days].close - 1
    base = _close_on(bench, start) if bench else None
    if not bench or base is None:
        return Return(window=window, start=start, stock=stock, benchmark=None, relative=None)
    benchmark = bench[-1].close / base - 1
    relative = (1 + stock) / (1 + benchmark) - 1
    return Return(window=window, start=start, stock=stock, benchmark=benchmark, relative=relative)


def _trend(cut: list[Bar], bench: list[Bar] | None) -> Trend:
    close = cut[-1].close
    high = max(b.high for b in cut[-YEAR_DAYS:]) if len(cut) >= YEAR_DAYS else None
    returns = []
    for days, window in ((HALF_YEAR_DAYS, "6m"), (YEAR_DAYS, "12m")):
        if len(cut) > days:
            returns.append(_return(cut, bench, days, window))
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
    """Clear downtrend: the last 2 major pivot highs and lows fall, and the close is below the last pivot high.

    The pivot test lags a fall with no bounce. So a close below the last pivot low and all SMA_DAYS SMAs also counts.
    """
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


def plan_levels(
    ticker: str,
    bars: Sequence[Bar],
    as_of: date,
    *,
    benchmark: Sequence[Bar] | None = None,
    analysis: StockAnalysis | None = None,
    history: FinancialHistory | None = None,
    cost: float | None = None,
) -> LevelPlan:
    """The levels of one stock or ETF at as_of. The Mode follows from analysis and its business type.

    It uses only the bars on or before as_of. The levels are long-only and give no short signal.
    The margin of safety comes from margin_of_safety(). history: company facts known at as_of.
    cost: the cost basis per share (Position.average_price). It adds the review triggers.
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
        mos, mos_reason = margin_of_safety(analysis, analysis.base)
        value = ValueLevels(
            base=analysis.base,
            bull=analysis.bull,
            moat=analysis.inputs.moat,
            margin_of_safety=mos,
            mos_price=analysis.base * (1 - mos),
            bear=analysis.bear,
            mos_reason=mos_reason,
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
        review=_review(cut, bench, cost) if cost is not None else [],
        trade=trade,
        notes=notes,
    )


def margin_of_safety(analysis: StockAnalysis, base: float) -> tuple[float, str]:
    """The gap from the base value down to the bear value, kept from MOS_MIN to MOS_MAX, and the reason.

    Inside that range, the margin-of-safety price is the bear value. MOS_MAX for a cyclical company,
    for moat none, and for a missing bear value or a base value at or below 0.
    """
    if analysis.inputs.business_type is BusinessType.CYCLICAL:
        return MOS_MAX, CYCLICAL_MOS
    if analysis.inputs.moat is Moat.NONE:
        return MOS_MAX, NO_MOAT_MOS
    if analysis.bear is None or base <= 0:
        return MOS_MAX, NO_BEAR_MOS
    gap = 1 - analysis.bear / base
    mos = min(max(gap, MOS_MIN), MOS_MAX)
    where = f"the bear value {analysis.bear:.2f} is {gap:.1%} below the base value"
    if mos == gap:
        return mos, f"{where}, so the margin-of-safety price is the bear value"
    limit = "minimum" if mos == MOS_MIN else "maximum"
    return mos, f"{where}, so the margin of safety is the {limit} of {mos:.0%}"


def _add_zones(
    close: float, zones: list[Zone], value: ValueLevels, downtrend: bool | None
) -> tuple[list[AddZone], str]:
    """The MAX_ADD_ZONES best-scored intact zones with top <= the margin-of-safety price, or a reason for none."""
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
    """The thesis-exit triggers. Code evaluates two. The bear analyst and the report check moat_downgrade.

    Banks and financial firms use net income, because their OCF holds loan, deposit, and float flows.
    """
    moat = inputs.moat
    flow = Concept.NET_INCOME if inputs.business_type in INCOME_TYPES else Concept.OCF
    name, rule = (
        ("revenue_and_net_income_fall", INCOME_FALL_RULE)
        if flow is Concept.NET_INCOME
        else ("revenue_and_ocf_fall", FALL_RULE)
    )
    if history is None:
        code = [
            Trigger(name=n, status=TriggerStatus.UNKNOWN, rule=r, values={}, note="no FinancialHistory")
            for n, r in ((name, rule), ("debt_to_ebitda", LEVERAGE_RULE))
        ]
    else:
        code = [_falls(history, flow, name, rule), _leverage(history)]
    return code + [
        Trigger(
            name="moat_downgrade",
            status=TriggerStatus.AGENT_CHECK,
            rule="the moat rank falls",
            values={},
            note=f"needs judgment; the moat in this analysis is {moat}",
        ),
    ]


def _falls(history: FinancialHistory, flow: Concept, name: str, rule: str) -> Trigger:
    fy = max(f.fy for facts in history.series.values() for f in facts)
    years = range(fy - FALL_YEARS, fy + 1)
    values: dict[str, float] = {}
    fell: dict[Concept, bool | None] = {}
    for concept in (Concept.REVENUE, flow):
        series = {f.fy: f.value / MILLION for f in history.series.get(concept, [])}
        known = [series[y] for y in years if y in series]
        values |= {f"{concept}_fy{y}": series[y] for y in years if y in series}
        fell[concept] = None if len(known) < len(years) else all(b < a for a, b in itertools.pairwise(known))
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
        Status.FAIL: TriggerStatus.TRIGGERED,
        Status.PASS: TriggerStatus.CLEAR,
        Status.UNKNOWN: TriggerStatus.UNKNOWN,
    }[gate.status]
    values = dict(gate.inputs) | ({"debt_to_ebitda": gate.value} if gate.value is not None else {})
    return Trigger(name="debt_to_ebitda", status=status, rule=LEVERAGE_RULE, values=values, note=gate.note)


def _review(cut: list[Bar], bench: list[Bar] | None, cost: float) -> list[Trigger]:
    """The review triggers for a position with this cost basis. The caller gives the benchmark (the CLI gives SPY)."""
    close = cut[-1].close
    drawdown = Trigger(
        name="drawdown_from_cost",
        status=TriggerStatus.TRIGGERED if close <= cost * (1 - REVIEW_DRAWDOWN) else TriggerStatus.CLEAR,
        rule=f"close at or below cost x (1 - {REVIEW_DRAWDOWN})",
        values={"cost": cost, "close": close, "change": close / cost - 1},
        note=REVIEW,
    )
    rule = f"relative return against the benchmark at or below -{REVIEW_RELATIVE} over 12 months"
    r = _return(cut, bench, YEAR_DAYS, "12m") if len(cut) > YEAR_DAYS else None
    if r is None or r.relative is None or r.benchmark is None:
        relative = Trigger(
            name="relative_return",
            status=TriggerStatus.UNKNOWN,
            rule=rule,
            values={},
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
    """Stop below the nearest intact zone under the close, minus the buffer of report line 193, or the volatility stop.

    The volatility stop is VOLATILITY_STOP_ATR x ATR below the close.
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
