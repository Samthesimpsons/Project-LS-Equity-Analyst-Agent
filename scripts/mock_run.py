"""A mock run for the report preview: made-up stocks from the Mastercard fixtures that show each action and card."""

import itertools
import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from lsea.analysis import analyze
from lsea.contract import AnalystInputs, Fundamentals
from lsea.data.edgar import NewFiler, parse_companyfacts
from lsea.data.fred import Series
from lsea.data.fundamentals import new_listing_fundamentals
from lsea.data.prices import Bar, PriceHistory
from lsea.levels import plan_levels
from lsea.peers import PeerRow, compare, peer_row
from lsea.quality import assess, assess_new_filer
from lsea.regime import regime

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
TODAY = date(2026, 11, 29)
LAST_RUN = date(2026, 11, 28)
BASE = [600.0, 505.0, 590.0, 545.0, 595.0, 504.0, 600.0, 573.85]
ADD_CLOSE = 500.0
TRADE_CLOSE = 512.0


@dataclass
class Mock:
    """One mock stock. points: the turning points of the price path. The last point is the close.

    cost: set for a holding, None for an added stock. inputs, fund: changes to the Mastercard files.
    refused: the error of `lsea fundamentals`. The stock is then not analyzed. peers: write peers.json with PEERS.
    listed: a new listing without 10-K or 10-Q facts. Its files come from the new-listing code, not from Mastercard.
    """

    ticker: str
    name: str
    points: list[float] = field(default_factory=lambda: list(BASE))
    cost: float | None = None
    inputs: dict = field(default_factory=dict)
    fund: dict = field(default_factory=dict)
    verdict: str = "thesis_at_risk"
    refused: str = ""
    listed: bool = False
    peers: bool = False


OUTSIDE = {
    "business_type": "outside_method",
    "primary_method": None,
    "discount_rate": None,
    "method_reason": "Mock. No method fits, so the stock is stop-managed.",
}
CYCLICAL = {
    "business_type": "cyclical",
    "primary_method": "Normalized P/E",
    "discount_rate": None,
    "method_reason": "Mock. Profits follow a cycle, so the value uses mid-cycle earnings.",
}
CYCLE = {
    "margin_history": [0.30, 0.42, 0.36, 0.45, 0.38, 0.40, 0.47, 0.35, 0.44, 0.48],
    "pe_history": [18, 30, 22, 35, -1, 25, 20, 28, 24, 26],
    "sales_per_share": 60.0,
}
PEER_COLUMNS = (
    "ticker",
    "name",
    "ev_to_ebitda",
    "pe",
    "eps_growth",
    "revenue_growth",
    "operating_margin",
    "roic",
    "fcf_yield",
)
PEERS = [
    PeerRow.model_validate(dict(zip(PEER_COLUMNS, row, strict=True)))
    for row in [
        ("VISA", "Mock Visa Peer", 24.1, 29.5, 0.13, 0.11, 0.67, 0.31, 0.033),
        ("AMEX", "Mock Card Peer", 14.2, 19.8, 0.09, 0.08, 0.21, 0.19, 0.061),
        ("PYPL", "Mock Wallet Peer", 9.6, 14.1, 0.05, 0.07, 0.17, 0.22, 0.072),
        ("FISV", "Mock Processor Peer", 11.3, 16.9, 0.07, 0.06, 0.29, 0.12, 0.058),
    ]
] + [PeerRow(ticker="ADYN", error="ADYN: FY2025 forms ['20-F']. Version 1 analyzes only 10-K filers.")]
HOLD_SIZE = {"revenue": 32000.0, "operating_income": 19000.0, "d_and_a": 1000.0}
HOLD_EPS = {"pe": 31.2, "eps_growth": 0.15}  # the fixture has no EPS: the peer row gets made-up values

CURRENT = [
    Mock(
        "HOLD",
        "Mock Hold Corp",
        cost=500.0,
        inputs={"variant_view": "Payment volume grows 23.4% a year, a number with no source."},
        fund=HOLD_SIZE,
        peers=True,
    ),
    Mock("VEXT", "Mock Value Exit Inc.", [p * 1.3 for p in BASE], cost=420.0),
    Mock("BRKN", "Mock Broken Thesis Co.", cost=560.0, verdict="thesis_broken"),
    Mock("MOAT", "Mock Moat Loss Inc.", cost=530.0, inputs={"moat": "narrow"}),
    Mock("ADDZ", "Mock Add Zone Corp", BASE[:-1] + [ADD_CLOSE], cost=480.0),
    Mock("TRDE", "Mock Outside Method Ltd.", BASE[:-1] + [TRADE_CLOSE], cost=400.0, inputs=OUTSIDE),
    Mock("CYCL", "Mock Cyclical Steel Inc.", cost=450.0, inputs=CYCLICAL, fund=CYCLE),
    Mock("FALL", "Mock Falling Price Inc.", BASE[:-1] + [470.0], cost=640.0, inputs=OUTSIDE),
    Mock("NOPE", "", cost=90.0, refused="NOPE: FY2025 forms ['20-F']. Version 1 analyzes only 10-K filers."),
    Mock("WAIT", "Mock Watchlist Co."),
    Mock("ADDN", "Mock New Idea Corp", BASE[:-1] + [ADD_CLOSE]),
    Mock(
        "NEWF",
        "Mock New Listing Corp",
        [520.0, 560.0, 540.0],
        inputs=OUTSIDE | {"method_reason": "Mock. A new listing without a 10-K, so no method fits.", "moat": "none"},
        listed=True,
    ),
]
PREVIOUS = [
    Mock("HOLD", "Mock Hold Corp", cost=500.0, inputs={"variant_view": CURRENT[0].inputs["variant_view"]}),
    Mock("VEXT", "Mock Value Exit Inc.", [p * 1.1 for p in BASE], cost=420.0),
    Mock("BRKN", "Mock Broken Thesis Co.", cost=560.0),
    Mock("MOAT", "Mock Moat Loss Inc.", cost=530.0),
    Mock("ADDZ", "Mock Add Zone Corp", cost=480.0),
    Mock("TRDE", "Mock Outside Method Ltd.", cost=400.0, inputs=OUTSIDE),
]


def bars(points: list[float], end: date) -> list[Bar]:
    """Weekday bars up to end: straight lines between the points, 30 bars per line, ±1% daily range."""
    mids = [points[0]]
    for a, b in itertools.pairwise(points):
        mids += [a + (b - a) * k / 30 for k in range(1, 31)]
    days, d = [], end
    while len(days) < len(mids):
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return [Bar(day, m, m * 1.01, m * 0.99, m, 1000.0) for day, m in zip(reversed(days), mids)]


def _position(i: int, symbol: str, kind: str, price: float, cost: float) -> dict:
    return {
        "contract_id": i,
        "symbol": symbol,
        "kind": kind,
        "quantity": 10,
        "currency": "USD",
        "market_price": price,
        "market_value": price * 10,
        "average_price": cost,
        "unrealized_pnl": (price - cost) * 10,
    }


def build_run(root: Path, day: date, mocks: list[Mock]) -> Path:
    """Write runs/data/<day>/ under root: holdings.json (the mocks with a cost, plus one ETF) and one folder per mock."""
    run = root / "data" / day.isoformat()
    run.mkdir(parents=True)
    fund = Fundamentals.model_validate_json((FIXTURES / "ma_fundamentals.json").read_text())
    base_inputs = json.loads((FIXTURES / "ma_inputs.json").read_text())
    history = parse_companyfacts(
        json.loads((FIXTURES / "companyfacts_ma.json").read_text()), "MA", "https://data.sec.gov/test", day
    )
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
        q = quality.model_copy(update={"ticker": m.ticker, "name": m.name})
        if m.listed:
            filer = NewFiler(
                ticker=m.ticker,
                cik=0,
                name=m.name,
                currency=None,
                url="https://data.sec.gov/test",
                accessed=day,
                quarter={},
            )
            prices = PriceHistory(
                symbol=m.ticker,
                currency="USD",
                url="https://finance.yahoo.com/test",
                accessed=day,
                closes=[(x.day, x.close) for x in b],
                splits=[],
                bars=b,
            )
            f, q = new_listing_fundamentals(filer, prices), assess_new_filer(filer)
        inputs = AnalystInputs.model_validate(base_inputs | {"ticker": m.ticker} | m.inputs)
        analysis = analyze(f, inputs)
        levels = plan_levels(
            m.ticker, b, b[-1].day, analysis=analysis, history=None if m.listed else history, cost=m.cost
        )
        bear = {
            "ticker": m.ticker,
            "as_of": day.isoformat(),
            "verdict": m.verdict,
            "summary": ["Mock red team.", "The price already implies strong growth."],
            "points": [
                {
                    "claim": "The implied growth leaves little room for error.",
                    "evidence": ["The price implies more growth than the history.", "One weak year cuts the value."],
                    "severity": "high",
                },
                {"claim": "Regulation can cut interchange fees.", "severity": "medium"},
                {"claim": "Stablecoins can take payment volume.", "severity": "low"},
            ],
        }
        (folder / "fundamentals.json").write_text(f.model_dump_json())
        (folder / "quality.json").write_text(q.model_dump_json())
        (folder / "inputs.json").write_text(inputs.model_dump_json())
        (folder / "analysis.json").write_text(analysis.model_dump_json())
        (folder / "levels.json").write_text(levels.model_dump_json())
        (folder / "bear.json").write_text(json.dumps(bear))
        if m.peers:
            stock = peer_row(f, q).model_copy(update=HOLD_EPS)
            (folder / "peers.json").write_text(compare([stock, *PEERS]).model_dump_json())
    snap = {
        "as_of": f"{day.isoformat()}T09:00:00+08:00",
        "base_currency": "USD",
        "net_liquidation": sum(p["market_value"] for p in positions),
        "total_cash": 0.0,
        "gross_position_value": sum(p["market_value"] for p in positions),
        "fx_to_base": {},
        "positions": positions,
    }
    (run / "holdings.json").write_text(json.dumps(snap))
    (run / "regime.json").write_text(mock_regime(day).model_dump_json())
    return run


def mock_regime(day: date):
    """A rate hike 30 days before day, and a balance sheet that is flat over 13 weeks: quadrant Q2 or Q4."""
    rates = [(day - timedelta(days=i), 3.64 if i > 30 else 3.89) for i in range(60, 0, -1)]
    balance = [(day - timedelta(weeks=i), 6740000.0 + 100 * (20 - i)) for i in range(20, 0, -1)]
    fred = "https://fred.stlouisfed.org/series/"
    return regime(
        Series(series="DFF", url=fred + "DFF", accessed=day, values=rates),
        Series(series="WALCL", url=fred + "WALCL", accessed=day, values=balance),
    )


def build(root: Path) -> tuple[Path, Path]:
    """The mock run of TODAY and the mock run before it, under root."""
    return build_run(root, TODAY, CURRENT), build_run(root, LAST_RUN, PREVIOUS)
