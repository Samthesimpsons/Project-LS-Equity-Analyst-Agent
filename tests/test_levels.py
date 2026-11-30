"""Tests for lsea.levels: support zones, trend context, and the level plan (plan phase P5, check D6).

The synthetic series move along straight lines between turning points, at most 1.0 per bar.
Each bar has high = mid + 1, low = mid - 1, and close = mid, unless a test sets the close.
The true range is then 2.0 on each bar, so ATR(14) is 2.0. With ATR 2.0, the padding is 0.5,
the merge distance is 1.0, the break offset is 1.0, and the width cap is 3.0.
"""

import json
import math
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

from lsea.cli import main
from lsea.contract import AnalystInputs, StockAnalysis
from lsea.data import cache
from lsea.data.edgar import Concept, Fact, FinancialHistory
from lsea.data.prices import Bar
from lsea.levels import (
    LevelPlan,
    Mode,
    Strength,
    TriggerStatus,
    plan_levels,
    support_zones,
    trend_context,
)

FIXTURES = Path(__file__).parent / "fixtures"
MA_INPUTS = json.loads((FIXTURES / "ma_inputs.json").read_text())

# Three touches of the same low (79.0), and a last close of 95.
SUPPORT = (100, 80, 95, 80, 95, 80, 95)
# Two touches at low 69.5 (zone 69.0-70.0), then two touches at low 84.5 (zone 84.0-85.0). Last close 95.
TWO_ZONES = (100, 70.5, 95, 70.5, 95, 85.5, 95, 85.5, 95)
# An old base at low 49.5, a rise to 100, then lower highs and lower lows. Last close 82.
DOWNTREND = (60, 50.5, 60, 50.5, 100, 85, 95, 80, 90, 75, 82)


def days(n: int) -> list[date]:
    """n weekdays from Monday 2024-01-01."""
    out, d = [], date(2024, 1, 1)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def path(*points: float) -> list[float]:
    """Mid prices on straight lines through the points, at most 1.0 per bar. Each point is one bar."""
    mids = [points[0]]
    for a, b in zip(points, points[1:]):
        n = math.ceil(abs(b - a))
        mids += [a + (b - a) * k / n for k in range(1, n)] + [b]
    return mids


def bars(mids: list[float], closes: dict[int, float] | None = None) -> list[Bar]:
    closes = closes or {}
    return [
        Bar(day, mid, mid + 1, mid - 1, closes.get(i, mid), 1000.0)
        for i, (day, mid) in enumerate(zip(days(len(mids)), mids))
    ]


def series(*points: float) -> list[Bar]:
    return bars(path(*points))


def analysis(
    base: float | None, bull: float | None = None, moat: str = "wide", outside: bool = False, cyclical: bool = False,
    business: str | None = None,
):
    data = MA_INPUTS | {"ticker": "TEST", "moat": moat}
    if business == "bank":
        data |= {"business_type": "bank", "primary_method": "Mean P/B", "discount_rate": None,
                 "bear": None, "base": None, "bull": None}
    if business == "financial":
        data |= {"business_type": "financial", "primary_method": "DNI-20"}
    if outside:
        data |= {"business_type": "outside_method", "primary_method": None, "discount_rate": None,
                 "bear": None, "base": None, "bull": None}
    if cyclical:
        data |= {"business_type": "cyclical", "primary_method": "Normalized P/E", "discount_rate": None,
                 "bear": None, "base": None, "bull": None}
    return StockAnalysis(
        ticker="TEST", as_of=date(2026, 11, 27), price=95.0, inputs=AnalystInputs.model_validate(data),
        bear=None, base=base, bull=bull, price_to_value=None, implied_growth=None, sensitivity=None, secondary=[],
    )


def plan(b: list[Bar], **kwargs) -> LevelPlan:
    return plan_levels("TEST", b, b[-1].day, **kwargs)


# --- support zones ------------------------------------------------------------------------


def test_a_level_touched_three_times_gives_one_significant_zone_padded_by_a_quarter_atr():
    b = series(*SUPPORT)
    assert plan(b).atr == 2.0
    [zone] = support_zones(b, b[-1].day)
    # The three pivot lows are 79.0. Padding: 0.25 x ATR = 0.5 on each side.
    assert (zone.bottom, zone.top) == (78.5, 79.5)
    assert zone.strength is Strength.SIGNIFICANT and len(zone.touches) == 3
    assert zone.touches == [b[i].day for i in range(len(b)) if b[i].low == 79.0]
    assert zone.broken_on is None


def test_pivots_exactly_half_an_atr_apart_merge_and_farther_pivots_do_not():
    # Pivot lows 79.0 and 80.0 are 1.0 = 0.5 x ATR apart: one zone with two touches.
    b = series(100, 80, 95, 81, 95)
    [zone] = support_zones(b, b[-1].day)
    assert (zone.bottom, zone.top, zone.strength) == (78.5, 80.5, Strength.PROBATIONARY)
    # Pivot lows 79.0 and 80.5 are 1.5 apart: two single touches, and a single touch is not a zone.
    b = series(100, 80, 95, 81.5, 95)
    assert support_zones(b, b[-1].day) == []


def test_the_merge_chains_through_near_pivots_and_a_gap_starts_a_new_zone():
    # Pivot lows 79.0, 79.8, 80.6 (0.8 apart), then 82.0 (1.4 above 80.6) and 82.4.
    b = series(100, 80, 95, 80.8, 95, 81.6, 95, 83.0, 95, 83.4, 95)
    upper, lower = support_zones(b, b[-1].day)
    assert (upper.bottom, upper.top, len(upper.touches)) == (pytest.approx(81.5), pytest.approx(82.9), 2)
    assert (lower.bottom, lower.top, len(lower.touches)) == (pytest.approx(78.5), pytest.approx(81.1), 3)


def test_a_zone_stops_growing_at_one_and_a_half_atr_wide():
    # Pivot lows 79, 80, 81, 82 are each 1.0 apart. 79-81 padded is 3.0 = 1.5 x ATR wide; 82 would make it 4.0.
    b = series(100, 80, 95, 81, 95, 82, 95, 83, 95)
    [zone] = support_zones(b, b[-1].day)
    assert (zone.bottom, zone.top, len(zone.touches)) == (78.5, 81.5, 3)


def test_pivots_older_than_250_bars_do_not_count():
    b = bars(path(*SUPPORT) + [95.0] * 300)  # A flat line has no pivot low.
    first = min(i for i in range(len(b)) if b[i].low == 79.0)
    # The 250 bars that end at bar first + 249 start at the first touch. One bar later, they do not.
    assert len(support_zones(b, b[first + 249].day)[0].touches) == 3
    assert len(support_zones(b, b[first + 250].day)[0].touches) == 2
    assert support_zones(b, b[-1].day) == []


# --- point in time ------------------------------------------------------------------------


def test_zones_at_a_date_ignore_every_bar_after_it():
    past = series(*SUPPORT)
    # After T: a fourth touch at 80, then a fall through the zone.
    future = series(95, 80, 95, 70)[1:]
    full = past + [Bar(d, *rest) for d, (_, *rest) in zip(days(len(past) + len(future))[len(past):], future)]
    t = past[-1].day
    assert support_zones(full, t) == support_zones(past, t)
    assert plan_levels("TEST", full, t) == plan_levels("TEST", past, t)
    # The bars after T do change the zones at a later date, so the check above is not empty.
    assert support_zones(full, full[-1].day)[0].broken_on is not None


def test_trend_and_review_ignore_benchmark_bars_after_as_of():
    b = bars([50 + 0.2 * i for i in range(300)])
    bench = bars([100 + 0.1 * i for i in range(280)] + [10.0] * 20)  # the benchmark falls after T
    t = b[279].day
    full = plan_levels("TEST", b, t, benchmark=bench, cost=60.0)
    assert full == plan_levels("TEST", b[:280], t, benchmark=bench[:280], cost=60.0)
    assert len(full.trend.returns) == 2 and full.review[1].status is TriggerStatus.CLEAR


def test_a_pivot_counts_only_after_five_later_bars_close():
    b = series(*SUPPORT)
    third = max(i for i in range(len(b)) if b[i].low == 79.0)
    assert len(support_zones(b, b[third + 4].day)[0].touches) == 2
    assert len(support_zones(b, b[third + 5].day)[0].touches) == 3


# --- break rule ---------------------------------------------------------------------------


def break_series(close: float) -> tuple[list[Bar], int]:
    """SUPPORT (zone 78.5-79.5), then one close at `close` with closes at or above 78.5 around it.

    Each close stays inside the range of the next bar, so the true range stays 2.0.
    """
    mids = path(*SUPPORT, 79.5) + [78.5, 78.0, 78.0]
    k = len(mids) - 2
    mids += path(78.0, 95)[1:]
    return bars(mids, {k: close, k + 1: 79.0}), k


def test_one_close_below_the_zone_minus_half_an_atr_breaks_the_zone():
    b, k = break_series(77.4)  # below 78.5 - 1.0 = 77.5
    [zone] = support_zones(b, b[-1].day)
    assert zone.broken_on == b[k].day
    assert support_zones(b, b[k - 1].day)[0].broken_on is None


def test_one_close_at_the_zone_minus_half_an_atr_does_not_break_the_zone():
    b, _ = break_series(77.5)
    assert plan(b).atr == 2.0
    assert support_zones(b, b[-1].day)[0].broken_on is None


def test_two_closes_in_a_row_below_the_zone_break_it_and_one_close_does_not():
    one = series(*SUPPORT, 78.0, 95)  # one close (78.0) below 78.5, above 77.5
    assert support_zones(one, one[-1].day)[0].broken_on is None
    two = series(*SUPPORT, 78.0, 78.2, 95)  # closes 78.0 and 78.2 in a row
    second = next(i for i in range(len(two)) if two[i].close == 78.2)
    assert support_zones(two, two[-1].day)[0].broken_on == two[second].day


def test_a_broken_zone_is_not_an_add_zone_or_a_trade_stop():
    b, _ = break_series(77.4)
    result = plan(b, analysis=analysis(base=200.0))
    assert result.add_zones == [] and "no intact support zone" in result.no_add_reason
    trade = plan(b, analysis=analysis(base=None, outside=True)).trade
    assert trade.zone is None and not trade.new_entry  # the volatility stop, not a stop under the broken zone


# --- trend context ------------------------------------------------------------------------


def test_trend_gives_the_52_week_high_distance_the_smas_and_relative_returns():
    mids = [50 + 0.2 * i for i in range(300)]
    bench_mids = [100 + 0.1 * i for i in range(300)]
    b, bench = bars(mids), bars(bench_mids)
    trend = trend_context(b, b[-1].day, bench)
    close = mids[-1]
    assert trend.high_52w == pytest.approx(close + 1)  # the high of the last bar
    assert trend.from_52w_high == pytest.approx(close / (close + 1) - 1)
    assert trend.sma == pytest.approx({n: sum(mids[-n:]) / n for n in (50, 150, 200)})
    assert trend.above_sma == {50: True, 150: True, 200: True}
    for r, days_back in zip(trend.returns, (126, 252)):
        stock, benchmark = close / mids[-1 - days_back] - 1, bench_mids[-1] / bench_mids[-1 - days_back] - 1
        assert (r.stock, r.benchmark) == (pytest.approx(stock), pytest.approx(benchmark))
        assert r.relative == pytest.approx((1 + stock) / (1 + benchmark) - 1)
    assert [r.window for r in trend.returns] == ["6m", "12m"]


def test_lower_highs_and_lower_lows_below_the_last_high_are_a_clear_downtrend():
    b = series(*DOWNTREND)
    assert trend_context(b, b[-1].day).clear_downtrend is True
    b = series(*SUPPORT)
    assert trend_context(b, b[-1].day).clear_downtrend is False


def test_a_fall_below_the_last_pivot_low_and_all_smas_is_a_clear_downtrend():
    # Higher highs and higher lows, then a fall with no bounce: no new pivot forms (the NVDA case, 2026-11).
    b = series(100, 160, 140, 180, 160, 200, 120)
    trend = trend_context(b, b[-1].day)
    assert not any(trend.above_sma.values())
    assert trend.clear_downtrend is True
    assert "below the last pivot low" in trend.downtrend_note


def test_a_fall_below_the_last_pivot_low_above_the_200_day_sma_is_not_a_clear_downtrend():
    b = series(20, 250, 240, 300, 290, 330, 288)
    trend = trend_context(b, b[-1].day)
    assert trend.above_sma[200] is True
    assert trend.clear_downtrend is False


def test_a_close_below_all_smas_above_the_last_pivot_low_is_not_a_breakdown():
    b = series(250, 120, 160, 110, 170, 130)  # higher high, lower low, close 130 above the last low 109
    trend = trend_context(b, b[-1].day)
    assert all(b[-1].close < v - 5 for v in trend.sma.values())  # clearly below each SMA, not a tie
    assert trend.clear_downtrend is False


# --- add zones ----------------------------------------------------------------------------


def test_add_zones_at_the_margin_of_safety_boundary_for_a_wide_moat():
    b = series(*TWO_ZONES)  # zone tops 85.0 and 70.0
    # Wide moat: margin of safety 15%. Base 100 gives the margin-of-safety price 85.0, so both zones qualify.
    result = plan(b, analysis=analysis(base=100.0))
    assert result.value.mos_price == 85.0
    assert [z.zone.top for z in result.add_zones] == [85.0, 70.0]
    assert all(z.tranche == pytest.approx(1 / 3) and not z.needs_demand_sign for z in result.add_zones)
    assert result.add_zones[0].from_close == pytest.approx(85.0 / 95.0 - 1)
    # A base a little lower puts the margin-of-safety price just below the top of the upper zone.
    assert [z.zone.top for z in plan(b, analysis=analysis(base=99.99)).add_zones] == [70.0]


@pytest.mark.parametrize("moat", ["narrow", "none"])
def test_add_zones_at_the_margin_of_safety_boundary_for_other_moats(moat):
    b = series(*TWO_ZONES)
    # Other moats: margin of safety 30%. Base 100 gives the margin-of-safety price 70.0.
    result = plan(b, analysis=analysis(base=100.0, moat=moat))
    assert result.value.mos_price == 70.0
    assert [z.zone.top for z in result.add_zones] == [70.0]
    result = plan(b, analysis=analysis(base=99.99, moat=moat))
    assert result.add_zones == []
    assert result.no_add_reason == "price 95.00 and all 2 intact zones above the margin-of-safety price 69.99"


def test_no_add_zone_for_an_etf_without_a_value_or_without_zones():
    b = series(*SUPPORT)
    assert "no value" in plan(b).no_add_reason
    flat = bars([95.0] * 60)
    assert "no intact support zone" in plan(flat, analysis=analysis(base=200.0)).no_add_reason


def test_add_zones_in_a_clear_downtrend_need_a_demand_sign_first():
    b = series(*DOWNTREND)
    [add] = plan(b, analysis=analysis(base=100.0)).add_zones
    assert (add.zone.top, add.needs_demand_sign) == (50.0, True)
    [add] = plan(series(*SUPPORT), analysis=analysis(base=100.0)).add_zones
    assert add.needs_demand_sign is False


def test_at_most_three_add_zones_with_the_best_scores():
    # Four zones; each later zone is higher, so the lowest zone has the oldest touches and the lowest score.
    b = series(100, 79.5, 100, 79.5, 100, 84.5, 100, 84.5, 100, 89.5, 100, 89.5, 100, 94.5, 100, 94.5, 100)
    zones = support_zones(b, b[-1].day)
    assert len(zones) == 4 and min(zones, key=lambda z: z.score).top == 79.0
    result = plan(b, analysis=analysis(base=200.0))
    assert [z.zone.top for z in result.add_zones] == [94.0, 89.0, 84.0]


# --- value exit, review, trade ------------------------------------------------------------


def test_the_value_exit_is_a_full_exit_at_the_bull_value():
    b = series(*SUPPORT)  # close 95
    # Plan decision 13: sell the whole position when the price is way above the IV, at the bull value.
    exit_ = plan(b, analysis=analysis(base=80.0, bull=95.0)).value_exit
    assert (exit_.price, exit_.from_close, exit_.reached) == (95.0, 0.0, True)
    assert "way above" in exit_.note and "decision 13" in exit_.note
    exit_ = plan(b, analysis=analysis(base=80.0, bull=95.01)).value_exit
    assert (exit_.price, exit_.reached) == (95.01, False)
    assert exit_.from_close == pytest.approx(95.01 / 95 - 1)


def review(result: LevelPlan, name: str):
    return next(t for t in result.review if t.name == name)


def test_review_trigger_at_minus_20_percent_from_cost():
    b = bars([100.0] * 300 + path(100, 80)[1:])  # close 80
    assert review(plan(b, cost=100.0), "drawdown_from_cost").status is TriggerStatus.TRIGGERED
    hold = review(plan(b, cost=99.99), "drawdown_from_cost")
    assert hold.status is TriggerStatus.CLEAR and hold.values["change"] == pytest.approx(80 / 99.99 - 1)
    assert plan(b).review == []  # no cost, no review triggers


def test_review_trigger_at_minus_15_percent_against_the_benchmark():
    bench = bars([100.0] * 315)
    down = bars([100.0] * 300 + path(100, 85)[1:])  # 12 months ago 100, now 85: relative -15%
    assert review(plan(down, cost=90.0, benchmark=bench), "relative_return").status is TriggerStatus.TRIGGERED
    less = bars([100.0] * 300 + path(100, 85.5)[1:])
    assert review(plan(less, cost=90.0, benchmark=bench), "relative_return").status is TriggerStatus.CLEAR
    # A holding window from a later start replaces the 12 months: from 89 to 85 is less than -15%.
    since = down[310].day
    trigger = review(plan(down, cost=90.0, benchmark=bench, held_since=since), "relative_return")
    assert trigger.status is TriggerStatus.CLEAR and trigger.values["relative"] == pytest.approx(85 / 89 - 1)
    assert review(plan(down, cost=90.0), "relative_return").status is TriggerStatus.UNKNOWN  # no benchmark


def test_trade_mode_puts_the_stop_below_the_nearest_zone_and_the_target_at_2r():
    result = plan(series(*SUPPORT), analysis=analysis(base=None, outside=True))
    assert result.mode is Mode.TRADE and result.add_zones == [] and result.value_exit is None
    trade = result.trade
    # Zone 78.5-79.5; buffer max(0.25 x 2.0, 0.5% x 95) = 0.5.
    assert (trade.entry, trade.stop, trade.risk, trade.target, trade.risk_atr) == (95.0, 78.0, 17.0, 129.0, 8.5)
    assert "not investment mode" in trade.note
    # At a price of 195, 0.5% of the price (0.975) is more than 0.25 x ATR.
    trade = plan(bars([m + 100 for m in path(*SUPPORT)]), analysis=analysis(base=None, outside=True)).trade
    assert trade.stop == pytest.approx(178.5 - 0.975)
    assert trade.target == pytest.approx(195 + 2 * (195 - trade.stop))


def test_a_cyclical_gets_investment_mode_with_a_30_percent_margin_of_safety_for_any_moat():
    # Plan decision 17 replaces decision 11 ("trade only"): a cyclical has a normalized value.
    result = plan(series(*SUPPORT), analysis=analysis(base=100.0, bull=130.0, cyclical=True, moat="wide"))
    assert result.mode is Mode.INVESTMENT and result.trade is None and result.value_exit is not None
    assert result.value.margin_of_safety == 0.30 and result.value.mos_price == pytest.approx(70.0)
    assert any("30% for any moat" in n for n in result.notes)
    names = {t.name for t in result.thesis_exit}
    assert names == {"revenue_and_ocf_fall", "debt_to_ebitda", "moat_downgrade", "value_trap"}
    wide = plan(series(*SUPPORT), analysis=analysis(base=100.0, bull=130.0, moat="wide"))
    assert wide.value.margin_of_safety == 0.15  # a wide moat that is not cyclical


def test_trade_mode_keeps_the_thesis_exit_triggers_and_a_stop_break_means_review():
    # Plan decision 12: for a held position, a close below the stop forces a new deep dive, not a sale.
    result = plan(series(*SUPPORT), analysis=analysis(base=None, outside=True))
    names = {t.name for t in result.thesis_exit}
    assert names == {"revenue_and_ocf_fall", "debt_to_ebitda", "moat_downgrade", "value_trap"}
    assert "not a sell signal" in result.trade.note and "stop-managed" in result.no_add_reason


def test_trade_mode_without_a_zone_below_the_close_gets_a_volatility_stop_and_no_new_entry():
    """NVDA on 2026-11-29: no intact zone below the close gave a held trade-mode position no stop."""
    trade = plan(bars([95.0] * 60), analysis=analysis(base=None, outside=True)).trade
    # ATR 2.0: stop = 95 - 2 x 2.0 = 91, target = 95 + 2R = 103.
    assert trade.zone is None and (trade.stop, trade.risk_atr, trade.target) == (91.0, 2.0, 103.0)
    assert trade.new_entry is False and "2 x ATR below the close" in trade.note


@pytest.mark.parametrize("last, new_entry", [(82, True), (83, False)])
def test_a_trade_is_a_new_entry_only_with_support_below_and_a_risk_of_at_most_2_atr(last, new_entry):
    # Zone 78.5-79.5, stop 78.0, ATR 2.0: the risk is 4.0 (2.0 x ATR) at 82 and 5.0 (2.5 x ATR) at 83.
    trade = plan(series(100, 80, 95, 80, 95, 80, last), analysis=analysis(base=None, outside=True)).trade
    assert trade.zone is not None and trade.stop == 78.0
    assert trade.risk_atr == pytest.approx((last - 78.0) / 2.0) and trade.new_entry is new_entry


def test_a_price_only_plan_has_zones_and_trend_only():
    result = plan(series(*SUPPORT))
    assert result.mode is Mode.PRICE_ONLY and len(result.zones) == 1
    assert (result.value, result.value_exit, result.trade, result.thesis_exit, result.review) == (None, None, None, [], [])
    assert len(plan(series(*SUPPORT), cost=100.0).review) == 2


# --- thesis exit --------------------------------------------------------------------------


def history(series: dict[Concept, dict[int, float]]) -> FinancialHistory:
    return FinancialHistory(
        ticker="TEST", cik=1, name="Test Co", taxonomy="us-gaap", currency="USD",
        url="https://data.sec.gov/test", accessed=date(2026, 11, 29),
        series={
            concept: [
                Fact(fy=fy, end=date(fy, 12, 31), value=v * 1e6, tag="us-gaap:Test", form="10-K",
                     filed=date(fy + 1, 2, 15), url="https://www.sec.gov/test")
                for fy, v in sorted(years.items())
            ]
            for concept, years in series.items()
        },
    )


FALLING = {
    Concept.REVENUE: {2023: 100, 2024: 90, 2025: 80},
    Concept.OCF: {2023: 50, 2024: 40, 2025: 30},
    Concept.TOTAL_DEBT: {2025: 400},
    Concept.OPERATING_INCOME: {2025: 90},
    Concept.D_AND_A: {2025: 10},
}


def exits(company: dict) -> dict[str, TriggerStatus]:
    result = plan(series(*SUPPORT), analysis=analysis(base=100.0), history=history(company))
    return {t.name: t.status for t in result.thesis_exit}


def test_thesis_exit_triggers_from_the_financial_history():
    assert exits(FALLING) == {
        "revenue_and_ocf_fall": TriggerStatus.TRIGGERED,  # both fall in 2024 and 2025
        "debt_to_ebitda": TriggerStatus.TRIGGERED,  # 400 / (90 + 10) = 4.0
        "moat_downgrade": TriggerStatus.AGENT_CHECK,
        "value_trap": TriggerStatus.UNKNOWN,
    }
    steady = FALLING | {Concept.OCF: {2023: 50, 2024: 40, 2025: 45}, Concept.TOTAL_DEBT: {2025: 300}}
    assert exits(steady)["revenue_and_ocf_fall"] is TriggerStatus.CLEAR
    assert exits(steady)["debt_to_ebitda"] is TriggerStatus.CLEAR  # 3.0 passes the gate
    gap = FALLING | {Concept.OCF: {2024: 40, 2025: 30}}
    assert exits(gap)["revenue_and_ocf_fall"] is TriggerStatus.UNKNOWN
    no_history = plan(series(*SUPPORT), analysis=analysis(base=100.0)).thesis_exit
    assert {t.status for t in no_history[:2]} == {TriggerStatus.UNKNOWN}


@pytest.mark.parametrize("business", ["bank", "financial"])
def test_banks_and_financial_firms_use_net_income_in_place_of_ocf(business):
    """OCF of a bank or an insurer holds loan, deposit, and float flows: it means little (plan P6 open point)."""
    def statuses(company):
        result = plan(series(*SUPPORT), analysis=analysis(base=100.0, business=business), history=history(company))
        return {t.name: t for t in result.thesis_exit}

    falling = FALLING | {Concept.OCF: {2023: 50, 2024: 60, 2025: 70}, Concept.NET_INCOME: {2023: 20, 2024: 15, 2025: 10}}
    trigger = statuses(falling)["revenue_and_net_income_fall"]
    assert trigger.status is TriggerStatus.TRIGGERED and "net income" in trigger.rule
    assert trigger.values["net_income_fy2025"] == 10
    steady = falling | {Concept.NET_INCOME: {2023: 20, 2024: 15, 2025: 16}}
    assert statuses(steady)["revenue_and_net_income_fall"].status is TriggerStatus.CLEAR
    assert "revenue_and_ocf_fall" not in statuses(steady)


# --- contract and errors ------------------------------------------------------------------


def test_a_plan_needs_add_zones_or_a_reason():
    good = plan(series(*SUPPORT)).model_dump()
    with pytest.raises(ValidationError, match="add zones or a reason"):
        LevelPlan.model_validate(good | {"no_add_reason": ""})


def test_wrong_inputs_are_refused():
    b = series(*SUPPORT)
    with pytest.raises(ValueError, match="not for OTHER"):
        plan_levels("OTHER", b, b[-1].day, analysis=analysis(base=100.0))
    with pytest.raises(ValueError, match="above 0"):
        plan(b, cost=0.0)
    with pytest.raises(ValueError, match="at least 14"):
        support_zones(b, b[5].day)


# --- command line -------------------------------------------------------------------------


class FakeTicker:
    """Stands in for yfinance.Ticker. Each symbol gets the SUPPORT series."""

    def __init__(self, symbol):
        self.history_metadata = {"currency": "USD"}

    def history(self, **kwargs):
        b = series(*SUPPORT)
        index = pd.DatetimeIndex([x.day.isoformat() for x in b], tz="America/New_York")
        columns = {"Open": [x.open for x in b], "High": [x.high for x in b], "Low": [x.low for x in b],
                   "Close": [x.close for x in b], "Volume": [x.volume for x in b], "Stock Splits": [0.0] * len(b)}
        return pd.DataFrame(columns, index=index)


@pytest.fixture
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr("yfinance.Ticker", FakeTicker)
    monkeypatch.setattr("lsea.pipeline.load_history", lambda ticker, refresh=False: history(FALLING))


def test_cli_levels_prints_a_price_only_plan(offline, capsys):
    assert main(["levels", "test"]) == 0
    result = LevelPlan.model_validate_json(capsys.readouterr().out)
    assert (result.ticker, result.mode, result.close) == ("TEST", Mode.PRICE_ONLY, 95.0)
    assert [(z.bottom, z.top) for z in result.zones] == [(78.5, 79.5)]
    assert result.trend.returns == []  # 96 bars are fewer than 6 months


def test_cli_levels_with_an_analysis_and_a_cost(offline, tmp_path, capsys):
    path_ = tmp_path / "analysis.json"
    path_.write_text(analysis(base=100.0, bull=120.0).model_dump_json())
    assert main(["levels", "TEST", "--analysis", str(path_), "--cost", "125"]) == 0
    result = LevelPlan.model_validate_json(capsys.readouterr().out)
    assert result.mode is Mode.INVESTMENT and [z.zone.top for z in result.add_zones] == [79.5]
    assert result.value_exit.price == 120.0
    assert {t.name: t.status for t in result.thesis_exit}["debt_to_ebitda"] is TriggerStatus.TRIGGERED
    assert review(result, "drawdown_from_cost").status is TriggerStatus.TRIGGERED  # 95 <= 125 x 0.8
    assert main(["levels", "MSFT", "--analysis", str(path_)]) == 1
    assert "not for MSFT" in capsys.readouterr().err
