"""A mock run for the report preview: made-up stocks that show each action and each card state.

The engine computes every file from the Mastercard test fixtures (tests/fixtures/), as in tests/test_report.py.
Only the tickers, names, prices, costs, and some analyst fields change. No real holding goes in.
"""

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from lsea.analysis import analyze
from lsea.contract import AnalystInputs, Fundamentals
from lsea.data.edgar import parse_companyfacts
from lsea.data.prices import Bar
from lsea.levels import plan_levels
from lsea.quality import assess

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
TODAY = date(2026, 11, 29)
LAST_RUN = date(2026, 11, 28)
BASE = [600.0, 505.0, 590.0, 545.0, 595.0, 504.0, 600.0, 573.85]  # swing lows near 505 and 545
ADD_CLOSE = 500.0  # inside the add zone 496.11–502.80
TRADE_CLOSE = 512.0  # 1.7 × ATR above the stop: a trade with a new entry


@dataclass
class Mock:
    """One mock stock. points: the turning points of the price path; the last point is the close."""

    ticker: str
    name: str
    points: list[float] = field(default_factory=lambda: list(BASE))
    cost: float | None = None  # a holding when set, else an added stock
    inputs: dict = field(default_factory=dict)  # changes to the Mastercard inputs
    fund: dict = field(default_factory=dict)  # changes to the Mastercard fundamentals
    verdict: str = "thesis_at_risk"
    refused: str = ""  # the stock is not analyzed: the error of `lsea fundamentals`


OUTSIDE = {"business_type": "outside_method", "primary_method": None, "discount_rate": None,
           "method_reason": "Mock. No method fits, so the stock is stop-managed."}
CYCLICAL = {"business_type": "cyclical", "primary_method": "Normalized P/E", "discount_rate": None,
            "method_reason": "Mock. Profits follow a cycle, so the value uses mid-cycle earnings."}
# 10 years of a cycle: median margin 41%, median positive P/E 25. Value 0.41 x 60 x 25 = 615.
CYCLE = {"margin_history": [0.30, 0.42, 0.36, 0.45, 0.38, 0.40, 0.47, 0.35, 0.44, 0.48],
         "pe_history": [18, 30, 22, 35, -1, 25, 20, 28, 24, 26], "sales_per_share": 60.0}

CURRENT = [
    Mock("HOLD", "Mock Hold Corp", cost=500.0,
         inputs={"variant_view": "Payment volume grows 23.4% a year, a number with no source."}),
    Mock("VEXT", "Mock Value Exit Inc.", [p * 1.3 for p in BASE], cost=420.0),
    Mock("BRKN", "Mock Broken Thesis Co.", cost=560.0, verdict="thesis_broken"),
    Mock("MOAT", "Mock Moat Loss Inc.", cost=530.0, inputs={"moat": "narrow"}),  # wide in the last run
    Mock("ADDZ", "Mock Add Zone Corp", BASE[:-1] + [ADD_CLOSE], cost=480.0),
    Mock("TRDE", "Mock Outside Method Ltd.", BASE[:-1] + [TRADE_CLOSE], cost=400.0, inputs=OUTSIDE),
    Mock("CYCL", "Mock Cyclical Steel Inc.", cost=450.0, inputs=CYCLICAL, fund=CYCLE),
    Mock("FALL", "Mock Falling Price Inc.", BASE[:-1] + [470.0], cost=640.0, inputs=OUTSIDE),
    Mock("NOPE", "", cost=90.0, refused="NOPE: FY2025 forms ['20-F']. v1 analyzes only 10-K filers."),
    Mock("WAIT", "Mock Watchlist Co."),
    Mock("ADDN", "Mock New Idea Corp", BASE[:-1] + [ADD_CLOSE]),
    Mock("NEWF", "", refused="NEWF: no 10-K facts in SEC companyfacts for Mock Spin-Off Corp (CIK 0000000000). "
                             "A new filer, for example after a spin-off or a holding-company change, has no annual "
                             "history yet."),
]
PREVIOUS = [
    Mock("HOLD", "Mock Hold Corp", cost=500.0, inputs={"variant_view": CURRENT[0].inputs["variant_view"]}),
    Mock("VEXT", "Mock Value Exit Inc.", [p * 1.1 for p in BASE], cost=420.0),
    Mock("BRKN", "Mock Broken Thesis Co.", cost=560.0),
    Mock("MOAT", "Mock Moat Loss Inc.", cost=530.0),
    Mock("ADDZ", "Mock Add Zone Corp", cost=480.0),
    Mock("TRDE", "Mock Outside Method Ltd.", cost=400.0, inputs=OUTSIDE),
    Mock("GONE", "Mock Sold Corp", cost=100.0),
]


def bars(points: list[float], end: date) -> list[Bar]:
    """Weekday bars on straight lines between the points, 30 bars per line, with a ±1% daily range.

    The last bar is on or before end.
    """
    mids = [points[0]]
    for a, b in zip(points, points[1:]):
        mids += [a + (b - a) * k / 30 for k in range(1, 31)]
    days, d = [], end
    while len(days) < len(mids):
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return [Bar(day, m, m * 1.01, m * 0.99, m, 1000.0) for day, m in zip(reversed(days), mids)]


def _position(i: int, symbol: str, kind: str, price: float, cost: float) -> dict:
    return {"contract_id": i, "symbol": symbol, "kind": kind, "quantity": 10, "currency": "USD",
            "market_price": price, "market_value": price * 10, "average_price": cost,
            "unrealized_pnl": (price - cost) * 10}


def build_run(root: Path, day: date, mocks: list[Mock]) -> Path:
    """Write runs/<day>/ under root: holdings.json (the mocks with a cost, plus one ETF) and one folder per mock."""
    run = root / day.isoformat()
    run.mkdir(parents=True)
    fund = Fundamentals.model_validate_json((FIXTURES / "ma_fundamentals.json").read_text())
    base_inputs = json.loads((FIXTURES / "ma_inputs.json").read_text())
    history = parse_companyfacts(json.loads((FIXTURES / "companyfacts_ma.json").read_text()), "MA",
                                 "https://data.sec.gov/test", day)
    quality = assess(history)
    positions = [_position(0, "QQQM", "index_etf", 200.0, 150.0)]
    for m in mocks:
        b = bars(m.points, day - timedelta(days=2))
        close = b[-1].close
        if m.cost is not None:
            positions.append(_position(len(positions), m.ticker, "us_stock", close, m.cost))
        folder = run / m.ticker
        folder.mkdir()
        if m.refused:
            (folder / "refused.txt").write_text(m.refused)
            continue
        f = fund.model_copy(update={"ticker": m.ticker, "price": close} | m.fund)
        inputs = AnalystInputs.model_validate(base_inputs | {"ticker": m.ticker} | m.inputs)
        analysis = analyze(f, inputs)
        levels = plan_levels(m.ticker, b, b[-1].day, analysis=analysis, history=history, cost=m.cost)
        bear = {"ticker": m.ticker, "as_of": day.isoformat(), "verdict": m.verdict,
                "summary": "Mock red team. The price already implies strong growth.",
                "points": [{"claim": "The implied growth leaves little room for error.", "severity": "high"},
                           {"claim": "Regulation can cut interchange fees.", "severity": "medium"},
                           {"claim": "Stablecoins can take payment volume.", "severity": "low"}]}
        (folder / "fundamentals.json").write_text(f.model_dump_json())
        (folder / "quality.json").write_text(quality.model_copy(update={"ticker": m.ticker, "name": m.name})
                                             .model_dump_json())
        (folder / "inputs.json").write_text(inputs.model_dump_json())
        (folder / "analysis.json").write_text(analysis.model_dump_json())
        (folder / "levels.json").write_text(levels.model_dump_json())
        (folder / "bear.json").write_text(json.dumps(bear))
    snap = {"as_of": f"{day.isoformat()}T09:00:00+08:00", "base_currency": "USD",
            "net_liquidation": sum(p["market_value"] for p in positions), "total_cash": 0.0,
            "gross_position_value": sum(p["market_value"] for p in positions), "fx_to_base": {},
            "positions": positions}
    (run / "holdings.json").write_text(json.dumps(snap))
    return run


def build(root: Path) -> tuple[Path, Path]:
    """The mock run of TODAY and the mock run before it, under root."""
    return build_run(root, TODAY, CURRENT), build_run(root, LAST_RUN, PREVIOUS)
