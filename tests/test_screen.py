"""The idea screen (plan P10): filters, the Piotroski F-Score, the screen value, the ranking, and the CLI."""

import json
from datetime import date, timedelta

import pytest

from lsea.contract import BusinessType
from lsea.data.cache import DataError
from lsea.data.edgar import Concept, Fact, FinancialHistory
from lsea.data.prices import Bar, PriceHistory
from lsea.screen import Candidate, piotroski, read_watchlist, screen, screen_one

FY = range(2016, 2026)  # 10 fiscal years, FY2025 is the latest


def compounder(**changes) -> dict[Concept, dict[int, float]]:
    """A company that passes each filter: revenue +10% a year, ROE 25%, little debt, all 9 Piotroski tests."""
    rev = {y: 1000e6 * 1.1 ** (y - 2016) for y in FY}
    series = {
        Concept.REVENUE: rev,
        Concept.GROSS_PROFIT: {y: rev[y] * (0.60 + 0.001 * (y - 2016)) for y in FY},
        Concept.OPERATING_INCOME: {y: rev[y] * 0.30 for y in FY},
        Concept.NET_INCOME: {y: rev[y] * 0.20 for y in FY},
        Concept.OCF: {y: rev[y] * 0.25 for y in FY},
        Concept.CAPEX: {y: rev[y] * 0.03 for y in FY},
        Concept.D_AND_A: {y: rev[y] * 0.04 for y in FY},
        Concept.INTEREST_EXPENSE: {y: rev[y] * 0.005 for y in FY},
        Concept.TOTAL_DEBT: {y: 200e6 for y in FY},
        Concept.CASH: {y: rev[y] * 0.30 for y in FY},
        Concept.CURRENT_ASSETS: {y: rev[y] * 0.80 for y in FY},
        Concept.CURRENT_LIABILITIES: {y: rev[y] * 0.40 * (1 - 0.01 * (y - 2016)) for y in FY},
        Concept.TOTAL_ASSETS: {y: rev[y] * 2.0 * (1 - 0.005 * (y - 2016)) for y in FY},
        Concept.EQUITY: {y: rev[y] * 0.80 for y in FY},
        Concept.DILUTED_SHARES: {y: 100e6 * 0.99 ** (y - 2016) for y in FY},
    }
    series[Concept.EPS_DILUTED] = {y: series[Concept.NET_INCOME][y] / series[Concept.DILUTED_SHARES][y] for y in FY}
    return series | changes


def history(series: dict[Concept, dict[int, float]], ticker: str = "TEST") -> FinancialHistory:
    return FinancialHistory(
        ticker=ticker, cik=1, name=f"{ticker} Co", taxonomy="us-gaap", currency="USD",
        url="https://data.sec.gov/test", accessed=date(2026, 11, 29),
        series={
            c: [Fact(fy=y, end=date(y, 12, 31), value=v, tag="us-gaap:Test", form="10-K",
                     filed=date(y + 1, 2, 15), url="https://www.sec.gov/test") for y, v in sorted(ys.items())]
            for c, ys in series.items()
        },
    )


def price_history(close: float, volume: float = 200_000.0, symbol: str = "TEST") -> PriceHistory:
    """A close of 100 at each fiscal-year end and 70 daily bars that end at `close` on 2026-11-27."""
    days = [date(y, 12, 29) for y in range(2013, 2026)]
    days += [date(2026, 11, 27) - timedelta(days=i) for i in range(69, -1, -1)]
    closes = [100.0] * (len(days) - 1) + [close]
    bars = [Bar(d, c, c, c, c, volume) for d, c in zip(days, closes)]
    return PriceHistory(symbol=symbol, currency="USD", url="https://finance.yahoo.com/quote/TEST/history/",
                        accessed=date(2026, 11, 29), closes=[(b.day, b.close) for b in bars], splits=[], bars=bars)


def one(close: float = 100.0) -> Candidate:
    return screen_one("TEST", "S&P 500", history(compounder()), price_history(close))


# --- Piotroski F-Score --------------------------------------------------------------------


def test_the_compounder_passes_all_9_piotroski_tests():
    tests = piotroski(history(compounder()))
    assert len(tests) == 9 and all(tests.values()), tests


@pytest.mark.parametrize("name, concept, factor", [
    ("net_income_positive", Concept.NET_INCOME, -1.0),
    ("ocf_positive", Concept.OCF, -1.0),
    ("roa_up", Concept.NET_INCOME, 0.8),
    ("ocf_above_net_income", Concept.OCF, 0.7),
    ("leverage_down", Concept.TOTAL_DEBT, 2.0),
    ("current_ratio_up", Concept.CURRENT_ASSETS, 0.9),
    ("no_new_shares", Concept.DILUTED_SHARES, 1.05),
    ("gross_margin_up", Concept.GROSS_PROFIT, 0.9),
    ("asset_turnover_up", Concept.REVENUE, 0.9),
])
def test_each_piotroski_test_fails_on_its_own_input(name, concept, factor):
    """Change one input of FY2025 only. Exactly that test fails (or more, where an input feeds two tests)."""
    base = compounder()
    changed = base[concept] | {2025: base[concept][2025] * factor}
    tests = piotroski(history(base | {concept: changed}))
    assert tests[name] is False


def test_a_missing_input_gives_no_point_and_is_not_known():
    series = compounder()
    del series[Concept.CURRENT_ASSETS]
    tests = piotroski(history(series))
    assert tests["current_ratio_up"] is None
    assert sum(t is True for t in tests.values()) == 8


def test_without_gross_profit_the_margin_test_uses_the_operating_margin():
    series = compounder()
    del series[Concept.GROSS_PROFIT]
    series[Concept.OPERATING_INCOME] = series[Concept.OPERATING_INCOME] | {2025: series[Concept.REVENUE][2025] * 0.29}
    assert piotroski(history(series))["gross_margin_up"] is False  # operating margin 30% -> 29%


# --- one candidate ------------------------------------------------------------------------


def test_the_compounder_passes_the_screen_below_its_value():
    c = one(close=100.0)
    assert c.passed, c.failed
    assert c.business_type is BusinessType.CONSISTENT_FCF
    assert c.roe == pytest.approx(0.25)
    assert (c.piotroski, c.piotroski_known) == (9, 9)
    assert c.growth == pytest.approx(0.10)  # the 10-year OCF growth, under the 15% cap
    assert c.value > 100.0 and c.price_to_value == pytest.approx(100.0 / c.value)


@pytest.mark.parametrize("kwargs, words", [
    ({"close": 10_000.0}, "price"),
    ({"volume": 50_000.0}, "average volume"),
    ({"NET_INCOME": "low"}, "ROE"),
])
def test_each_filter_can_fail_on_its_own(kwargs, words):
    series = compounder()
    close, volume = kwargs.get("close", 100.0), kwargs.get("volume", 200_000.0)
    if kwargs.get("NET_INCOME") == "low":  # ROE 5%: equity is 20 x net income
        series[Concept.EQUITY] = {y: v * 20 for y, v in series[Concept.NET_INCOME].items()}
    c = screen_one("TEST", "S&P 500", history(series), price_history(close, volume))
    assert not c.passed and len(c.failed) == 1 and words in c.failed[0], c.failed


def test_a_low_piotroski_score_fails():
    series = compounder()
    for concept, factor in ((Concept.CURRENT_ASSETS, 0.8), (Concept.GROSS_PROFIT, 0.8), (Concept.REVENUE, 0.9),
                            (Concept.DILUTED_SHARES, 1.2), (Concept.TOTAL_ASSETS, 0.8)):
        series[concept] = series[concept] | {2025: series[concept][2025] * factor}  # 5 tests fail
    c = screen_one("TEST", "S&P 500", history(series), price_history(100.0))
    assert c.piotroski < 5 and any("Piotroski" in f for f in c.failed)


def test_a_cyclical_has_no_screen_value_decision_11():
    ni = compounder()[Concept.NET_INCOME]
    ocf = compounder()[Concept.OCF]
    c = screen_one(  # net income and OCF swing: below 0 in FY2020
        "TEST", "S&P 500",
        history(compounder() | {Concept.OCF: ocf | {2020: -1e6}, Concept.NET_INCOME: ni | {2020: -1e6}}),
        price_history(100.0),
    )
    assert c.business_type is BusinessType.CYCLICAL and c.value is None
    assert "no screen value: cyclical (trade only, plan decision 11)" in c.failed


# --- the whole screen ---------------------------------------------------------------------


def loader(data: dict[str, tuple[dict, float]]):
    def load(ticker: str):
        if ticker not in data:
            raise DataError(f"{ticker} is not in the SEC ticker list")
        series, close = data[ticker]
        return history(series, ticker), price_history(close, symbol=ticker), None
    return load


def test_the_screen_ranks_by_price_to_value_and_skips_held_stocks():
    data = {"AAA": (compounder(), 99.0), "BBB": (compounder(), 80.0), "CCC": (compounder(), 90.0),
            "HELD": (compounder(), 50.0), "DEAR": (compounder(), 10_000.0)}
    entries = [(t, "S&P 500") for t in data] + [("GONE", "watchlist")]
    result = screen(entries, held={"HELD"}, top=2, load=loader(data))
    assert [c.ticker for c in result.candidates if c.passed] == ["HELD", "BBB", "CCC", "AAA"]
    assert result.deep_dive == ["BBB", "CCC"]  # HELD is analyzed in the holdings review
    gone = next(c for c in result.candidates if c.ticker == "GONE")
    assert gone.source == "watchlist" and "no data" in gone.failed[0]
    assert (result.screened, result.passed) == (6, 4)
    assert result.failed_by_rule() == {"price": 1, "no data": 1}


def test_a_watchlist_ticker_in_the_index_is_screened_once():
    data = {"AAA": (compounder(), 100.0)}
    result = screen([("AAA", "S&P 500"), ("AAA", "watchlist")], held=set(), top=5, load=loader(data))
    assert [c.ticker for c in result.candidates] == ["AAA"]


def test_the_watchlist_file_skips_comments_and_uses_the_sec_ticker_form(tmp_path):
    path = tmp_path / "watchlist.txt"
    path.write_text("# my ideas\nasml\n\nBRK.B  # Berkshire\n")
    assert read_watchlist(path) == ["ASML", "BRK-B"]


def test_the_cli_writes_screen_json_that_the_report_reads(tmp_path, monkeypatch, capsys):
    from lsea import screen as module
    from lsea.cli import main
    from lsea.report import load_run

    data = {"AAA": (compounder(), 80.0), "BBB": (compounder(), 10_000.0)}
    monkeypatch.setattr(module, "load_universe", lambda refresh=False: (["AAA", "BBB"], date(2026, 11, 29)))
    monkeypatch.setattr(module, "_load", loader(data))
    run = tmp_path / "2026-11-29"
    run.mkdir()
    assert main(["screen", str(run), "--top", "5"]) == 0
    doc = json.loads((run / "screen.json").read_text())
    assert doc["deep_dive"] == ["AAA"] and doc["screened"] == 2
    assert "AAA" in capsys.readouterr().out
    _, cards = load_run(run)
    assert [(c.ticker, c.role) for c in cards] == [("AAA", "idea")]


def test_no_change_gives_the_point_for_shares_but_not_for_leverage():
    """Piotroski: a point for no new shares; a point only for a fall in leverage. No debt in both years: no fall."""
    series = compounder(**{
        Concept.DILUTED_SHARES: {y: 100e6 for y in FY},
        Concept.TOTAL_DEBT: {y: 0.0 for y in FY},
    })
    tests = piotroski(history(series))
    assert tests["no_new_shares"] is True and tests["leverage_down"] is False


def test_the_screen_value_uses_the_capped_growth_the_fade_and_the_default_rate():
    from lsea.data.fundamentals import to_fundamentals
    from lsea.valuation import Balance, Growth, dfcf20

    fast = compounder(**{Concept.OCF: {y: 250e6 * 1.2 ** (y - 2016) for y in FY}})  # OCF +20% a year
    c = screen_one("TEST", "S&P 500", history(fast), price_history(100.0))
    assert c.growth == pytest.approx(0.15)  # capped
    fund = to_fundamentals(history(fast), price_history(100.0))
    expected = dfcf20(fund.fcf, Growth(0.15, 0.1125, 0.04), 0.08, Balance(fund.debt, fund.cash, fund.shares))
    assert c.value == pytest.approx(expected.value)


def test_the_debt_checks_do_not_filter_the_screen_decision_15():
    """The debt checks are out of the screen: an unknown check (no interest expense, as at Apple) and a failed
    check (Debt/EBITDA above 3) both pass. The deep dive still shows the checks."""
    unknown = compounder()
    del unknown[Concept.INTEREST_EXPENSE]
    assert screen_one("TEST", "S&P 500", history(unknown), price_history(100.0)).passed
    high = compounder(**{Concept.TOTAL_DEBT: {y: r * 2.0 for y, r in compounder()[Concept.REVENUE].items()}})
    c = screen_one("TEST", "S&P 500", history(high), price_history(20.0))  # the debt also lowers the value
    assert c.passed, c.failed
