"""Walk-forward test of the support zones of lsea.levels against random levels and shuffled returns.

The method follows worklog/research/support-levels-for-stock-entries.md:197.
- The zones of a day come only from the bars up to that day. They are computed again each STEP bars.
- An event is a bar whose low enters an intact zone from above: the close before it is above the zone top.
  One event at a time per stock: a new event starts only after the last one ends.
- A bounce is a close at or above top + UP_ATR x ATR within HORIZON bars, before a close below bottom - DOWN_ATR x ATR.
  That close is a break. Without either close in HORIZON bars, the event has neither.
- Random levels: the same zones, each moved to a random distance below the close. The distances come from the
  real zones of the same stock, so the random levels are as far from the price as the real ones (Osler 2000).
- Shuffled returns: the same stock with its daily bars in random order, so the price has no memory.
"""

import argparse
import itertools
import math
import random
import statistics
import sys
from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from lsea.data.cache import DataError
from lsea.data.prices import Bar, load_prices
from lsea.levels import LOOKBACK, Strength, _atr, _zones

HORIZON = 20
UP_ATR = 1.0
DOWN_ATR = 0.5
STEP = 5
WINDOW = 2 * LOOKBACK  # enough bars for the pivots of LOOKBACK bars and a settled ATR
TICKERS = (
    "AAPL", "MSFT", "GOOG", "AMZN", "META", "NVDA", "INTC", "CSCO", "ORCL", "IBM",
    "JPM", "BAC", "WFC", "V", "MA", "JNJ", "PFE", "UNH", "MRK", "PG",
    "KO", "PEP", "WMT", "HD", "NKE", "XOM", "CVX", "CAT", "BA", "MMM",
    "DIS", "T", "VZ", "MCD", "GE",
)  # fmt: skip


class Level(NamedTuple):
    bottom: float
    top: float
    significant: bool


class Snapshot(NamedTuple):
    """The intact zones below the close at bar index, highest first, and the ATR at that bar."""

    index: int
    atr: float
    levels: list[Level]


class Event(NamedTuple):
    significant: bool
    result: str  # "bounce", "break", or "neither"


def snapshots(bars: Sequence[Bar], start: int) -> list[Snapshot]:
    """The zones each STEP bars from start. Each snapshot uses only the bars up to its index."""
    out = []
    for t in range(start, len(bars), STEP):
        window = list(bars[max(0, t - WINDOW + 1) : t + 1])
        atr = _atr(window)
        close = bars[t].close
        levels = [
            Level(z.bottom, z.top, z.strength is Strength.SIGNIFICANT)
            for z in _zones(window, atr)
            if z.broken_on is None and z.top < close
        ]
        out.append(Snapshot(t, atr, levels))
    return out


def outcome(bars: Sequence[Bar], j: int, level: Level, atr: float) -> tuple[int, str]:
    """The index of the close that ends the event that starts at bar j, and its result."""
    last = min(j + HORIZON, len(bars)) - 1
    for k in range(j, last + 1):
        if bars[k].close >= level.top + UP_ATR * atr:
            return k, "bounce"
        if bars[k].close < level.bottom - DOWN_ATR * atr:
            return k, "break"
    return last, "neither"


def events(bars: Sequence[Bar], snaps: list[Snapshot]) -> list[Event]:
    """The events of the levels of each snapshot in the STEP bars after it. An event needs HORIZON bars after it."""
    found, busy = [], -1
    for s in snaps:
        for j in range(s.index + 1, min(s.index + 1 + STEP, len(bars) - HORIZON + 1)):
            if j <= busy:
                continue
            level = next((lv for lv in s.levels if bars[j - 1].close > lv.top >= bars[j].low), None)
            if level is not None:
                busy, result = outcome(bars, j, level, s.atr)
                found.append(Event(level.significant, result))
    return found


def distances(bars: Sequence[Bar], snaps: list[Snapshot]) -> list[float]:
    """The distance of each real zone top below the close, as a share of the close."""
    return [1 - lv.top / bars[s.index].close for s in snaps for lv in s.levels]


def random_snapshots(
    bars: Sequence[Bar], snaps: list[Snapshot], pool: list[float], rng: random.Random
) -> list[Snapshot]:
    """The snapshots with each zone moved to a random distance from pool below the close. The width stays."""
    out = []
    for s in snaps:
        close = bars[s.index].close
        levels = []
        for lv in s.levels:
            top = close * (1 - rng.choice(pool))
            levels.append(Level(top - (lv.top - lv.bottom), top, lv.significant))
        out.append(Snapshot(s.index, s.atr, sorted(levels, key=lambda lv: lv.top, reverse=True)))
    return out


def shuffled(bars: Sequence[Bar], rng: random.Random) -> list[Bar]:
    """The bars in random order: each bar keeps its close-to-close return and its open, high, and low ÷ close."""
    steps = [
        (math.log(b.close / a.close), b.open / b.close, b.high / b.close, b.low / b.close)
        for a, b in itertools.pairwise(bars)
    ]
    rng.shuffle(steps)
    out, close = [bars[0]], bars[0].close
    for b, (r, o, h, lo) in zip(bars[1:], steps, strict=True):
        close *= math.exp(r)
        out.append(Bar(b.day, close * o, close * h, close * lo, close, b.volume))
    return out


def share(found: list[Event], result: str) -> float:
    return sum(e.result == result for e in found) / len(found) if found else math.nan


def row(name: str, sets: list[list[Event]]) -> str:
    """A table row with the mean over the sets of the event count and of each result share."""
    count = statistics.fmean(len(s) for s in sets)
    shares = [statistics.fmean(share(s, r) for s in sets) for r in ("bounce", "break", "neither")]
    return f"| {name} | {count:,.0f} | " + " | ".join(f"{v:.1%}" for v in shares) + " |"


def report(real: list[Event], randoms: list[list[Event]], shuffles: list[list[Event]]) -> list[str]:
    head = ["| Levels | Events | Bounce | Break | Neither |", "|---|---|---|---|---|"]
    lines = [
        *head,
        row("Real zones", [real]),
        row(f"Random levels, mean of {len(randoms)} sets", randoms),
        row(f"Shuffled returns, mean of {len(shuffles)} series", shuffles),
    ]
    rate = share(real, "bounce")
    random_rates = [share(s, "bounce") for s in randoms]
    error = math.sqrt(rate * (1 - rate) / len(real)) if real else math.nan
    lines += [
        "",
        f"- Real bounce rate {rate:.1%} (standard error {error:.1%}).",
        f"- Real less random: {100 * (rate - statistics.fmean(random_rates)):+.1f} points.",
        f"- Random sets with a bounce rate at or above the real rate: {sum(r >= rate for r in random_rates)} of "
        + f"{len(random_rates)}.",
        "",
        *head,
    ]
    for significant, name in ((True, "3 or more touches"), (False, "2 touches")):
        lines += [
            row(f"Real zones, {name}", [[e for e in real if e.significant is significant]]),
            row(f"Random levels, {name}", [[e for e in s if e.significant is significant] for s in randoms]),
        ]
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Test the support zones against random levels and shuffled returns.")
    parser.add_argument("tickers", nargs="*", default=list(TICKERS))
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument("--random", type=int, default=20, help="random level sets")
    parser.add_argument("--shuffles", type=int, default=5, help="shuffled return series per stock")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)
    start_day = date.today() - timedelta(days=round(365.25 * args.years))
    real: list[Event] = []
    randoms: list[list[Event]] = [[] for _ in range(args.random)]
    shuffles: list[list[Event]] = [[] for _ in range(args.shuffles)]
    used = []
    for ticker in args.tickers:
        try:
            bars = load_prices(ticker).bars
        except DataError as e:
            print(f"{ticker}: skipped. {e}", file=sys.stderr)
            continue
        start = max(next((i for i, b in enumerate(bars) if b.day >= start_day), len(bars)), WINDOW)
        if len(bars) - start <= HORIZON:
            print(f"{ticker}: skipped. It has too few bars after the start.", file=sys.stderr)
            continue
        used.append(ticker)
        snaps = snapshots(bars, start)
        real += events(bars, snaps)
        pool = distances(bars, snaps) or [0.0]
        for found in randoms:
            found += events(bars, random_snapshots(bars, snaps, pool, rng))
        for found in shuffles:
            fake = shuffled(bars, rng)
            found += events(fake, snapshots(fake, start))
    print(f"Stocks: {len(used)} ({', '.join(used)}). Start: {start_day}. Seed: {args.seed}.\n")
    print("\n".join(report(real, randoms, shuffles)))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
