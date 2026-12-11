"""Tests for the walk-forward zone test (scripts/zone_test.py). The prices are made up."""

import itertools
import math
import random
from collections import Counter
from datetime import date, timedelta

import pytest
import zone_test
from test_levels import SUPPORT, bars, path, series
from zone_test import HORIZON, WINDOW, Event, Level, Snapshot

from lsea.data.cache import DataError
from lsea.data.prices import Bar

LEVEL = Level(bottom=90.0, top=95.0, significant=True)  # with ATR 2: a bounce at 97, a break below 89


def closes(*values: float, low: float | None = None) -> list[Bar]:
    """One bar per close. The bar at index 1 has the given low, so it enters LEVEL from above."""
    day = date(2026, 1, 5)
    out = [Bar(day + timedelta(days=i), c, c + 0.5, c - 0.5, c, 1.0) for i, c in enumerate(values)]
    if low is not None:
        out[1] = out[1]._replace(low=low)
    return out


@pytest.mark.parametrize(
    ("values", "end", "result"),
    [
        ([100, 96, 96.5, 97, 92], 3, "bounce"),
        ([100, 96, 92, 88.9, 99], 3, "break"),
        ([100, 96, *([96.0] * (HORIZON + 5))], HORIZON, "neither"),
        ([100, 96, 96.5], 2, "neither"),  # the series ends first
    ],
)
def test_the_outcome_is_the_first_close_past_the_bounce_or_the_break_line(values, end, result):
    assert zone_test.outcome(closes(*values), 1, LEVEL, 2.0) == (end, result)


def test_an_event_enters_a_level_from_above_and_the_next_waits_for_its_end():
    """Bar 1 enters, and bar 3 bounces. Bar 4 enters again after the first event ends: a second event."""
    values = [100, 96, 96.5, 97.5, 96, 98, *([96.0] * HORIZON)]
    b = closes(*values, low=94.5)
    b[4] = b[4]._replace(low=94.5)
    b[2] = b[2]._replace(low=94.5)  # inside the first event: no new event
    found = zone_test.events(b, [Snapshot(0, 2.0, [LEVEL])])
    assert found == [Event(True, "bounce"), Event(True, "bounce")]
    assert zone_test.events(b[: HORIZON - 1], [Snapshot(0, 2.0, [LEVEL])]) == []  # no room for an outcome


def test_a_bar_that_opens_below_the_level_is_not_an_entry_from_above():
    b = closes(94, 94, *([96.0] * HORIZON), low=93)
    assert zone_test.events(b, [Snapshot(0, 2.0, [LEVEL])]) == []


def test_a_snapshot_uses_only_the_bars_up_to_its_index():
    b = series(*SUPPORT, 95, 120)
    t = len(path(*SUPPORT)) - 1
    early = zone_test.snapshots(b, t)
    assert early[0] == zone_test.snapshots(b[: t + 1], t)[0]
    assert early[0].levels and all(lv.top < b[t].close for lv in early[0].levels)
    assert [s.index for s in early] == list(range(t, len(b), zone_test.STEP))


def test_random_levels_keep_the_width_and_take_a_distance_from_the_pool():
    b = bars([100.0] * 3)
    snaps = [Snapshot(2, 1.0, [Level(80.0, 82.0, True), Level(60.0, 61.0, False)])]
    assert zone_test.distances(b, snaps) == pytest.approx([0.18, 0.39])
    moved = zone_test.random_snapshots(b, snaps, [0.1, 0.3], random.Random(3))[0]
    assert {round(lv.top) for lv in moved.levels} <= {90, 70}
    assert sorted(round(lv.top - lv.bottom, 6) for lv in moved.levels) == [1.0, 2.0]
    assert moved.levels == sorted(moved.levels, key=lambda lv: lv.top, reverse=True)
    assert (moved.index, moved.atr) == (2, 1.0)


def test_shuffled_bars_keep_the_returns_the_bar_shapes_and_the_days():
    b = series(*SUPPORT)
    fake = zone_test.shuffled(b, random.Random(5))
    assert [x.day for x in fake] == [x.day for x in b] and fake[0] == b[0]

    def steps(xs: list[Bar]) -> Counter:
        return Counter(
            (round(math.log(y.close / x.close), 9), round(y.high / y.close, 9)) for x, y in itertools.pairwise(xs)
        )

    assert steps(fake) == steps(b) and fake != b


def test_the_report_gives_the_rates_and_a_blank_rate_for_no_events():
    real = [Event(True, "bounce"), Event(False, "break")]
    randoms = [[Event(True, "bounce")], [Event(False, "neither")]]
    lines = zone_test.report(real, randoms, [[Event(True, "bounce")]])
    assert "| Real zones | 2 | 50.0% | 50.0% | 0.0% |" in lines
    assert "| Random levels, mean of 2 sets | 1 | 50.0% | 0.0% | 50.0% |" in lines
    assert "- Real less random: +0.0 points." in lines
    assert "- Random sets with a bounce rate at or above the real rate: 1 of 2." in lines
    assert "| Real zones, 2 touches | 1 | 0.0% | 100.0% | 0.0% |" in lines
    assert "- Real bounce rate nan% (standard error nan%)." in zone_test.report([], randoms, randoms)


def test_main_runs_the_stocks_that_load_and_skips_the_others(monkeypatch, capsys):
    long = bars(path(*([100, 80, 95, 82] * 60)))
    assert len(long) > WINDOW + HORIZON

    class History:
        def __init__(self, b: list[Bar]):
            self.bars = b

    def load(ticker: str) -> History:
        if ticker == "BAD":
            raise DataError("BAD: no prices")
        return History(long if ticker == "OK" else long[: WINDOW + HORIZON])

    monkeypatch.setattr(zone_test, "load_prices", load)
    assert zone_test.main(["OK", "BAD", "SHORT", "--random", "2", "--shuffles", "1", "--years", "30"]) == 0
    out = capsys.readouterr()
    assert out.out.startswith("Stocks: 1 (OK).") and "| Real zones |" in out.out
    assert "BAD: skipped. BAD: no prices" in out.err and "SHORT: skipped." in out.err
