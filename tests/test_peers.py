"""Tests for lsea.peers, the peer step of lsea.pipeline, and the lsea peers command. The companies are made up."""

import json
from datetime import date
from pathlib import Path

import pytest
from test_report import make_run

from lsea import cli, pipeline
from lsea.cli import main
from lsea.contract import Fundamentals
from lsea.data.cache import DataError
from lsea.data.edgar import parse_companyfacts
from lsea.peers import MAX_PEERS, PeerRow, compare, peer_row
from lsea.provenance import check
from lsea.quality import QualityReport, assess
from lsea.report import load_run, render

FIXTURES = Path(__file__).parent / "fixtures"
MA_QUALITY = assess(
    parse_companyfacts(
        json.loads((FIXTURES / "companyfacts_ma.json").read_text()),
        "MA",
        "https://data.sec.gov/test",
        date(2026, 11, 29),
    )
)
FUND = {
    "ticker": "MA",
    "as_of": "2026-11-29",
    "price": 500.0,
    "shares": 900.0,
    "debt": 20000.0,
    "cash": 10000.0,
    "preferred_stock": 1000.0,
    "fcf": 9000.0,
    "revenue": 30000.0,
    "operating_income": 18000.0,
    "d_and_a": 2000.0,
    "eps_without_nri": 16.0,
    "eps_growth": 0.12,
    "sources": [{"claim": "Test fixture", "url": "https://example.com/test", "accessed": "2026-11-29"}],
}


def fund(**changes) -> Fundamentals:
    return Fundamentals.model_validate(FUND | changes)


def test_a_peer_row_builds_ev_ebitda_and_the_multiples_from_the_engine_values():
    row = peer_row(fund(), MA_QUALITY)
    cap = 500.0 * 900.0
    assert (row.ticker, row.name, row.market_cap) == ("MA", MA_QUALITY.name, cap)
    assert row.ev == cap + 20000 + 1000 - 10000 and row.ebitda == 20000
    assert row.ev_to_ebitda == pytest.approx((cap + 11000) / 20000)
    assert (row.pe, row.eps_growth) == (500.0 / 16.0, 0.12)
    assert row.operating_margin == pytest.approx(0.6) and row.fcf_yield == pytest.approx(9000 / cap)
    assert row.revenue_growth == MA_QUALITY.ranks["growth"].measures["revenue"].value
    assert row.roic == MA_QUALITY.returns["roic"].value


def test_a_peer_row_leaves_out_what_the_data_cannot_give():
    """No shares: no market cap, EV, or yield. A loss: no P/E. A new listing has no growth and no ROIC."""
    new = MA_QUALITY.model_copy(
        update={"returns": {}, "ranks": {n: r.model_copy(update={"measures": {}}) for n, r in MA_QUALITY.ranks.items()}}
    )
    row = peer_row(fund(shares=None, eps_without_nri=-1.0, d_and_a=None), new)
    assert (row.market_cap, row.ev, row.fcf_yield, row.pe, row.ebitda, row.ev_to_ebitda) == (None,) * 6
    assert (row.revenue_growth, row.roic) == (None, None)


def line_rows(pes: list[float], growths: list[float | None]) -> list[PeerRow]:
    return [PeerRow(ticker=f"T{i}", pe=pe, eps_growth=g) for i, (pe, g) in enumerate(zip(pes, growths, strict=True))]


def test_medians_and_premiums_use_the_peers_without_the_stock_and_without_a_refused_peer():
    rows = [
        PeerRow(ticker="S", ev_to_ebitda=30.0, pe=40.0, revenue_growth=0.05),
        PeerRow(ticker="A", ev_to_ebitda=10.0, pe=20.0),
        PeerRow(ticker="B", ev_to_ebitda=20.0, pe=30.0, roic=0.2),
        PeerRow(ticker="X", ev_to_ebitda=999.0, error="X: FY2025 forms ['20-F']."),
    ]
    table = compare(rows)
    assert (table.medians["ev_to_ebitda"], table.medians["pe"], table.medians["roic"]) == (15.0, 25.0, 0.2)
    assert table.medians["fcf_yield"] is None
    assert table.premiums == {"ev_to_ebitda": pytest.approx(1.0), "pe": pytest.approx(0.6)}
    assert "Revenue grows 5.0% a year, below 10%. Then the trailing EV/EBITDA against the peers is the right test." in (
        table.notes
    )
    assert "X: FY2025 forms ['20-F']. The table leaves out this peer." in table.notes
    assert "P/E against growth: 3 companies with both values; the line needs 5." not in table.notes


@pytest.mark.parametrize(("growth", "says"), [(0.15, "at or above 10%"), (None, None)])
def test_the_growth_note_follows_the_revenue_growth_of_the_stock(growth, says):
    notes = compare([PeerRow(ticker="S", revenue_growth=growth), PeerRow(ticker="A")]).notes
    found = [n for n in notes if n.startswith("Revenue grows")]
    assert (says in found[0]) if says else found == []


def test_a_straight_line_of_pe_against_growth_is_trusted_and_places_the_stock():
    """P/E = 10 + 100 x growth for the peers. The stock grows 10%, so the line gives 20. It trades at 30: +50%."""
    rows = line_rows([30.0, 15.0, 20.0, 25.0, 30.0, 35.0], [0.10, 0.05, 0.10, 0.15, 0.20, 0.25])
    table = compare(rows)
    r = table.regression
    assert r.points == 6 and r.trusted is False  # the stock is off the line, so R2 < 0.8
    clean = compare(line_rows([20.0, 15.0, 25.0, 30.0, 35.0], [0.10, 0.05, 0.15, 0.20, 0.25]))
    assert clean.regression.r2 == pytest.approx(1.0) and clean.regression.trusted
    assert (clean.regression.intercept, clean.regression.slope) == pytest.approx((10.0, 100.0))
    assert clean.regression.fitted_pe == pytest.approx(20.0)
    assert "P/E against growth: R2 is 1.00, so growth explains the P/E in this group." in clean.notes
    assert "At its growth, the line gives a P/E of 20.0. The stock trades at 20.0, +0% against the line." in clean.notes
    assert any("R2 is" in n and "below 0.8" in n for n in table.notes)


def test_a_trusted_line_without_the_stock_growth_gives_no_place_for_the_stock():
    rows = [PeerRow(ticker="S", pe=20.0), *line_rows([15.0, 20.0, 25.0, 30.0, 35.0], [0.05, 0.10, 0.15, 0.20, 0.25])]
    table = compare(rows)
    assert table.regression.trusted and table.regression.fitted_pe is None
    assert not any(n.startswith("At its growth") for n in table.notes)


@pytest.mark.parametrize(
    ("pes", "growths", "note"),
    [
        ([20.0] * 4, [0.1, 0.2, 0.3, 0.4], "4 companies with both values; the line needs 5."),
        ([20.0] * 5, [0.1, 0.2, 0.3, 0.4, 0.5], "the values do not vary"),
        ([10.0, 20.0, 30.0, 40.0, 50.0], [0.1] * 5, "the values do not vary"),
    ],
)
def test_no_line_without_5_companies_or_without_spread(pes, growths, note):
    table = compare(line_rows(pes, growths))
    assert table.regression is None and any(note in n for n in table.notes)


def test_the_pipeline_keeps_a_peer_that_does_not_load_as_a_row_with_the_error(monkeypatch):
    def load(ticker: str, refresh: bool = False) -> Fundamentals:
        if ticker == "TSM":
            raise DataError("TSM: FY2024 forms ['20-F'].")
        return fund(ticker=ticker)

    monkeypatch.setattr(pipeline, "load_fundamentals", load)
    monkeypatch.setattr(pipeline, "quality_report", lambda t, refresh=False: MA_QUALITY)
    table = pipeline.peer_table("MA", ["V", "TSM"])
    assert [(r.ticker, r.error) for r in table.rows] == [("MA", ""), ("V", ""), ("TSM", "TSM: FY2024 forms ['20-F'].")]
    monkeypatch.setattr(pipeline, "load_fundamentals", lambda t, refresh=False: load("TSM"))
    with pytest.raises(DataError):
        pipeline.peer_table("TSM", ["V"])


@pytest.mark.parametrize("peers", [["V", "V"], ["MA"], [f"P{i}" for i in range(MAX_PEERS + 1)]])
def test_cli_peers_refuses_a_repeated_peer_the_stock_itself_or_too_many_peers(peers, capsys):
    assert main(["peers", "ma", *peers]) == 1
    assert "different peers" in capsys.readouterr().err


def test_cli_peers_prints_the_table_with_upper_case_tickers(monkeypatch, capsys):
    seen = {}

    def table(ticker: str, peers: list[str], refresh: bool = False):
        seen.update(ticker=ticker, peers=peers)
        return compare([PeerRow(ticker=ticker), *(PeerRow(ticker=p) for p in peers)])

    monkeypatch.setattr(cli, "peer_table", table)
    assert main(["peers", "ma", "v", "axp"]) == 0
    assert seen == {"ticker": "MA", "peers": ["V", "AXP"]}
    assert json.loads(capsys.readouterr().out)["ticker"] == "MA"


def test_the_report_has_a_peers_tab_only_with_a_peer_table_and_provenance_checks_its_numbers(tmp_path):
    run = make_run(
        tmp_path, json.loads((FIXTURES / "ma_inputs.json").read_text()) | {"variant_view": ["P/E 27.3 vs peers."]}
    )
    assert 'data-tab="peers"' not in render(run, *load_run(run))
    assert [f.status for f in check(run / "MA")] == ["unmatched"]
    rows = [PeerRow(ticker="MA", pe=27.3, ev_to_ebitda=20.0), PeerRow(ticker="V", name="Visa Inc.", pe=25.0)]
    (run / "MA" / "peers.json").write_text(compare(rows).model_dump_json())
    page = render(run, *load_run(run))
    tabs = page.split('<section class="card" id="MA">')[1].split('role="tablist">')[1].split("</nav>")[0]
    assert tabs.index('data-tab="value"') < tabs.index('data-tab="peers"') < tabs.index('data-tab="exit"')
    pane = page.split('data-pane="peers">')[1].split("</div></div>")[0]
    assert '<td>V <span class="muted">Visa Inc.</span></td>' in pane and "<td><b>Peer median</b></td>" in pane
    assert "Against the peer median: EV/EBITDA —, P/E +9.2%." in pane
    assert [f.status for f in check(run / "MA")] == ["matched"]


def test_an_old_report_without_the_returns_field_still_loads():
    old = json.loads(MA_QUALITY.model_dump_json())
    del old["returns"]
    assert QualityReport.model_validate(old).returns == {}
