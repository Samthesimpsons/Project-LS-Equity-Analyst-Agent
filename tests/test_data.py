"""Offline tests for lsea.data: SEC facts, Yahoo prices, the cache, and the Fundamentals builder."""

import gzip
import http.client
import io
import itertools
import json
import math
import time
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import ClassVar
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from lsea.analysis import analyze
from lsea.cli import main
from lsea.contract import AnalystInputs, BusinessType, Fundamentals
from lsea.data import cache, edgar
from lsea.data.cache import DataError
from lsea.data.edgar import (
    FACTS_URL,
    SUBMISSIONS_URL,
    TICKERS_URL,
    Concept,
    Fact,
    FinancialHistory,
    Interim,
    NewFiler,
    load_history,
    load_industry,
    new_filer,
    parse_companyfacts,
    resolve,
)
from lsea.data.fundamentals import new_listing_fundamentals, to_fundamentals
from lsea.data.prices import Bar, PriceHistory, load_prices, next_close
from lsea.levels import LevelPlan, Mode
from lsea.quality import QualityReport

FIXTURES = Path(__file__).parent / "fixtures"
MA_FACTS = json.loads((FIXTURES / "companyfacts_ma.json").read_text())
TSM_FACTS = json.loads((FIXTURES / "companyfacts_tsm.json").read_text())
MA_CIK = 1141391
AGENT = "Test Agent sentinel-agent@example.com"
MA_SUBMISSIONS = {
    "cik": "1141391",
    "sic": "7389",
    "sicDescription": "Services-Business Services, NEC",
    "name": "Mastercard Inc",
    "filings": {"recent": {"accessionNumber": ["0001141391-26-000013"]}},
}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Each test gets an empty cache and a known User-Agent, and does not wait between SEC requests."""
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(edgar, "SEC_INTERVAL", 0.0)
    monkeypatch.setenv("SEC_USER_AGENT", AGENT)


class FakeResponse(io.BytesIO):
    headers: ClassVar[dict] = {}


class FakeSec:
    """Stands in for urllib.request.urlopen. It serves the MA ticker list, the MA fixture, and MA submissions."""

    def __init__(self):
        self.requests = []
        self.docs = {
            TICKERS_URL: {"0": {"cik_str": MA_CIK, "ticker": "MA", "title": "Mastercard Inc"}},
            FACTS_URL.format(cik=MA_CIK): MA_FACTS,
            SUBMISSIONS_URL.format(cik=MA_CIK): MA_SUBMISSIONS,
        }

    def __call__(self, request, timeout=None):
        self.requests.append((request, time.monotonic()))
        return FakeResponse(json.dumps(self.docs[request.full_url]).encode())


@pytest.fixture
def sec(monkeypatch) -> FakeSec:
    fake = FakeSec()
    monkeypatch.setattr("urllib.request.urlopen", fake)
    return fake


def year_end_frame() -> pd.DataFrame:
    """A Yahoo frame: year-end closes for 2013-2025, a 2:1 split, a row with no close, and a last close of 300."""
    days, closes = [], []
    for year in range(2013, 2026):
        days += [f"{year}-01-02"] + (["2020-06-01"] if year == 2020 else []) + [f"{year}-12-29"]
        closes += [1.0] + ([1.0] if year == 2020 else []) + [10.0 * (year - 2000)]
    days += ["2025-12-31", "2026-11-26", "2026-11-27"]
    closes += [255.0, math.nan, 300.0]
    splits = [2.0 if d == "2020-06-01" else 0.0 for d in days]
    index = pd.DatetimeIndex(days, tz="America/New_York")
    ohlc = {"Open": closes, "High": closes, "Low": closes, "Close": closes, "Volume": [1000.0] * len(days)}
    return pd.DataFrame(ohlc | {"Stock Splits": splits}, index=index)


class FakeTicker:
    calls = 0
    frame = year_end_frame()
    metadata: ClassVar[dict] = {"currency": "USD"}

    def __init__(self, symbol):
        self.history_metadata = {}

    def history(self, **kwargs):
        FakeTicker.calls += 1
        self.history_metadata = FakeTicker.metadata
        return FakeTicker.frame


@pytest.fixture
def yahoo(monkeypatch) -> type[FakeTicker]:
    FakeTicker.calls, FakeTicker.frame, FakeTicker.metadata = 0, year_end_frame(), {"currency": "USD"}
    monkeypatch.setattr("yfinance.Ticker", FakeTicker)
    return FakeTicker


def raw(path: Path) -> bytes:
    """The bytes of a cache file. A .gz entry is decompressed."""
    return gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()


def age(name: str, by: timedelta) -> None:
    """Move the fetch time of a cache entry back."""
    path = cache.CACHE_DIR / name
    entry = json.loads(raw(path))
    entry["fetched"] = (datetime.fromisoformat(entry["fetched"]) - by).isoformat()
    body = json.dumps(entry).encode()
    path.write_bytes(gzip.compress(body) if path.suffix == ".gz" else body)


def fact(val, end, filed, form="10-K", days=364, accn="0000000001-24-000001") -> dict:
    """A companyfacts fact. days=None gives an instant (balance sheet) value."""
    x = {"end": end, "val": val, "accn": accn, "form": form, "filed": filed}
    if days:
        x["start"] = (date.fromisoformat(end) - timedelta(days=days)).isoformat()
    return x


def parse(tags: dict[str, list[dict]], unit="USD") -> FinancialHistory:
    facts = {t: {"units": {unit: xs}} for t, xs in tags.items()}
    doc = {"cik": 1, "entityName": "Test Co", "facts": {"us-gaap": facts}}
    return parse_companyfacts(doc, "TEST", "https://data.sec.gov/test", date(2026, 11, 29))


def values(history: FinancialHistory, concept: Concept) -> dict[int, tuple[float, str]]:
    return {f.fy: (f.value, f.tag) for f in history.series[concept]}


def test_each_year_comes_from_the_first_candidate_tag_with_a_value():
    history = parse(
        {
            "Revenues": [fact(10, "2018-12-31", "2019-02-01"), fact(20, "2019-12-31", "2020-02-01")],
            "RevenueFromContractWithCustomerExcludingAssessedTax": [
                fact(19, "2019-12-31", "2020-02-01"),
                fact(30, "2020-12-31", "2021-02-01"),
                fact(40, "2021-12-31", "2022-02-01"),
            ],
        }
    )
    rfc = "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"
    assert values(history, Concept.REVENUE) == {
        2018: (10, "us-gaap:Revenues"),
        2019: (20, "us-gaap:Revenues"),
        2020: (30, rfc),
        2021: (40, rfc),
    }


def test_mastercard_net_income_changes_tag_after_2013():
    history = parse_companyfacts(MA_FACTS, "MA", "https://data.sec.gov/test", date(2026, 11, 29))
    income = values(history, Concept.NET_INCOME)
    assert income[2013] == (3_116_000_000, "us-gaap:NetIncomeLoss")
    assert income[2014][1] == income[2025][1] == "us-gaap:ProfitLoss"
    assert income[2025][0] == 14_968_000_000


def test_net_income_is_the_share_of_the_common_holders_not_the_consolidated_profit():
    history = parse(
        {
            "ProfitLoss": [fact(4357, "2025-12-31", "2026-02-20")],
            "NetIncomeLossAvailableToCommonStockholdersBasic": [fact(984, "2025-12-31", "2026-02-20")],
        }
    )
    assert values(history, Concept.NET_INCOME) == {
        2025: (984, "us-gaap:NetIncomeLossAvailableToCommonStockholdersBasic"),
    }


def test_revenue_of_a_financial_firm_is_net_of_interest_expense():
    history = parse(
        {
            "Revenues": [fact(2580, "2019-12-31", "2020-02-20")],
            "RevenuesNetOfInterestExpense": [
                fact(1937, "2019-12-31", "2020-02-20"),
                fact(6205, "2025-12-31", "2026-02-20"),
            ],
            "RevenueFromContractWithCustomerExcludingAssessedTax": [fact(2440, "2025-12-31", "2026-02-20")],
        }
    )
    net = "us-gaap:RevenuesNetOfInterestExpense"
    assert values(history, Concept.REVENUE) == {2019: (1937, net), 2025: (6205, net)}


def test_a_restated_value_from_a_later_filing_wins():
    history = parse(
        {
            "Revenues": [
                fact(100, "2020-12-31", "2021-02-10", accn="0000000001-21-000005"),
                fact(90, "2020-12-31", "2022-02-10", accn="0000000001-22-000007"),
            ]
        }
    )
    [restated] = history.series[Concept.REVENUE]
    assert (restated.value, restated.filed) == (90, date(2022, 2, 10))
    assert restated.url.endswith("/000000000122000007/0000000001-22-000007-index.htm")


def test_quarterly_values_and_quarterly_forms_do_not_count():
    history = parse(
        {
            "Revenues": [
                fact(100, "2020-12-31", "2021-02-10"),
                fact(50, "2020-12-31", "2021-05-01", form="10-Q"),
                fact(25, "2020-12-31", "2021-06-01", days=91),
            ]
        }
    )
    assert values(history, Concept.REVENUE) == {2020: (100, "us-gaap:Revenues")}


def test_a_sum_candidate_needs_a_value_for_each_of_its_tags():
    history = parse(
        {
            "LongTermDebt": [
                fact(1000, "2024-12-31", "2025-02-10", days=None),
                fact(1100, "2025-12-31", "2026-02-10", days=None),
            ],
            "CommercialPaper": [fact(50, "2024-12-31", "2025-02-10", days=None)],
        }
    )
    assert values(history, Concept.TOTAL_DEBT) == {
        2024: (1050, "us-gaap:LongTermDebt+us-gaap:CommercialPaper"),
        2025: (1100, "us-gaap:LongTermDebt"),
    }


def test_leases_long_term_securities_and_preferred_stock_parse_from_their_tags():
    instant = {"days": None}
    history = parse(
        {
            "FinanceLeaseLiability": [fact(2387, "2026-09-03", "2026-10-20", **instant)],
            "FinanceLeaseLiabilityCurrent": [fact(491, "2026-09-03", "2026-10-20", **instant)],
            "FinanceLeaseLiabilityNoncurrent": [fact(1896, "2026-09-03", "2026-10-20", **instant)],
            "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent": [fact(30019, "2026-09-03", "2026-10-20", **instant)],
            "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount": [
                fact(20045, "2026-09-03", "2026-10-20", **instant)
            ],
        }
    )
    assert values(history, Concept.FINANCE_LEASES) == {2026: (2387, "us-gaap:FinanceLeaseLiability")}
    assert values(history, Concept.LONG_TERM_INVESTMENTS)[2026][0] == 30019
    assert values(history, Concept.PREFERRED_STOCK)[2026][0] == 20045


def test_investment_gains_parse_from_the_first_tag_with_a_value():
    """GOOG reports EquitySecuritiesFvNiGainLoss. MSFT and NVDA report GainLossOnInvestments."""
    history = parse(
        {
            "EquitySecuritiesFvNiGainLoss": [
                fact(24080, "2025-12-31", "2026-02-05"),
                fact(-50, "2024-12-31", "2025-02-05"),
            ],
            "GainLossOnInvestments": [fact(8918, "2025-12-31", "2026-02-05")],
        }
    )
    assert values(history, Concept.INVESTMENT_GAINS) == {
        2024: (-50, "us-gaap:EquitySecuritiesFvNiGainLoss"),
        2025: (8918, "us-gaap:GainLossOnInvestments"),
    }


def test_the_total_equity_with_noncontrolling_interests_parses_from_its_tag():
    tag = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
    history = parse({tag: [fact(23251, "2025-12-31", "2026-02-20", days=None)]})
    assert values(history, Concept.TOTAL_EQUITY) == {2025: (23251, f"us-gaap:{tag}")}


def test_the_fiscal_year_is_the_year_of_the_period_end():
    """A 52/53-week year that ends in early January belongs to the year before."""
    history = parse(
        {
            "Revenues": [
                fact(1, "2026-01-25", "2026-02-25"),
                fact(2, "2021-01-02", "2021-02-25"),
            ]
        }
    )
    assert set(values(history, Concept.REVENUE)) == {2026, 2020}


def test_ifrs_filer_uses_its_reporting_currency_and_sums_debt_and_cash():
    history = parse_companyfacts(TSM_FACTS, "TSM", "https://data.sec.gov/test", date(2026, 11, 29))
    assert (history.taxonomy, history.currency) == ("ifrs-full", "TWD")
    last = {c: s[-1] for c, s in history.series.items()}
    assert last[Concept.REVENUE].fy == 2024 and last[Concept.REVENUE].value == 2_894_307_700_000
    assert last[Concept.EPS_DILUTED].value == 44.67
    assert last[Concept.TOTAL_DEBT].value == 926_604_500_000 + 31_824_400_000 + 59_857_900_000
    assert last[Concept.CASH].value == 2_127_627_000_000 + 101_971_300_000 + 192_202_700_000
    assert last[Concept.D_AND_A].tag == "ifrs-full:DepreciationExpense+ifrs-full:AmortisationExpense"


def test_total_assets_parse_from_us_gaap_and_ifrs_full_facts():
    ma = parse_companyfacts(MA_FACTS, "MA", "https://data.sec.gov/test", date(2026, 11, 29))
    tsm = parse_companyfacts(TSM_FACTS, "TSM", "https://data.sec.gov/test", date(2026, 11, 29))
    assert values(ma, Concept.TOTAL_ASSETS)[2025][1] == "us-gaap:Assets"
    assert values(tsm, Concept.TOTAL_ASSETS)[2024][1] == "ifrs-full:Assets"


def history(series: dict[Concept, dict[int, float]], *, currency="USD", form="10-K") -> FinancialHistory:
    """A FinancialHistory with fiscal years that end on 31 December and filings on 15 February."""
    return FinancialHistory(
        ticker="TEST",
        cik=1,
        name="Test Co",
        taxonomy="us-gaap",
        currency=currency,
        url="https://data.sec.gov/test",
        accessed=date(2026, 11, 29),
        series={
            concept: [
                Fact(
                    fy=fy,
                    end=date(fy, 12, 31),
                    value=v,
                    tag="us-gaap:Test",
                    form=form,
                    filed=date(fy + 1, 2, 15),
                    url="https://www.sec.gov/test",
                )
                for fy, v in sorted(years.items())
            ]
            for concept, years in series.items()
        },
    )


def prices(currency="USD") -> PriceHistory:
    frame = year_end_frame().dropna()
    return PriceHistory(
        symbol="TEST",
        currency=currency,
        url="https://finance.yahoo.com/quote/TEST/history/",
        accessed=date(2026, 11, 29),
        closes=[(d.date(), c) for d, c in frame["Close"].items()],
        splits=[(date(2020, 6, 1), 2.0)],
    )


def years(first: int, last: int, value: float) -> dict[int, float]:
    return {fy: value for fy in range(first, last + 1)}


SPLIT_COMPANY = {
    Concept.EPS_DILUTED: years(2014, 2019, 2.0) | years(2020, 2025, 1.0),
    Concept.DILUTED_SHARES: years(2014, 2019, 100e6) | years(2020, 2025, 200e6),
    Concept.REVENUE: years(2014, 2025, 1000e6),
    Concept.EQUITY: years(2014, 2025, 500e6),
    Concept.NET_INCOME: years(2014, 2025, 200e6),
    Concept.OCF: {2025: 1000e6},
    Concept.CAPEX: {2024: 200e6, 2025: -300e6},
    Concept.TOTAL_DEBT: {2025: 400e6},
    Concept.CASH: {2025: 100e6},
    Concept.SBC: {2025: 50e6},
    Concept.OPERATING_INCOME: {2025: 300e6},
    Concept.D_AND_A: {2025: 70e6},
}


def test_no_share_count_and_no_eps_gives_a_clear_refusal():
    """BKR, ARES, ERIE, and BRK-B report EPS and shares per share class only, which companyfacts leaves out."""
    company = {c: v for c, v in SPLIT_COMPANY.items() if c not in (Concept.DILUTED_SHARES, Concept.EPS_DILUTED)}
    with pytest.raises(DataError, match="no diluted share count and no diluted EPS for FY2025.*per share class"):
        to_fundamentals(history(company), prices())


def test_eps_growth_is_the_5_year_growth_rate_of_diluted_eps_on_the_split_basis():
    eps = SPLIT_COMPANY[Concept.EPS_DILUTED] | {2025: 1.1**5}
    assert to_fundamentals(history(SPLIT_COMPANY | {Concept.EPS_DILUTED: eps}), prices()).eps_growth == pytest.approx(
        0.10
    )
    assert to_fundamentals(history(SPLIT_COMPANY), prices()).eps_growth == pytest.approx(0.0)


@pytest.mark.parametrize("change", [{2020: 0.0}, {2020: -0.5}, {2025: -0.2}])
def test_eps_growth_is_none_without_positive_eps_at_both_ends(change):
    eps = SPLIT_COMPANY[Concept.EPS_DILUTED] | change
    fund = to_fundamentals(history(SPLIT_COMPANY | {Concept.EPS_DILUTED: eps}), prices())
    assert fund.eps_growth is None
    assert "eps_growth has no value: diluted EPS of FY2020 or FY2025 is missing or not positive" in fund.flags


def test_a_company_with_fewer_than_10_fiscal_years_loads_and_flags_the_missing_years():
    """Regression: a young company (ABNB, listed in 2020) has no facts and no year end for FY2016-FY2020."""
    young = {c: {fy: v for fy, v in ys.items() if fy >= 2021} for c, ys in SPLIT_COMPANY.items()}
    fund = to_fundamentals(history(young), prices())
    assert len(fund.pe_history) == len(fund.ps_history) == len(fund.pb_history) == 5
    assert "pe_history has no value for FY2016-FY2020" in fund.flags


def test_multiples_use_the_last_close_on_or_before_each_fiscal_year_end_on_the_split_basis():
    fund = to_fundamentals(history(SPLIT_COMPANY), prices())
    closes = [10.0 * (fy - 2000) for fy in range(2016, 2025)] + [255.0]
    # Sales per share 1000 / 200 = 5.0. Book per share 500 / 200 = 2.5.
    assert fund.pe_history == pytest.approx(closes)
    assert fund.ps_history == pytest.approx([c / 5.0 for c in closes])
    assert fund.pb_history == pytest.approx([c / 2.5 for c in closes])
    per_share = (fund.eps_without_nri, fund.sales_per_share, fund.book_per_share)
    assert (fund.shares, per_share) == (200, (1.0, 5.0, 2.5))
    assert (fund.price, fund.as_of) == (300.0, date(2026, 11, 27))


def test_margin_history_is_net_income_over_revenue_for_the_last_10_years():
    income = {fy: (fy - 2010) * 10e6 for fy in range(2014, 2026)}
    fund = to_fundamentals(history(SPLIT_COMPANY | {Concept.NET_INCOME: income}), prices())
    assert fund.margin_history == pytest.approx([(fy - 2010) / 100 for fy in range(2016, 2026)])


def test_capex_is_positive_spend_and_fcf_is_ocf_minus_capex():
    fund = to_fundamentals(history(SPLIT_COMPANY), prices())
    assert fund.capex_history == [200.0, 300.0]
    assert (fund.ocf, fund.fcf) == (1000.0, 700.0)
    assert (fund.debt, fund.cash) == (400.0, 100.0)


def test_debt_adds_finance_leases_and_cash_adds_long_term_marketable_securities():
    company = SPLIT_COMPANY | {Concept.FINANCE_LEASES: {2025: 50e6}, Concept.LONG_TERM_INVESTMENTS: {2025: 30e6}}
    fund = to_fundamentals(history(company), prices())
    assert (fund.debt, fund.cash) == (450.0, 130.0)
    assert any("finance lease" in f and "50" in f for f in fund.flags)
    assert any("long-term marketable securities" in f and "30" in f for f in fund.flags)


def test_book_value_and_pb_history_leave_out_preferred_stock():
    company = SPLIT_COMPANY | {Concept.PREFERRED_STOCK: years(2014, 2025, 100e6)}
    fund = to_fundamentals(history(company), prices())
    closes = [10.0 * (fy - 2000) for fy in range(2016, 2025)] + [255.0]
    assert fund.book_per_share == 2.0
    assert "book value leaves out preferred stock of 100" in fund.flags
    assert fund.preferred_stock == 100
    assert fund.pb_history == pytest.approx([c / 2.0 for c in closes])


def test_book_value_per_share_uses_the_year_end_share_count_on_the_split_basis():
    """JPM: the diluted average count of a company that buys back shares makes book value per share 3% too low."""
    outstanding = years(2014, 2019, 125e6) | years(2020, 2025, 250e6)
    fund = to_fundamentals(history(SPLIT_COMPANY | {Concept.SHARES_OUTSTANDING: outstanding}), prices())
    closes = [10.0 * (fy - 2000) for fy in range(2016, 2025)] + [255.0]
    assert (fund.book_per_share, fund.shares) == (2.0, 200)  # 500 / 250; the valuation keeps the diluted shares
    assert fund.pb_history == pytest.approx([c / 2.0 for c in closes])
    assert not any("book value per share uses" in f for f in fund.flags)
    some = {fy: v for fy, v in outstanding.items() if fy != 2018}
    fund = to_fundamentals(history(SPLIT_COMPANY | {Concept.SHARES_OUTSTANDING: some}), prices())
    assert "book value per share uses diluted shares for FY2018: no year-end count" in fund.flags


def test_the_year_end_share_count_and_the_generic_investments_parse_from_their_tags():
    shares = [fact(2696.2e6, "2025-12-31", "2026-02-13", days=None)]
    doc = {
        "cik": 1,
        "facts": {
            "us-gaap": {
                "CommonStockSharesOutstanding": {"units": {"shares": shares}},
                "Investments": {"units": {"USD": [fact(332e6, "2025-12-31", "2026-02-11", days=None)]}},
            }
        },
    }
    history = parse_companyfacts(doc, "TEST", "https://data.sec.gov/test", date(2026, 11, 29))
    assert values(history, Concept.SHARES_OUTSTANDING) == {2025: (2696.2e6, "us-gaap:CommonStockSharesOutstanding")}
    assert values(history, Concept.GENERIC_INVESTMENTS) == {2025: (332e6, "us-gaap:Investments")}


def test_the_cash_flag_names_the_generic_investments_but_cash_leaves_them_out():
    """MA files 332 of short-term investments as Investments. Altria files its AB InBev stake with the same tag."""
    facts = json.loads(json.dumps(MA_FACTS))
    facts["facts"]["us-gaap"]["Investments"] = {"units": {"USD": [fact(332e6, "2025-12-31", "2026-02-11", days=None)]}}
    fund = to_fundamentals(parse_companyfacts(facts, "MA", "https://data.sec.gov/test", date(2026, 11, 29)), prices())
    assert fund.cash == 10566.0
    assert any(
        f.endswith("can be missing. The generic Investments tag holds 332, which can be short-term or long-term")
        for f in fund.flags
    )


TENQ = "0000000001-26-000009"


def quarter(val, end="2026-09-30", days=272) -> dict:
    """A 10-Q fact, filed 2026-10-29. 272 days from 2026-01-01 to 2026-09-30 is the year to date of Q3."""
    return fact(val, end, "2026-10-29", form="10-Q", days=days, accn=TENQ)


def year(val, days=364) -> dict:
    return fact(val, "2025-12-31", "2026-02-15", days=days)


def facts_doc(tags: dict[str, tuple[str, list[dict]]]) -> FinancialHistory:
    """A FinancialHistory from tags with their own units: {tag: (unit, facts)}."""
    facts = {t: {"units": {unit: xs}} for t, (unit, xs) in tags.items()}
    doc = {"cik": 1, "entityName": "Test Co", "facts": {"us-gaap": facts}}
    return parse_companyfacts(doc, "TEST", "https://data.sec.gov/test", date(2026, 11, 29))


def test_the_interim_has_the_year_to_date_and_its_prior_span_from_the_latest_10q():
    history = facts_doc(
        {
            "Revenues": ("USD", [year(1000e6), quarter(900e6), quarter(750e6, "2025-09-30"), quarter(300e6, days=91)]),
            "CashAndCashEquivalentsAtCarryingValue": ("USD", [year(100e6, None), quarter(120e6, days=None)]),
            "WeightedAverageNumberOfDilutedSharesOutstanding": (
                "shares",
                [year(200e6), quarter(195e6), quarter(198e6, "2025-09-30"), quarter(190e6, days=91)],
            ),
        }
    )
    revenue, cash, shares = (history.interim[c] for c in (Concept.REVENUE, Concept.CASH, Concept.DILUTED_SHARES))
    assert revenue.prior is not None and (revenue.value.value, revenue.prior.value) == (900e6, 750e6)
    assert (revenue.value.end, revenue.value.form, revenue.value.filed) == (
        date(2026, 9, 30),
        "10-Q",
        date(2026, 10, 29),
    )
    assert (cash.value.value, cash.prior) == (120e6, None)
    assert (shares.value.value, shares.prior) == (190e6, None)  # the last 3 months, not the year to date


def test_a_flow_needs_the_tag_of_its_year_value_but_a_balance_can_use_another_tag():
    """A TTM sum of two definitions of revenue is wrong. A balance is not added to the year, so any tag is right."""
    history = facts_doc(
        {
            "Revenues": ("USD", [year(1000e6)]),
            "RevenueFromContractWithCustomerExcludingAssessedTax": (
                "USD",
                [quarter(900e6), quarter(750e6, "2025-09-30")],
            ),
            "Cash": ("USD", [year(100e6, None)]),
            "CashAndCashEquivalentsAtCarryingValue": ("USD", [quarter(120e6, days=None)]),
        }
    )
    assert Concept.REVENUE not in history.interim
    assert history.interim[Concept.CASH].value.tag == "us-gaap:CashAndCashEquivalentsAtCarryingValue"


def test_a_52_53_week_year_to_date_can_start_a_few_days_after_the_year_end():
    history = facts_doc({"Revenues": ("USD", [year(1000e6), quarter(900e6, days=269), quarter(750e6, "2025-10-02")])})
    assert history.interim[Concept.REVENUE].value.value == 900e6


@pytest.mark.parametrize(
    "facts",
    [
        [year(1000e6)],  # no 10-Q
        [year(1000e6), quarter(750e6, "2025-09-30")],  # a 10-Q before the year end
        [year(1000e6), quarter(300e6, "2026-12-31", days=91)],  # more than 300 days after it: a 10-K is missing
        [year(1000e6), quarter(300e6, days=91)],  # 3 months only, not a year to date
        [year(1000e6), quarter(900e6)],  # no prior span
        [quarter(900e6), quarter(750e6, "2025-09-30")],  # no annual value
    ],
)
def test_no_interim_value_without_a_10q_year_to_date_and_its_prior_span_after_the_year(facts):
    assert Concept.REVENUE not in facts_doc({"Revenues": ("USD", facts)}).interim


def test_the_diluted_shares_need_a_3_month_value():
    shares = [year(200e6), quarter(195e6), quarter(198e6, "2025-09-30")]
    history = facts_doc(
        {
            "Revenues": ("USD", [year(1000e6), quarter(900e6), quarter(750e6, "2025-09-30")]),
            "WeightedAverageNumberOfDilutedSharesOutstanding": ("shares", shares),
        }
    )
    assert Concept.REVENUE in history.interim and Concept.DILUTED_SHARES not in history.interim


def interim(value: float, prior: float | None = None, filed=date(2026, 10, 29)) -> Interim:
    def part(v: float, end: date) -> Fact:
        return Fact(fy=end.year, end=end, value=v, tag="us-gaap:Test", form="10-Q", filed=filed, url="https://q")

    return Interim(
        value=part(value, date(2026, 9, 30)), prior=part(prior, date(2025, 9, 30)) if prior is not None else None
    )


TTM = {
    Concept.REVENUE: interim(900e6, 750e6),
    Concept.NET_INCOME: interim(180e6, 150e6),
    Concept.EPS_DILUTED: interim(0.9, 0.75),
    Concept.OCF: interim(800e6, 700e6),
    Concept.CAPEX: interim(-250e6, -200e6),
    Concept.SBC: interim(45e6, 40e6),
    Concept.OPERATING_INCOME: interim(270e6, 225e6),
    Concept.D_AND_A: interim(60e6, 50e6),
    Concept.DILUTED_SHARES: interim(190e6),
    Concept.TOTAL_DEBT: interim(450e6),
    Concept.CASH: interim(120e6),
    Concept.EQUITY: interim(600e6),
}


def test_a_10q_after_the_year_gives_ttm_flows_and_its_balance_sheet():
    company = history(SPLIT_COMPANY).model_copy(update={"interim": TTM})
    fund = to_fundamentals(company, prices())
    # FY2025 + year to date - prior span: revenue 1000 + 900 - 750, CapEx 300 + 250 - 200, EPS 1.0 + 0.9 - 0.75.
    assert (fund.shares, fund.debt, fund.cash) == (190, 450, 120)
    assert (fund.ocf, fund.fcf, fund.net_income, fund.sbc) == (1100, 1100 - 350, 230, 50 + 45 - 40)
    assert (fund.revenue, fund.operating_income, fund.d_and_a, fund.preferred_stock) == (1150, 345, 80, None)
    assert fund.eps_without_nri == pytest.approx(1.15)
    assert (fund.sales_per_share, fund.book_per_share) == pytest.approx((1150 / 190, 600 / 190))
    assert fund.flags[0].startswith("TTM values to 2026-09-30: FY2025, plus the year to date of the 10-Q")
    assert not any("values, because" in f for f in fund.flags)
    assert any(
        s.claim == "Values to 2026-09-30: 10-Q filed 2026-10-29, read through companyfacts" for s in fund.sources
    )
    assert fund.pe_history == to_fundamentals(history(SPLIT_COMPANY), prices()).pe_history  # the histories use years


def test_each_ttm_part_uses_its_own_split_basis_and_a_missing_10q_value_uses_the_year():
    """A split between the 10-K and the 10-Q: the 10-Q restates its prior span, the 10-K does not change."""
    split = prices().model_copy(update={"splits": [(date(2026, 6, 1), 2.0)]})
    ttm = {c: p for c, p in TTM.items() if c not in (Concept.CASH, Concept.DILUTED_SHARES)}
    company = SPLIT_COMPANY | {Concept.CAPEX: {2024: 200e6}}
    fund = to_fundamentals(history(company).model_copy(update={"interim": ttm}), split)
    assert fund.eps_without_nri == pytest.approx(1.0 / 2 + 0.9 - 0.75)
    assert (fund.shares, fund.cash, fund.fcf) == (400, 100, None)  # FY2025 shares on the new basis: 200 x 2
    assert "diluted_shares, cash_and_sti: FY2025 values, because the 10-Q for 2026-09-30 has no matching value" in (
        fund.flags
    )


def test_a_company_without_equity_has_no_book_value():
    company = {c: v for c, v in SPLIT_COMPANY.items() if c is not Concept.EQUITY}
    fund = to_fundamentals(history(company), prices())
    assert (fund.book_per_share, fund.pb_history) == (None, [])
    assert "concept equity missing" in fund.flags


def test_optional_concepts_are_not_flagged_as_missing():
    flags = " ".join(to_fundamentals(history(SPLIT_COMPANY), prices()).flags)
    assert not any(c in flags for c in ("finance_leases", "long_term_investments", "preferred_stock"))


def test_missing_concepts_and_values_are_flagged_not_hidden():
    company = {c: v for c, v in SPLIT_COMPANY.items() if c is not Concept.CASH}
    company[Concept.TOTAL_DEBT] = {2024: 400e6}
    fund = to_fundamentals(history(company), prices())
    assert (fund.debt, fund.cash) == (0.0, 0.0)
    assert "concept cash_and_sti missing" in fund.flags
    assert "concept current_assets missing" in fund.flags
    assert "concept total_debt missing" not in fund.flags
    assert any("total_debt" in f and "FY2025" in f and "set to 0" in f for f in fund.flags)
    assert any("capex_history" in f and "FY2016-FY2023" in f for f in fund.flags)
    assert "FY values: no 10-Q follows FY2025, which ends 2025-12-31" in fund.flags


def test_shares_come_from_net_income_and_eps_when_the_share_tag_is_missing():
    company = {c: v for c, v in SPLIT_COMPANY.items() if c is not Concept.DILUTED_SHARES}
    fund = to_fundamentals(history(company), prices())
    assert fund.shares == 200
    assert fund.pe_history == pytest.approx([10.0 * (fy - 2000) for fy in range(2016, 2025)] + [255.0])
    assert any("net income / diluted EPS" in f and "FY2016-FY2025" in f for f in fund.flags)


def test_a_share_count_of_0_is_missing_so_shares_come_from_net_income_and_eps():
    """Regression: CEG reports 0 diluted shares for FY2020-FY2021, the years before its spin-off."""
    company = SPLIT_COMPANY | {Concept.DILUTED_SHARES: SPLIT_COMPANY[Concept.DILUTED_SHARES] | {2025: 0.0}}
    fund = to_fundamentals(history(company), prices())
    assert fund.shares == 200
    assert any("net income / diluted EPS" in f and "FY2025" in f for f in fund.flags)


def test_a_price_in_another_currency_is_refused():
    with pytest.raises(DataError, match="price currency USD"):
        to_fundamentals(history(SPLIT_COMPANY, currency="TWD"), prices(currency="USD"))


def test_a_20f_filer_is_refused_even_in_the_price_currency():
    with pytest.raises(DataError, match="20-F"):
        to_fundamentals(history(SPLIT_COMPANY, form="20-F"), prices())


def test_mastercard_fixture_gives_the_fy2025_values_with_provenance():
    ma = parse_companyfacts(MA_FACTS, "MA", FACTS_URL.format(cik=MA_CIK), date(2026, 11, 29))
    fund = to_fundamentals(ma, prices())
    expected = {
        "shares": 906.0,
        "debt": 19000.0,
        "cash": 10566.0,
        "ocf": 17648.0,
        "fcf": 17648.0 - 489.0,
        "net_income": 14968.0,
        "eps_without_nri": 16.52,
    }
    assert {k: getattr(fund, k) for k in expected} == expected
    assert fund.book_per_share == pytest.approx(7737 / 906)
    urls = {s.url for s in fund.sources}
    assert FACTS_URL.format(cik=MA_CIK) in urls
    filing = "https://www.sec.gov/Archives/edgar/data/1141391/000114139126000013/0001141391-26-000013-index.htm"
    assert filing in urls
    assert all(s.accessed == date(2026, 11, 29) for s in fund.sources)
    assert any("CashAndCashEquivalentsAtCarryingValue only" in f for f in fund.flags)


def test_tsm_fixture_is_refused_as_a_20f_adr():
    tsm = parse_companyfacts(TSM_FACTS, "TSM", "https://data.sec.gov/test", date(2026, 11, 29))
    with pytest.raises(DataError, match="20-F"):
        to_fundamentals(tsm, prices(currency="TWD"))


def test_companyfacts_are_reused_for_7_days_then_fetched_again(sec):
    load_history("MA")
    assert len(sec.requests) == 2  # the ticker list and the company facts
    age(f"sec/CIK{MA_CIK:010d}.json.gz", timedelta(days=6))
    load_history("MA")
    assert len(sec.requests) == 2
    age(f"sec/CIK{MA_CIK:010d}.json.gz", timedelta(days=1, minutes=1))
    history = load_history("MA")
    assert [r.full_url for r, _ in sec.requests[2:]] == [FACTS_URL.format(cik=MA_CIK)]
    assert history.accessed == date.today()


def test_the_sic_code_is_cached_for_7_days_without_the_rest_of_the_submissions(sec):
    industry = load_industry(MA_CIK)
    assert (industry.sic, industry.description) == (7389, "Services-Business Services, NEC")
    assert industry.url == SUBMISSIONS_URL.format(cik=MA_CIK) and industry.accessed == date.today()
    entry = json.loads((cache.CACHE_DIR / f"sec/submissions/CIK{MA_CIK:010d}.json").read_text())
    assert entry["data"] == {"sic": "7389", "description": "Services-Business Services, NEC"}
    age(f"sec/submissions/CIK{MA_CIK:010d}.json", timedelta(days=6))
    load_industry(MA_CIK)
    assert len(sec.requests) == 1
    load_industry(MA_CIK, refresh=True)
    assert len(sec.requests) == 2


def test_an_empty_sic_code_gives_none(sec):
    sec.docs[SUBMISSIONS_URL.format(cik=MA_CIK)] = {"cik": "1141391", "sic": "", "sicDescription": ""}
    assert load_industry(MA_CIK).sic is None


def test_refresh_bypasses_the_cache(sec):
    load_history("MA")
    load_history("MA", refresh=True)
    assert len(sec.requests) == 4


NEW_YORK = ZoneInfo("America/New_York")


@pytest.fixture
def clock(monkeypatch) -> list[datetime]:
    """A fixed clock for the cache and for the prices. Set clock[0] to move the time."""
    now = [datetime(2026, 12, 1, 17, 0, tzinfo=NEW_YORK)]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now[0].astimezone(tz)

    monkeypatch.setattr(cache, "datetime", Clock)
    monkeypatch.setattr("lsea.data.prices.datetime", Clock)
    return now


def test_prices_are_reused_until_the_next_us_close_then_fetched_again(yahoo, clock):
    first = load_prices("TEST")  # Tuesday 17:00 New York time, after the close
    assert yahoo.calls == 1
    assert first.closes[-1] == (date(2026, 11, 27), 300.0)
    assert date(2026, 11, 26) not in {day for day, _ in first.closes}
    assert first.splits == [(date(2020, 6, 1), 2.0)] and first.currency == "USD"
    clock[0] = datetime(2026, 12, 2, 16, 0, tzinfo=NEW_YORK)  # Wednesday, before the close
    load_prices("TEST")
    assert yahoo.calls == 1
    clock[0] = datetime(2026, 12, 2, 16, 30, tzinfo=NEW_YORK)  # after the Wednesday close
    load_prices("TEST")
    assert yahoo.calls == 2


def test_prices_fetched_during_a_session_are_fetched_again_after_its_close(yahoo, clock):
    clock[0] = datetime(2026, 12, 2, 11, 46, tzinfo=NEW_YORK)  # 00:46 in Singapore on 2026-12-03
    load_prices("TEST")
    clock[0] = datetime(2026, 12, 2, 17, 0, tzinfo=NEW_YORK)
    load_prices("TEST")
    assert yahoo.calls == 2


def test_prices_are_fetched_again_after_1_day_also_without_a_close(yahoo, clock):
    clock[0] = datetime(2026, 12, 4, 17, 0, tzinfo=NEW_YORK)  # Friday, after the close
    load_prices("TEST")
    clock[0] = datetime(2026, 12, 5, 16, 0, tzinfo=NEW_YORK)  # Saturday
    load_prices("TEST")
    assert yahoo.calls == 1
    clock[0] = datetime(2026, 12, 5, 18, 0, tzinfo=NEW_YORK)
    load_prices("TEST")
    assert yahoo.calls == 2


@pytest.mark.parametrize(
    "now, close",
    [
        ((2026, 12, 1, 15, 0), (2026, 12, 1)),  # Tuesday during the session
        ((2026, 12, 1, 16, 14), (2026, 12, 1)),
        ((2026, 12, 1, 16, 15), (2026, 12, 2)),
        ((2026, 12, 4, 17, 0), (2026, 12, 7)),  # Friday after the close: Monday
        ((2026, 12, 5, 10, 0), (2026, 12, 7)),  # Saturday
    ],
)
def test_the_next_us_close_is_on_the_next_weekday_at_16_15_new_york_time(now, close):
    assert next_close(datetime(*now, tzinfo=NEW_YORK)) == datetime(*close, 16, 15, tzinfo=NEW_YORK)


def test_the_next_us_close_of_a_singapore_time():
    singapore = datetime(2026, 12, 3, 0, 46, tzinfo=ZoneInfo("Asia/Singapore"))
    assert next_close(singapore) == datetime(2026, 12, 2, 16, 15, tzinfo=NEW_YORK)


def test_prices_keep_the_daily_ohlcv_bars(yahoo):
    frame = year_end_frame()
    frame.loc[frame.index[-1], ["Open", "High", "Low", "Volume"]] = [290.0, 305.0, 288.0, math.nan]
    yahoo.frame = frame
    history = load_prices("TEST")
    assert history.bars[-1] == Bar(date(2026, 11, 27), 290.0, 305.0, 288.0, 300.0, 0.0)
    assert [(b.day, b.close) for b in history.bars] == history.closes


@pytest.mark.parametrize("day, kept", [("2099-01-02", False), ("2026-11-27", True)])
def test_the_bar_of_a_session_that_has_not_closed_is_left_out(yahoo, day, kept):
    session_day = pd.Timestamp(day, tz="America/New_York")
    if not kept:
        row = {"Open": [1.0], "High": [1.0], "Low": [1.0], "Close": [1.0], "Volume": [5.0], "Stock Splits": [0.0]}
        yahoo.frame = pd.concat([year_end_frame(), pd.DataFrame(row, index=pd.DatetimeIndex([session_day]))])
    session = {"start": session_day + pd.Timedelta(hours=9.5), "end": session_day + pd.Timedelta(hours=16)}
    yahoo.metadata = {"currency": "USD", "currentTradingPeriod": {"regular": session}}
    prices = load_prices("MSFT")
    assert prices.bars[-1].day == prices.closes[-1][0] == date(2026, 11, 27)


def test_a_cache_entry_without_bars_is_downloaded_again(yahoo):
    entry = {"currency": "USD", "closes": [["2026-11-27", 300.0]], "splits": []}
    path = cache.CACHE_DIR / "prices/TEST.json.gz"
    path.parent.mkdir(parents=True)
    path.write_bytes(
        gzip.compress(json.dumps({"fetched": datetime.now().astimezone().isoformat(), "data": entry}).encode())
    )
    history = load_prices("TEST")
    assert yahoo.calls == 1 and len(history.bars) == len(history.closes) > 1
    load_prices("TEST")
    assert yahoo.calls == 1


def test_two_writers_of_one_entry_do_not_share_a_temp_file(monkeypatch):
    """Writer B refreshes the entry between the write and the rename of writer A, as a second process can."""
    real_replace, calls = Path.replace, []

    def replace(self, target):
        calls.append(self.name)
        if len(calls) == 1:
            cache.cached("prices/X.json.gz", timedelta(days=1), True, lambda: "B")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", replace)
    assert cache.cached("prices/X.json.gz", timedelta(days=1), True, lambda: "A")[0] == "A"
    assert calls[0] != calls[1]
    assert cache.cached("prices/X.json.gz", timedelta(days=1), False, lambda: "C")[0] == "A"
    assert sorted(p.name for p in (cache.CACHE_DIR / "prices").iterdir()) == ["X.json.gz"]


@pytest.mark.parametrize(
    "body",
    [
        gzip.compress(b'{"fetched": "2026-12-03T00:00:00+08:00", "data": 1}')[:20],
        b"not gzip",
        gzip.compress(b"{"),
        gzip.compress(b'{"data": 1}'),
    ],
)
def test_a_damaged_cache_entry_is_fetched_again(body):
    path = cache.CACHE_DIR / "prices/X.json.gz"
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    assert cache.cached("prices/X.json.gz", timedelta(days=1), False, lambda: "new")[0] == "new"
    assert cache.cached("prices/X.json.gz", timedelta(days=1), False, lambda: "newer")[0] == "new"


def test_the_large_entries_are_gzip_files(sec, yahoo):
    load_history("MA")
    load_prices("TEST")
    for name in (f"sec/CIK{MA_CIK:010d}.json.gz", "prices/TEST.json.gz"):
        path = cache.CACHE_DIR / name
        assert path.read_bytes()[:2] == b"\x1f\x8b"
        assert set(json.loads(raw(path))) == {"fetched", "data"}
    assert not (cache.CACHE_DIR / f"sec/CIK{MA_CIK:010d}.json").exists()


def test_a_lower_case_symbol_uses_the_same_cache_entry(yahoo):
    assert load_prices("test").symbol == "TEST"
    load_prices("TEST")
    assert yahoo.calls == 1


def test_the_user_agent_goes_to_the_sec_but_never_into_the_cache(sec):
    history = load_history("MA")
    assert {r.get_header("User-agent") for r, _ in sec.requests} == {AGENT}
    files = [p for p in cache.CACHE_DIR.rglob("*") if p.is_file()]
    assert files and not any(AGENT.encode() in raw(p) for p in files)
    assert AGENT not in history.model_dump_json()


def test_the_user_agent_comes_from_the_env_file_when_the_variable_is_unset(sec, monkeypatch, tmp_path):
    monkeypatch.delenv("SEC_USER_AGENT")
    env = tmp_path / ".env"
    env.write_text("# comment\nOTHER=1\nSEC_USER_AGENT=File Agent file-agent@example.com\n")
    monkeypatch.setattr(edgar, "ENV_FILE", env)
    load_history("MA")
    assert sec.requests[0][0].get_header("User-agent") == "File Agent file-agent@example.com"


def test_no_user_agent_fails_before_any_request(sec, monkeypatch, tmp_path):
    monkeypatch.delenv("SEC_USER_AGENT")
    monkeypatch.setattr(edgar, "ENV_FILE", tmp_path / "missing.env")
    with pytest.raises(DataError, match="SEC_USER_AGENT"):
        load_history("MA")
    assert sec.requests == []


def test_sec_requests_stay_below_10_per_second(sec, monkeypatch):
    monkeypatch.setattr(edgar, "SEC_INTERVAL", 0.125)
    for _ in range(3):
        load_history("MA", refresh=True)
    times = [t for _, t in sec.requests]
    assert min(b - a for a, b in itertools.pairwise(times)) >= 0.1


def test_unknown_ticker_and_unknown_symbol_raise_data_error(sec, yahoo):
    with pytest.raises(DataError, match="not in the SEC ticker list"):
        load_history("NOPE")
    yahoo.frame = pd.DataFrame({"Close": [], "Stock Splits": []})
    with pytest.raises(DataError, match="no prices"):
        load_prices("NOPE")


class BrokenResponse(FakeResponse):
    """A response whose body read fails, as a slow or cut connection does."""

    error: ClassVar[Exception] = TimeoutError("The read operation timed out")

    def read(self, *args):
        raise BrokenResponse.error


@pytest.mark.parametrize("error", [TimeoutError("timed out"), http.client.IncompleteRead(b"{")])
def test_a_network_error_while_the_sec_body_is_read_is_a_data_error(sec, monkeypatch, error):
    monkeypatch.setattr(BrokenResponse, "error", error)
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout=None: BrokenResponse(b""))
    with pytest.raises(DataError, match=TICKERS_URL):
        load_history("MA")


def test_a_yahoo_error_is_a_data_error(yahoo, monkeypatch):
    def fail(self, **kwargs):
        raise RuntimeError("Too Many Requests. Rate limited.")

    monkeypatch.setattr(FakeTicker, "history", fail)
    with pytest.raises(DataError, match="Yahoo Finance: RuntimeError: Too Many Requests"):
        load_prices("TEST")


def test_closes_without_a_complete_bar_are_a_data_error(yahoo):
    frame = year_end_frame()
    frame["Open"] = math.nan
    yahoo.frame = frame
    with pytest.raises(DataError, match="no complete daily bar"):
        load_prices("TEST")


def test_companyfacts_without_a_currency_unit_are_a_data_error():
    with pytest.raises(DataError, match="no currency unit"):
        parse({"WeightedAverageNumberOfDilutedSharesOutstanding": [fact(100, "2025-12-31", "2026-02-01")]}, "shares")


def test_cli_fundamentals_prints_fundamentals_json(sec, yahoo, capsys):
    assert main(["fundamentals", "MA"]) == 0
    fund = Fundamentals.model_validate_json(capsys.readouterr().out)
    assert (fund.ticker, fund.shares, fund.price) == ("MA", 906.0, 300.0)
    assert main(["fundamentals", "MA", "--refresh"]) == 0
    assert len(sec.requests) == 4 and yahoo.calls == 2


def test_cli_quality_prints_quality_json(sec, yahoo, capsys):
    assert main(["quality", "MA"]) == 0
    report = QualityReport.model_validate_json(capsys.readouterr().out)
    assert (report.ticker, report.fy, report.suggestion.business_type) == ("MA", 2025, "consistent_fcf")
    assert SUBMISSIONS_URL.format(cik=MA_CIK) in {s.url for s in report.sources}
    assert report.flags["share_dilution"].raised is False
    assert main(["quality", "MA", "--refresh"]) == 0
    assert len(sec.requests) == 6 and yahoo.calls == 2
    assert AGENT not in capsys.readouterr().out


def test_cli_fundamentals_reports_a_data_error_with_exit_code_1(sec, capsys):
    assert main(["fundamentals", "NOPE"]) == 1
    assert "not in the SEC ticker list" in capsys.readouterr().err


ROWS = [
    {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    {"cik_str": 1652044, "ticker": "GOOGL", "title": "Alphabet Inc."},
    {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"},
    {"cik_str": 896878, "ticker": "INTU", "title": "INTUIT INC."},
    {"cik_str": 1652044, "ticker": "GOOG", "title": "Alphabet Inc."},
    {"cik_str": 1067983, "ticker": "BRK-A", "title": "BERKSHIRE HATHAWAY INC"},
    {"cik_str": 1418121, "ticker": "APLE", "title": "Apple Hospitality REIT, Inc."},
    {"cik_str": 899051, "ticker": "ALL", "title": "ALLSTATE CORP"},
    {"cik_str": 899051, "ticker": "ALL-PH", "title": "ALLSTATE CORP"},
]


@pytest.mark.parametrize(
    "query, status, tickers",
    [
        ("intu", "ok", ["INTU"]),
        ("brk.b", "ok", ["BRK-B"]),
        ("Intuit", "ok", ["INTU"]),
        ("allstate corp", "ok", ["ALL"]),
        ("ALL-PH", "ok", ["ALL-PH"]),
        ("Apple", "ok", ["AAPL"]),
        ("Alphabet", "ambiguous", ["GOOGL", "GOOG"]),
        ("berkshire", "ambiguous", ["BRK-B", "BRK-A"]),
        ("apple hosp", "ok", ["APLE"]),
        ("Nonexistent Widgets", "not_found", []),
    ],
)
def test_resolve_a_ticker_or_a_company_name(query, status, tickers):
    result = resolve(query, ROWS)
    assert (result["status"], [m["ticker"] for m in result["matches"]]) == (status, tickers)


def test_the_resolve_command_prints_one_result_per_query(sec, capsys):
    assert main(["resolve", "mastercard", "MA", "nothing here"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [(r["query"], r["status"]) for r in out] == [
        ("mastercard", "ok"),
        ("MA", "ok"),
        ("nothing here", "not_found"),
    ]
    assert out[0]["matches"] == [{"ticker": "MA", "name": "Mastercard Inc", "cik": MA_CIK}]


def ten_q(val, end, days=None) -> dict:
    """A value of the 10-Q filed on 2026-10-22. days=None gives an instant (balance sheet) value."""
    return fact(val, end, "2026-10-22", form="10-Q", days=days)


FEES = {"NetFeeAmt": {"units": {"USD": [fact(1e6, "2026-06-03", "2026-06-03", form="S-1/A", days=None)]}}}
NEW_LISTING_FACTS = {
    "cik": MA_CIK,
    "entityName": "New Listing Corp",
    "facts": {
        "ffd": FEES,
        "us-gaap": {
            "CashAndCashEquivalentsAtCarryingValue": {
                "units": {"USD": [ten_q(900e6, "2025-12-31"), ten_q(5000e6, "2026-09-30")]}
            },
            "LongTermDebt": {"units": {"USD": [ten_q(2000e6, "2026-09-30")]}},
            "FinanceLeaseLiability": {"units": {"USD": [ten_q(350e6, "2025-12-31"), ten_q(300e6, "2026-09-30")]}},
            "WeightedAverageNumberOfDilutedSharesOutstanding": {
                "units": {"shares": [ten_q(400e6, "2026-09-30", days=272), ten_q(500e6, "2026-09-30", days=91)]}
            },
            "Revenues": {"units": {"USD": [ten_q(3000e6, "2026-09-30", days=91)]}},
        },
    },
}


def test_a_company_without_10k_facts_is_a_new_filer_with_the_values_of_its_latest_10q(sec):
    """SPCX on 2026-12-04: it listed in 2026-06 and has filed two 10-Qs, but no 10-K."""
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = NEW_LISTING_FACTS
    filer = load_history("MA")
    assert isinstance(filer, NewFiler)
    assert (filer.name, filer.currency) == ("New Listing Corp", "USD")
    assert {c: (f.value, f.end, f.form) for c, f in filer.quarter.items()} == {
        Concept.CASH: (5000e6, date(2026, 9, 30), "10-Q"),
        Concept.TOTAL_DEBT: (2000e6, date(2026, 9, 30), "10-Q"),
        Concept.DILUTED_SHARES: (500e6, date(2026, 9, 30), "10-Q"),  # the quarter, not the 9 months
        Concept.FINANCE_LEASES: (300e6, date(2026, 9, 30), "10-Q"),
    }


def test_finance_leases_of_a_later_period_end_do_not_set_the_10q_period_end(sec):
    tags = NEW_LISTING_FACTS["facts"]["us-gaap"] | {
        "FinanceLeaseLiability": {"units": {"USD": [ten_q(300e6, "2026-12-31")]}}
    }
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = NEW_LISTING_FACTS | {"facts": {"us-gaap": tags}}
    filer = load_history("MA")
    assert isinstance(filer, NewFiler)
    assert {c: f.end for c, f in filer.quarter.items()} == {
        Concept.CASH: date(2026, 9, 30),
        Concept.TOTAL_DEBT: date(2026, 9, 30),
        Concept.DILUTED_SHARES: date(2026, 9, 30),
    }
    fund = new_listing_fundamentals(filer, listing_prices())
    assert fund.debt == 2000.0 and not any("lease" in f for f in fund.flags)


def test_an_ifrs_new_filer_has_no_finance_lease_tag_and_gives_its_other_10q_values(sec):
    ifrs = {"Borrowings": {"units": {"EUR": [ten_q(700e6, "2026-09-30")]}}}
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = {"cik": MA_CIK, "entityName": "IFRS Corp", "facts": {"ifrs-full": ifrs}}
    filer = load_history("MA")
    assert isinstance(filer, NewFiler)
    assert {c: f.value for c, f in filer.quarter.items()} == {Concept.TOTAL_DEBT: 700e6}


def test_a_company_with_only_fee_facts_is_a_new_filer_without_10q_values(sec):
    """ANT on 2026-12-04: it listed in 2026-11. Its companyfacts hold only the fee facts of its S-1."""
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = {"cik": MA_CIK, "entityName": "Fee Only Corp", "facts": {"ffd": FEES}}
    filer = load_history("MA")
    assert isinstance(filer, NewFiler)
    assert (filer.name, filer.quarter, filer.currency) == ("Fee Only Corp", {}, None)


def test_10q_facts_without_cash_debt_or_shares_give_no_10q_values(sec):
    revenue = {"Revenues": NEW_LISTING_FACTS["facts"]["us-gaap"]["Revenues"]}
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = {"cik": MA_CIK, "entityName": "Sales Only", "facts": {"us-gaap": revenue}}
    filer = load_history("MA")
    assert isinstance(filer, NewFiler)
    assert (filer.quarter, filer.currency) == ({}, "USD")


def test_10k_facts_without_a_known_tag_are_a_data_error(sec):
    odd = {"SomeOtherTag": {"units": {"USD": [fact(1, "2025-12-31", "2026-02-01")]}}}
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = {"cik": MA_CIK, "entityName": "Odd Tags Corp", "facts": {"us-gaap": odd}}
    with pytest.raises(DataError, match="MA: SEC companyfacts for Odd Tags Corp .* has 10-K facts, but none for the"):
        load_history("MA")


LISTING_DAY = date(2026, 11, 27)


def listing_bars(n: int) -> list[Bar]:
    """n weekday bars that end on LISTING_DAY. Each bar goes from 99 to 101 and closes at 100."""
    days, d = [], LISTING_DAY
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return [Bar(day, 100.0, 101.0, 99.0, 100.0, 1000.0) for day in reversed(days)]


def listing_prices(n=120, first: date | None = None, currency="USD", splits=()) -> PriceHistory:
    """The prices of a new listing. first: one older close, as for a ticker that kept its history."""
    b = listing_bars(n)
    closes = [(x.day, x.close) for x in b]
    return PriceHistory(
        symbol="MA",
        currency=currency,
        url="https://finance.yahoo.com/quote/MA/history/",
        accessed=date(2026, 11, 29),
        closes=([(first, 50.0)] if first else []) + closes,
        splits=list(splits),
        bars=b,
    )


def filer(**changes) -> NewFiler:
    made = new_filer(NEW_LISTING_FACTS, "MA", "https://data.sec.gov/test", date(2026, 11, 29))
    assert made is not None
    return made.model_copy(update=changes)


def test_a_new_listing_is_outside_the_method_with_the_values_of_its_latest_10q():
    """A 2:1 split after the 10-Q doubles its share count, as for the closes."""
    p = listing_prices(splits=[(date(2026, 11, 2), 2.0)])
    fund = new_listing_fundamentals(filer(), p)
    assert (fund.price, fund.as_of, fund.shares, fund.debt, fund.cash) == (100.0, LISTING_DAY, 1000.0, 2300.0, 5000.0)
    assert (fund.fcf, fund.eps_without_nri, fund.pe_history, fund.margin_history) == (None, None, [], [])
    assert fund.flags == [
        (
            f"new listing: SEC companyfacts has no 10-K facts yet, and the first close is {p.closes[0][0]}. No method "
            "fits without 10-K history, so the stock is outside_method until the first 10-K."
        ),
        "shares, debt, and cash come from the 10-Q for the quarter that ends 2026-09-30: cash without long-term securities",
        "debt includes finance lease liabilities of 300",  # as for a 10-K: debt 2,000 + leases 300
    ]
    claims = [s.claim for s in fund.sources]
    assert claims[0] == "SEC EDGAR companyfacts for New Listing Corp (CIK 1141391)"
    assert claims[1] == "10-Q values: 10-Q filed 2026-10-22, read through companyfacts"
    assert claims[2] == f"Yahoo Finance close of MA, split-adjusted: 100.0 USD, {LISTING_DAY}"


def test_a_new_listing_without_a_10q_has_unknown_shares_debt_and_cash():
    fund = new_listing_fundamentals(filer(quarter={}, currency=None), listing_prices())
    assert (fund.shares, fund.debt, fund.cash) == (None, None, None)
    assert fund.flags[1:] == ["no 10-Q value for shares, debt, or cash yet: they are unknown"]
    assert len(fund.sources) == 2


def test_a_value_that_the_latest_10q_does_not_have_is_unknown_and_flagged():
    """Debt of an older period end does not mix into the latest quarter."""
    tags = NEW_LISTING_FACTS["facts"]["us-gaap"] | {"LongTermDebt": {"units": {"USD": [ten_q(2000e6, "2025-12-31")]}}}
    doc = NEW_LISTING_FACTS | {"facts": {"us-gaap": tags}}
    made = new_filer(doc, "MA", "https://data.sec.gov/test", date(2026, 11, 29))
    assert made is not None and Concept.TOTAL_DEBT not in made.quarter
    fund = new_listing_fundamentals(made, listing_prices())
    assert (fund.shares, fund.debt, fund.cash) == (500.0, None, 5000.0)
    assert fund.flags[-1] == "total_debt has no value in that 10-Q"


@pytest.mark.parametrize("days, refused", [(730, False), (731, True)])
def test_a_new_filer_with_closes_of_more_than_2_years_is_refused_as_a_holding_company_change(days, refused):
    """XOM on 2026-11-29: the ticker maps to a new holding company (CIK 2115436) that has filed only 10-Qs."""
    p = listing_prices(first=LISTING_DAY - timedelta(days=days))
    if not refused:
        assert new_listing_fundamentals(filer(), p).flags[0].startswith("new listing")
        return
    with pytest.raises(DataError, match="MA: no 10-K facts in SEC companyfacts for New Listing Corp .* closes since"):
        new_listing_fundamentals(filer(), p)


@pytest.mark.parametrize("n, refused", [(13, True), (14, False)])
def test_a_new_listing_needs_14_daily_bars_for_its_stop(n, refused):
    """ANT on 2026-12-04: 10 daily bars up to 2026-12-03."""
    if not refused:
        assert new_listing_fundamentals(filer(), listing_prices(n)).price == 100.0
        return
    with pytest.raises(DataError, match="MA: a new listing. It has 13 of the 14 daily bars that its stop needs"):
        new_listing_fundamentals(filer(), listing_prices(n))


def test_a_new_listing_that_reports_in_another_currency_is_refused():
    with pytest.raises(DataError, match="10-Q currency USD, price currency EUR"):
        new_listing_fundamentals(filer(), listing_prices(currency="EUR"))


def listing_frame() -> pd.DataFrame:
    """The Yahoo frame of listing_bars(120)."""
    b = listing_bars(120)
    index = pd.DatetimeIndex([x.day.isoformat() for x in b], tz="America/New_York")
    ohlc = {"Open": [x.open for x in b], "High": [x.high for x in b], "Low": [x.low for x in b]}
    rest = {"Close": [x.close for x in b], "Volume": [x.volume for x in b], "Stock Splits": [0.0] * len(b)}
    return pd.DataFrame(ohlc | rest, index=index)


def test_cli_gives_a_new_listing_its_fundamentals_quality_and_a_stop_managed_plan(sec, yahoo, capsys, tmp_path):
    sec.docs[FACTS_URL.format(cik=MA_CIK)] = NEW_LISTING_FACTS
    yahoo.frame = listing_frame()
    assert main(["fundamentals", "MA"]) == 0
    fund = Fundamentals.model_validate_json(capsys.readouterr().out)
    assert (fund.price, fund.shares) == (100.0, 500.0)
    assert main(["quality", "MA"]) == 0
    report = QualityReport.model_validate_json(capsys.readouterr().out)
    assert (report.fy, report.suggestion.business_type) == (None, BusinessType.OUTSIDE_METHOD)
    assert SUBMISSIONS_URL.format(cik=MA_CIK) in {s.url for s in report.sources}
    outside = {"business_type": "outside_method", "primary_method": None, "discount_rate": None}
    inputs = AnalystInputs.model_validate(json.loads((FIXTURES / "ma_inputs.json").read_text()) | outside)
    path = tmp_path / "analysis.json"
    path.write_text(analyze(fund, inputs).model_dump_json())
    assert main(["levels", "MA", "--analysis", str(path)]) == 0
    plan = LevelPlan.model_validate_json(capsys.readouterr().out)
    assert plan.mode is Mode.TRADE and plan.trade is not None
    assert {t.name: t.note for t in plan.thesis_exit}["revenue_and_ocf_fall"] == "no FinancialHistory"


class GzipResponse(io.BytesIO):
    headers: ClassVar[dict] = {"Content-Encoding": "gzip"}


def test_a_gzip_response_from_the_sec_is_decompressed(sec, monkeypatch):
    def gzipped(request, timeout=None):
        return GzipResponse(gzip.compress(json.dumps(sec.docs[request.full_url]).encode()))

    monkeypatch.setattr("urllib.request.urlopen", gzipped)
    assert load_history("MA").name == "Mastercard Incorporated"


@pytest.mark.parametrize(
    "error, text",
    [
        (urllib.error.HTTPError(TICKERS_URL, 404, "Not Found", hdrs=None, fp=None), "HTTP 404"),
        (urllib.error.URLError("Name or service not known"), "Name or service not known"),
    ],
)
def test_an_sec_http_or_connection_error_is_a_data_error(sec, monkeypatch, error, text):
    def fail(request, timeout=None):
        raise error

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(DataError, match=text):
        load_history("MA")


def test_companyfacts_without_us_gaap_or_ifrs_facts_are_a_data_error():
    doc = {"cik": 1, "entityName": "Test Co", "facts": {"dei": {"EntityCommonStockSharesOutstanding": {}}}}
    with pytest.raises(DataError, match="no us-gaap or ifrs-full facts"):
        parse_companyfacts(doc, "TEST", "https://data.sec.gov/test", date(2026, 11, 29))


def test_a_latest_fiscal_year_that_ends_more_than_490_days_ago_is_flagged_stale():
    old = {c: {fy: v for fy, v in ys.items() if fy <= 2024} for c, ys in SPLIT_COMPANY.items()}
    fund = to_fundamentals(history(old | {Concept.OCF: {2024: 900e6}}), prices())
    assert "stale: the latest values end 2024-12-31, 696 days before 2026-11-27" in fund.flags


def test_a_fiscal_year_that_ends_before_the_first_close_has_no_multiple():
    """A company that listed after some of its fiscal years ended, as after an IPO."""
    all_closes = prices()
    listed = all_closes.model_copy(update={"closes": [(d, c) for d, c in all_closes.closes if d.year >= 2022]})
    fund = to_fundamentals(history(SPLIT_COMPANY), listed)
    assert fund.pe_history == pytest.approx([220.0, 230.0, 240.0, 255.0])
    assert "pe_history has no value for FY2016-FY2021" in fund.flags


GAINS = {2024: 40e6, 2025: 40e6}  # before tax; after the 21% tax, 40 x 0.79 / 200 shares = 0.158 a share


def test_eps_without_nri_and_the_pe_history_leave_out_the_investment_gains_after_tax():
    fund = to_fundamentals(history(SPLIT_COMPANY | {Concept.INVESTMENT_GAINS: GAINS}), prices())
    plain = to_fundamentals(history(SPLIT_COMPANY), prices())
    assert fund.eps_without_nri == pytest.approx(1.0 - 0.158)
    assert fund.pe_history[:-2] == plain.pe_history[:-2]
    assert fund.pe_history[-2:] == pytest.approx([240.0 / 0.842, 255.0 / 0.842])
    assert fund.eps_growth == pytest.approx(0.842 ** (1 / 5) - 1)  # FY2020 EPS 1.0 has no gains
    # Net income 200 less the gains of 40 after tax, over revenue 1000.
    assert fund.margin_history[-3:] == pytest.approx([0.2, (200 - 31.6) / 1000, (200 - 31.6) / 1000])
    assert "eps_without_nri is diluted EPS less investment gains of 40 after a 21% tax. Other NRI stay" in fund.flags
    assert (
        "pe_history, eps_growth, and margin_history leave out investment gains after tax for FY2024-FY2025"
    ) in fund.flags
    assert not any("GAAP diluted EPS" in flag for flag in fund.flags)
    assert "eps_without_nri is GAAP diluted EPS: it includes non-recurring items" in plain.flags


def test_an_investment_loss_raises_eps_without_nri():
    fund = to_fundamentals(history(SPLIT_COMPANY | {Concept.INVESTMENT_GAINS: {2025: -40e6}}), prices())
    assert fund.eps_without_nri == pytest.approx(1.158)


def test_a_year_without_a_share_count_keeps_its_gaap_eps():
    """FY2016 has EPS and gains, but no diluted shares and no net income to derive them."""
    company = SPLIT_COMPANY | {
        Concept.INVESTMENT_GAINS: {2016: 40e6},
        Concept.DILUTED_SHARES: years(2017, 2019, 100e6) | years(2020, 2025, 200e6),
        Concept.NET_INCOME: years(2017, 2025, 200e6),
    }
    fund = to_fundamentals(history(company), prices())
    assert fund.pe_history[0] == to_fundamentals(history(SPLIT_COMPANY), prices()).pe_history[0]
    assert not any("leave out investment gains" in flag for flag in fund.flags)


def test_the_latest_investment_gains_are_ttm_after_a_10q():
    ttm = TTM | {Concept.INVESTMENT_GAINS: interim(30e6, 10e6)}
    company = history(SPLIT_COMPANY | {Concept.INVESTMENT_GAINS: GAINS}).model_copy(update={"interim": ttm})
    fund = to_fundamentals(company, prices())
    assert fund.eps_without_nri == pytest.approx(1.15 - (40 + 30 - 10) * 0.79 / 190)


@pytest.mark.parametrize(("total", "share"), [(2000e6, 0.25), (800e6, None), (None, None)])
def test_debt_and_cash_are_the_parent_share_when_noncontrolling_interests_own_most(total, share):
    """An up-C company: IBG, Inc. owns about 26% of IBG LLC, and the IBG LLC cash is in the consolidated cash."""
    company = SPLIT_COMPANY | ({Concept.TOTAL_EQUITY: {2025: total}} if total else {})
    fund = to_fundamentals(history(company), prices())
    assert (fund.debt, fund.cash) == ((400 * share, 100 * share) if share else (400, 100))
    flag = (
        "debt and cash are 25.0% of the consolidated values: the parent share of the equity. "
        "Noncontrolling interests own the rest"
    )
    assert (flag in fund.flags) is (share is not None)


def test_without_diluted_eps_there_is_no_gaap_eps_flag():
    no_eps = {c: v for c, v in SPLIT_COMPANY.items() if c is not Concept.EPS_DILUTED}
    fund = to_fundamentals(history(no_eps), prices())
    assert fund.shares == 200.0
    assert not any("GAAP diluted EPS" in flag for flag in fund.flags)


def test_a_year_with_only_one_part_of_a_sum_and_no_other_candidate_has_no_value():
    history = parse(
        {
            "LongTermDebt": [fact(1000, "2024-12-31", "2025-02-10", days=None)],
            "CommercialPaper": [fact(50, "2025-12-31", "2026-02-10", days=None)],
        }
    )
    assert 2025 not in values(history, Concept.TOTAL_DEBT)
