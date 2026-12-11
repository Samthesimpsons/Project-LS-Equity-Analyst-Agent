"""Tests for lsea.quality: debt gates, ranks, earnings flags, and the business-type suggestion."""

import json
import statistics
from datetime import date
from pathlib import Path

import pytest

from lsea.contract import BusinessType
from lsea.data.edgar import Concept, Fact, FinancialHistory, Industry, NewFiler, parse_companyfacts
from lsea.quality import (
    FlagName,
    GateName,
    Level,
    QualityReport,
    RankName,
    Status,
    assess,
    assess_new_filer,
    capital_returns,
    debt_gates,
    earnings_flags,
    quality_ranks,
    suggest_business_type,
)

YEARS = range(2016, 2026)
LATEST = 2025
OTHER = Industry(
    cik=1,
    sic=7372,
    description="Services-Prepackaged Software",
    url="https://data.sec.gov/submissions/CIK0000000001.json",
    accessed=date(2026, 11, 29),
)


def grow(start: float, rate: float = 0.12) -> dict[int, float]:
    return {fy: start * (1 + rate) ** (fy - YEARS[0]) for fy in YEARS}


def flat(value: float) -> dict[int, float]:
    return {fy: value for fy in YEARS}


def base() -> dict[Concept, dict[int, float]]:
    """A healthy company: revenue grows 12% a year, all margins are steady, and all gates pass."""
    revenue = grow(1000)

    def part(share: float) -> dict[int, float]:
        return {fy: v * share for fy, v in revenue.items()}

    return {
        Concept.REVENUE: revenue,
        Concept.OPERATING_INCOME: part(0.25),
        Concept.NET_INCOME: part(0.20),
        Concept.OCF: part(0.22),
        Concept.CAPEX: part(0.05),
        Concept.SBC: part(0.01),
        Concept.D_AND_A: part(0.03),
        Concept.INTEREST_EXPENSE: flat(10),
        Concept.TOTAL_DEBT: flat(300),
        Concept.CURRENT_ASSETS: flat(300),
        Concept.CURRENT_LIABILITIES: flat(200),
        Concept.TOTAL_ASSETS: flat(3000),
        Concept.EQUITY: flat(1000),
        Concept.DILUTED_SHARES: flat(100),
    }


def history(drop=(), **changes: dict[int, float | None]) -> FinancialHistory:
    """The base company with some values changed. A value None removes that year; drop removes concepts."""
    series = base()
    for name, years in changes.items():
        series[Concept(name)] = series.get(Concept(name), {}) | years
    for concept in drop:
        del series[concept]
    return FinancialHistory(
        ticker="TEST",
        cik=1,
        name="Test Co",
        taxonomy="us-gaap",
        currency="USD",
        url="https://data.sec.gov/test",
        accessed=date(2026, 11, 29),
        series={
            concept: [
                Fact(
                    fy=fy,
                    end=date(fy, 12, 31),
                    value=v * 1e6,
                    tag="us-gaap:Test",
                    form="10-K",
                    filed=date(fy + 1, 2, 15),
                    url="https://www.sec.gov/test",
                )
                for fy, v in sorted(years.items())
                if v is not None
            ]
            for concept, years in series.items()
        },
    )


def rising(falls=(), start: float = 100.0) -> dict[int, float]:
    """A series that rises by 10 each year, but falls by 5 in the years in falls."""
    values, v = {}, start
    for fy in YEARS:
        if fy != YEARS[0]:
            v += -5 if fy in falls else 10
        values[fy] = v
    return values


def test_the_base_company_passes_all_gates_with_the_measured_values():
    gates = debt_gates(history())
    assert {g.status for g in gates.values()} == {Status.PASS}
    revenue = 1000 * 1.12**9
    assert gates[GateName.CURRENT_RATIO].value == 1.5
    assert gates[GateName.DEBT_SERVICING].value == pytest.approx(10 / (0.22 * revenue))
    assert gates[GateName.INTEREST_COVERAGE].value == pytest.approx(0.25 * revenue / 10)
    assert gates[GateName.DEBT_TO_EBITDA].value == pytest.approx(300 / (0.28 * revenue))
    assert gates[GateName.DEBT_TO_EBITDA].inputs == pytest.approx(
        {"total_debt": 300, "operating_income": 0.25 * revenue, "d_and_a": 0.03 * revenue}
    )


@pytest.mark.parametrize("assets, status", [(101, Status.PASS), (100, Status.FAIL), (99, Status.FAIL)])
def test_current_ratio_passes_only_above_1(assets, status):
    gate = debt_gates(history(current_assets={LATEST: assets}, current_liabilities={LATEST: 100}))
    assert gate[GateName.CURRENT_RATIO].status is status
    assert gate[GateName.CURRENT_RATIO].value == assets / 100


@pytest.mark.parametrize("interest, status", [(29, Status.PASS), (30, Status.FAIL), (31, Status.FAIL)])
def test_debt_servicing_passes_only_below_30_percent(interest, status):
    gate = debt_gates(history(interest_expense={LATEST: interest}, ocf={LATEST: 100}))
    assert gate[GateName.DEBT_SERVICING].status is status
    assert gate[GateName.DEBT_SERVICING].value == interest / 100


def test_debt_servicing_fails_when_ocf_is_not_positive_and_passes_without_interest():
    negative = debt_gates(history(interest_expense={LATEST: 1}, ocf={LATEST: -50}))[GateName.DEBT_SERVICING]
    assert (negative.status, negative.value) == (Status.FAIL, None)
    free = debt_gates(history(interest_expense={LATEST: 0}))[GateName.DEBT_SERVICING]
    assert (free.status, free.value) == (Status.PASS, 0.0)


@pytest.mark.parametrize("income, status", [(301, Status.PASS), (300, Status.PASS), (299, Status.FAIL)])
def test_interest_coverage_passes_at_3_or_more(income, status):
    gate = debt_gates(history(operating_income={LATEST: income}, interest_expense={LATEST: 100}))
    assert gate[GateName.INTEREST_COVERAGE].status is status
    assert gate[GateName.INTEREST_COVERAGE].value == income / 100


def test_interest_coverage_passes_without_interest_expense():
    gate = debt_gates(history(interest_expense={LATEST: 0}))[GateName.INTEREST_COVERAGE]
    assert (gate.status, gate.value) == (Status.PASS, None)


@pytest.mark.parametrize("debt, status", [(299, Status.PASS), (300, Status.PASS), (301, Status.FAIL)])
def test_debt_to_ebitda_passes_at_3_or_less(debt, status):
    company = history(total_debt={LATEST: debt}, operating_income={LATEST: 80}, d_and_a={LATEST: 20})
    gate = debt_gates(company)[GateName.DEBT_TO_EBITDA]
    assert (gate.status, gate.value) == (status, debt / 100)


def test_debt_to_ebitda_fails_when_ebitda_is_not_positive_and_passes_without_debt():
    loss = debt_gates(history(operating_income={LATEST: -50}, d_and_a={LATEST: 20}))[GateName.DEBT_TO_EBITDA]
    assert (loss.status, loss.value) == (Status.FAIL, None)
    free = debt_gates(history(total_debt={LATEST: 0}))[GateName.DEBT_TO_EBITDA]
    assert (free.status, free.value) == (Status.PASS, 0.0)


@pytest.mark.parametrize(
    "concept, unknown",
    [
        (Concept.CURRENT_ASSETS, {GateName.CURRENT_RATIO}),
        (Concept.CURRENT_LIABILITIES, {GateName.CURRENT_RATIO}),
        (Concept.INTEREST_EXPENSE, {GateName.DEBT_SERVICING, GateName.INTEREST_COVERAGE}),
        (Concept.OCF, {GateName.DEBT_SERVICING}),
        (Concept.OPERATING_INCOME, {GateName.INTEREST_COVERAGE, GateName.DEBT_TO_EBITDA}),
        (Concept.D_AND_A, {GateName.DEBT_TO_EBITDA}),
        (Concept.TOTAL_DEBT, {GateName.DEBT_TO_EBITDA}),
    ],
)
def test_a_missing_concept_makes_its_gates_unknown_never_pass(concept, unknown):
    for company in (history(drop=[concept]), history(**{concept.value: {LATEST: None}})):
        gates = debt_gates(company)
        for name, gate in gates.items():
            if name in unknown:
                assert (gate.status, gate.value) == (Status.UNKNOWN, None)
                assert concept.value in gate.note and concept.value not in gate.inputs
            else:
                assert gate.status is Status.PASS


def test_the_base_company_ranks_high_on_each_rank():
    ranks = quality_ranks(history())
    assert {r: rank.level for r, rank in ranks.items()} == dict.fromkeys(RankName, Level.HIGH)
    assert ranks[RankName.GROWTH].measures["revenue"].value == pytest.approx(0.12)
    assert ranks[RankName.PROFITABILITY].measures["operating_margin"].value == pytest.approx(0.25)


@pytest.mark.parametrize(
    "falls, level",
    [
        ((), Level.HIGH),
        ((2020,), Level.HIGH),
        ((2020, 2022), Level.MEDIUM),
        ((2018, 2020, 2022), Level.LOW),
    ],
)
def test_predictability_counts_the_years_in_which_a_series_rises(falls, level):
    measure = quality_ranks(history(revenue=rising(falls)))[RankName.PREDICTABILITY].measures["revenue"]
    assert measure.level is level
    assert measure.value == (9 - len(falls)) / 9


def test_a_series_with_a_value_below_0_is_not_predictable():
    ranks = quality_ranks(history(operating_income={2019: -5}))
    assert ranks[RankName.PREDICTABILITY].measures["operating_income"].level is Level.LOW


def test_a_rank_is_the_lower_middle_level_of_its_known_measures():
    three = history(operating_income=rising((2020, 2022)), ocf=rising((2018, 2020, 2022)))
    assert quality_ranks(three)[RankName.PREDICTABILITY].level is Level.MEDIUM
    two = history(drop=[Concept.OPERATING_INCOME], ocf=rising((2018, 2020, 2022)))
    rank = quality_ranks(two)[RankName.PREDICTABILITY]
    assert rank.level is Level.LOW and rank.measures["operating_income"].level is Level.UNKNOWN


def test_a_rank_without_known_measures_is_unknown():
    short = history(**{c.value: {fy: None for fy in range(2016, 2022)} for c in base()})
    assert {name: rank.level for name, rank in quality_ranks(short).items()} == {
        RankName.PREDICTABILITY: Level.UNKNOWN,
        RankName.PROFITABILITY: Level.UNKNOWN,
        RankName.GROWTH: Level.UNKNOWN,
        RankName.FINANCIAL_STRENGTH: Level.HIGH,  # the gates need only the latest year
    }


@pytest.mark.parametrize(
    "income, level",
    [
        (121, Level.HIGH),
        (120, Level.HIGH),
        (80, Level.MEDIUM),
        (79, Level.LOW),
    ],
)
def test_roe_is_high_from_12_percent_and_medium_from_8_percent(income, level):
    measure = quality_ranks(history(net_income=flat(income)))[RankName.PROFITABILITY].measures["roe"]
    assert (measure.value, measure.level) == (income / 1000, level)


def test_roe_leaves_out_years_with_equity_at_or_below_0():
    measure = quality_ranks(history(equity={2019: -10}))[RankName.PROFITABILITY].measures["roe"]
    assert "median of 9 years" in measure.note and "FY2019" in measure.note


@pytest.mark.parametrize("rate, level", [(0.12, Level.HIGH), (0.07, Level.MEDIUM), (0.02, Level.LOW)])
def test_growth_is_the_yearly_growth_rate_over_the_window(rate, level):
    measure = quality_ranks(history(net_income=grow(100, rate)))[RankName.GROWTH].measures["net_income"]
    assert measure.value == pytest.approx(rate) and measure.level is level


def test_growth_from_a_loss_is_unknown_and_growth_into_a_loss_is_low():
    from_loss = quality_ranks(history(net_income={2016: -5}))[RankName.GROWTH].measures["net_income"]
    assert (from_loss.value, from_loss.level) == (None, Level.UNKNOWN)
    into_loss = quality_ranks(history(net_income={LATEST: -5}))[RankName.GROWTH].measures["net_income"]
    assert (into_loss.value, into_loss.level) == (None, Level.LOW)


def test_financial_strength_is_high_for_strong_gates_medium_for_weak_passes_low_for_fails():
    weak = history(current_assets={LATEST: 120}, current_liabilities={LATEST: 100})
    assert quality_ranks(weak)[RankName.FINANCIAL_STRENGTH].measures["current_ratio"].level is Level.MEDIUM
    failed = history(total_debt={LATEST: 10_000})
    measures = quality_ranks(failed)[RankName.FINANCIAL_STRENGTH].measures
    assert measures["debt_to_ebitda"].level is Level.LOW and measures["current_ratio"].level is Level.HIGH
    gone = history(drop=[Concept.TOTAL_DEBT])
    assert quality_ranks(gone)[RankName.FINANCIAL_STRENGTH].measures["debt_to_ebitda"].level is Level.UNKNOWN


def flags_of(splits=(), **changes):
    return earnings_flags(history(**changes), splits)


@pytest.mark.parametrize("sbc, raised", [(21, True), (20, False)])
def test_sbc_share_of_fcf_is_raised_above_20_percent(sbc, raised):
    flag = flags_of(ocf={LATEST: 150}, capex={LATEST: 50}, sbc={LATEST: sbc})[FlagName.SBC_SHARE_OF_FCF]
    assert (flag.raised, flag.value) == (raised, sbc / 100)
    assert flag.inputs["fcf"] == 100 and flag.inputs["sbc_adjusted_fcf"] == 100 - sbc


def test_sbc_share_is_raised_when_fcf_is_not_positive_and_unknown_without_sbc():
    flag = flags_of(ocf={LATEST: 50}, capex={LATEST: 60})[FlagName.SBC_SHARE_OF_FCF]
    assert (flag.raised, flag.value, flag.inputs["fcf"]) == (True, None, -10)
    gone = earnings_flags(history(drop=[Concept.SBC]), [])[FlagName.SBC_SHARE_OF_FCF]
    assert (gone.raised, gone.value) == (None, None) and "sbc" in gone.note


@pytest.mark.parametrize("income, raised", [(121, True), (120, False), (80, False)])
def test_accruals_ratio_is_raised_above_10_percent_of_mean_assets(income, raised):
    flag = flags_of(net_income={LATEST: income}, ocf={LATEST: 100}, total_assets={LATEST - 1: 100, LATEST: 300})[
        FlagName.ACCRUALS_RATIO
    ]
    assert (flag.raised, flag.value) == (raised, (income - 100) / 200)


def test_accruals_ratio_needs_the_total_assets_of_the_year_before():
    flag = flags_of(total_assets={LATEST - 1: None})[FlagName.ACCRUALS_RATIO]
    assert flag.raised is None and "total_assets_prior_year" in flag.note


@pytest.mark.parametrize("shares, raised", [(120, True), (105, False), (90, False)])
def test_share_dilution_is_raised_above_10_percent_in_5_years(shares, raised):
    flag = flags_of(diluted_shares={LATEST: shares})[FlagName.SHARE_DILUTION]
    assert flag.raised is raised and flag.value == pytest.approx(shares / 100 - 1)


def test_share_dilution_puts_old_counts_on_the_current_share_basis():
    flag = flags_of(splits=[(date(2023, 6, 1), 2.0)], diluted_shares={LATEST: 210})[FlagName.SHARE_DILUTION]
    assert flag.inputs == {"diluted_shares": 210, "diluted_shares_before": 200}
    assert flag.raised is False and flag.value == pytest.approx(0.05)


def test_share_dilution_is_unknown_without_split_data_or_without_the_old_count():
    no_splits = earnings_flags(history(), None)[FlagName.SHARE_DILUTION]
    assert no_splits.raised is None and "split" in no_splits.note
    no_count = flags_of(diluted_shares={LATEST - 5: None})[FlagName.SHARE_DILUTION]
    assert no_count.raised is None and "diluted_shares_before" in no_count.note


def test_a_share_count_of_0_is_unknown_not_a_division_by_0():
    """Regression: CEG reports 0 diluted shares for FY2020-FY2021, the years before its spin-off."""
    flag = flags_of(diluted_shares={LATEST - 5: 0})[FlagName.SHARE_DILUTION]
    assert flag.raised is None and "diluted_shares_before" in flag.note


@pytest.mark.parametrize("ocf, raised", [(129, True), (130, False)])
def test_fcf_conversion_is_raised_below_80_percent_of_net_income(ocf, raised):
    flag = flags_of(ocf={LATEST: ocf}, capex={LATEST: 50}, net_income={LATEST: 100})[FlagName.FCF_CONVERSION]
    assert (flag.raised, flag.value) == (raised, (ocf - 50) / 100)


def test_fcf_conversion_is_unknown_when_net_income_is_not_positive():
    flag = flags_of(net_income={LATEST: -10})[FlagName.FCF_CONVERSION]
    assert (flag.raised, flag.value) == (None, None) and "net income" in flag.note


@pytest.mark.parametrize("leases, status", [(2000, Status.PASS), (2100, Status.FAIL)])
def test_debt_to_ebitda_adds_finance_lease_liabilities_as_the_valuation_does(leases, status):
    """MSFT has 66.6 billion of finance leases. fundamentals.json debt includes them; the gate left them out."""
    gate = debt_gates(history(finance_leases={LATEST: leases}))[GateName.DEBT_TO_EBITDA]
    ebitda = 0.28 * grow(1000)[LATEST]
    assert gate.status is status and gate.value == pytest.approx((300 + leases) / ebitda)
    assert gate.inputs["finance_leases"] == leases and "finance lease" in gate.note
    assert "finance_leases" not in debt_gates(history())[GateName.DEBT_TO_EBITDA].inputs


def industry(sic: int | None, description: str = "") -> Industry:
    return OTHER.model_copy(update={"sic": sic, "description": description})


def suggest(company: FinancialHistory, sic: int | None = 7372) -> BusinessType:
    return suggest_business_type(company, industry(sic))[0]


def with_fcf(fcf: dict[int, float]) -> FinancialHistory:
    """A company with OCF that rises by 10 each year from 300, and the CapEx that gives this FCF."""
    ocf = rising(start=300)
    return history(ocf=ocf, capex={fy: ocf[fy] - v for fy, v in fcf.items()})


@pytest.mark.parametrize(
    "sic, expected",
    [
        (6021, BusinessType.BANK),
        (6022, BusinessType.BANK),
        (6036, BusinessType.BANK),
        (6331, BusinessType.FINANCIAL),
        (6199, BusinessType.FINANCIAL),
        (6324, BusinessType.FINANCIAL),
        (6798, BusinessType.CONSISTENT_FCF),
        (7389, BusinessType.CONSISTENT_FCF),
    ],
)
def test_bank_and_financial_sic_codes_come_before_the_data_rules(sic, expected):
    business_type, reasons = suggest_business_type(history(), industry(sic, "Test"))
    assert business_type is expected
    assert f"SIC {sic}" in reasons[0]


def test_without_a_sic_code_the_data_rules_still_run():
    for unknown in (None, industry(None)):
        business_type, reasons = suggest_business_type(history(), unknown)
        assert business_type is BusinessType.CONSISTENT_FCF
        assert reasons[0].startswith("SIC code unknown")


@pytest.mark.parametrize("falls, consistent", [((2020,), True), ((2018, 2021), False)])
def test_consistent_fcf_needs_fcf_to_rise_in_at_least_85_percent_of_the_years(falls, consistent):
    assert (suggest(with_fcf(rising(falls, start=150))) is BusinessType.CONSISTENT_FCF) is consistent


@pytest.mark.parametrize(
    "change, consistent",
    [
        ({2019: -1}, False),
        ({2016: -1}, False),
        ({2021: 100}, True),
        ({2021: 90}, False),
    ],
)
def test_consistent_fcf_needs_fcf_above_0_and_no_fall_of_more_than_half(change, consistent):
    assert (suggest(with_fcf(rising(start=150) | change)) is BusinessType.CONSISTENT_FCF) is consistent


@pytest.mark.parametrize("latest_jump, jump", [(1.6, True), (1.5, True), (1.49, False)])
def test_temporary_capex_needs_a_jump_of_1_5_times_the_mean_of_the_5_years_before(latest_jump, jump):
    company = history(ocf=rising(start=300), capex=flat(100) | {2021: 130, LATEST: 106 * latest_jump})
    business_type, reasons = suggest_business_type(company, OTHER)
    assert (business_type is BusinessType.TEMPORARY_CAPEX) is jump
    assert any("CapEx" in r and "106" in r for r in reasons)


def test_capex_of_0_after_5_years_of_0_is_no_jump():
    """Regression: 0 >= 1.5 x a mean of 0, so a company with no CapEx got temporary_capex."""
    capex = {fy: None for fy in range(2016, 2020)} | {fy: 0.0 for fy in range(2020, LATEST + 1)}
    business_type, reasons = suggest_business_type(history(ocf=rising((2023,), start=300), capex=capex), OTHER)
    assert business_type is not BusinessType.TEMPORARY_CAPEX
    assert "FY2025 CapEx 0 against the mean 0 of FY2020-FY2024: no CapEx jump (rule: 1.5x)" in reasons


def test_temporary_capex_gives_a_fallback_type_for_capex_that_does_not_level_off():
    """GOOG and MSFT on 2026-11-29: CapEx rises for 2 years or more, so temporary_capex does not fit."""
    company = history(ocf=rising(start=300), capex=flat(100) | {2021: 130, LATEST: 200})
    suggestion = assess(company, OTHER, splits=[]).suggestion
    assert suggestion.business_type is BusinessType.TEMPORARY_CAPEX
    assert suggestion.fallback is BusinessType.CONSISTENT_EARNINGS
    assert any(r.startswith("If CapEx does not level off") and "skips consistent_ocf" in r for r in suggestion.reasons)
    assert assess(history(), OTHER, splits=[]).suggestion.fallback is None


def test_temporary_capex_needs_consistent_ocf():
    ocf = rising((2018, 2020, 2022), start=300)
    company = history(ocf=ocf, capex=flat(100) | {2021: 130, LATEST: 200})
    assert suggest(company) is BusinessType.CONSISTENT_EARNINGS


def test_a_new_filer_has_unknown_gates_ranks_and_flags_and_is_outside_the_method():
    """SPCX and ANT on 2026-12-04: listed in 2026, with no 10-K yet."""
    filer = NewFiler(
        ticker="TEST",
        cik=1,
        name="Test Co",
        currency=None,
        url="https://data.sec.gov/test",
        accessed=date(2026, 12, 4),
        quarter={},
    )
    report = assess_new_filer(filer, OTHER)
    assert (report.ticker, report.name, report.fy) == ("TEST", "Test Co", None)
    assert set(report.gates) == set(GateName) and {g.status for g in report.gates.values()} == {Status.UNKNOWN}
    assert set(report.ranks) == set(RankName) and {r.level for r in report.ranks.values()} == {Level.UNKNOWN}
    assert set(report.flags) == set(FlagName) and {f.raised for f in report.flags.values()} == {None}
    assert report.suggestion.business_type is BusinessType.OUTSIDE_METHOD
    assert report.suggestion.reasons[0].startswith("No 10-K facts in SEC companyfacts yet")
    assert [s.url for s in report.sources] == ["https://data.sec.gov/test", OTHER.url]
    assert report.returns == {}


def test_an_ocf_loss_year_makes_a_company_cyclical():
    company = history(ocf=rising((2018, 2020, 2022), start=300) | {2019: -10}, capex=flat(10))
    business_type, reasons = suggest_business_type(company, OTHER)
    assert business_type is BusinessType.CYCLICAL
    assert any(r.startswith("OCF: below 0 in FY2019") for r in reasons)


@pytest.mark.parametrize(
    "losses, method", [((), "normalized P/E"), ((2017, 2019), "normalized P/E"), ((2017, 2019, 2021), "mean P/B")]
)
def test_a_cyclical_suggestion_names_the_method_from_the_loss_years(losses, method):
    company = history(net_income={fy: -5 for fy in losses}, **STEADY)
    business_type, reasons = suggest_business_type(company, industry(3312, "Steel Works"))
    assert business_type is BusinessType.CYCLICAL
    assert f"below 0 in {len(losses)} of 10 years" in reasons[-1] and f"use {method}" in reasons[-1]


def test_a_net_income_loss_year_alone_does_not_make_a_company_cyclical():
    """Regression: one-off GAAP charges (KO FY2017 tax charge) labeled 133 of 503 S&P 500 stocks cyclical."""
    company = history(net_income={2019: -20}, ocf=rising((2018, 2020, 2022), start=300), capex=flat(10))
    business_type, reasons = suggest_business_type(company, OTHER)
    assert business_type is BusinessType.CONSISTENT_EARNINGS
    assert any(r.startswith("net income: below 0 in FY2019") and "alone" in r for r in reasons)


@pytest.mark.parametrize("value_2021", [69, 70])
def test_a_net_income_fall_of_more_than_half_alone_does_not_make_a_company_cyclical(value_2021):
    income = rising(start=100) | {2021: value_2021}
    company = history(net_income=income, ocf=rising((2018, 2020, 2022), start=300), capex=flat(10))
    assert suggest(company) is not BusinessType.CYCLICAL


STEADY = {"ocf": rising((2018, 2020, 2022), start=300), "capex": flat(10)}


@pytest.mark.parametrize(
    "sic, cyclical",
    [
        (1000, True),
        (1499, True),
        (1500, False),
        (1311, True),
        (2911, True),
        (3312, True),
        (3523, True),
        (3531, True),
        (3674, True),
        (3711, True),
        (4512, True),
        (3675, False),
        (2834, False),
        (2080, False),
        (3576, False),
        (7372, False),
    ],
)
def test_a_cyclical_industry_makes_a_company_cyclical_without_a_swing(sic, cyclical):
    """A 10-year window can hold only the up-cycle: CAT, DE, and STLD show no swing in their last 5 years."""
    business_type, reasons = suggest_business_type(history(**STEADY), industry(sic, "Test"))
    assert business_type is (BusinessType.CYCLICAL if cyclical else BusinessType.CONSISTENT_EARNINGS)
    assert any(f"SIC {sic}" in r and "cyclical industry" in r for r in reasons) is cyclical


def test_consistent_fcf_comes_before_the_cyclical_industry():
    assert suggest(history(), sic=3674) is BusinessType.CONSISTENT_FCF


@pytest.mark.parametrize(
    "net_income_share, expected",
    [
        (0.20, BusinessType.CONSISTENT_OCF),
        (0.15, BusinessType.CONSISTENT_OCF),
        (0.14, BusinessType.CONSISTENT_EARNINGS),
        (0.30, BusinessType.CONSISTENT_EARNINGS),
    ],
)
def test_consistent_ocf_needs_ocf_from_0_8_to_1_5_times_net_income(net_income_share, expected):
    revenue = grow(1000)
    company = history(
        net_income={fy: v * net_income_share for fy, v in revenue.items()},
        capex=flat(150) | {2018: 300, 2021: 400},
    )
    business_type, reasons = suggest_business_type(company, OTHER)
    assert business_type is expected
    assert any(r.startswith("OCF / net income of FY2021-FY2025") for r in reasons)


@pytest.mark.parametrize(
    "change, expected",
    [
        ({}, BusinessType.CONSISTENT_EARNINGS),
        ({2019: -20}, BusinessType.CONSISTENT_EARNINGS),
        ({2022: -20}, BusinessType.OUTSIDE_METHOD),
        ({2023: 150}, BusinessType.OUTSIDE_METHOD),
        ({2021: 150}, BusinessType.OUTSIDE_METHOD),
        ({2021: None}, BusinessType.OUTSIDE_METHOD),
    ],
)
def test_consistent_earnings_needs_5_years_of_positive_net_income_with_no_large_fall(change, expected):
    company = history(net_income=change, ocf=rising((2018, 2020, 2022), start=300), capex=flat(10))
    business_type, reasons = suggest_business_type(company, OTHER)
    assert business_type is expected
    assert any(r.startswith("net income of FY2021-FY2025") for r in reasons)


def test_a_one_year_fall_of_more_than_half_in_ocf_is_a_large_swing():
    ocf = rising(start=300) | {2020: 170}
    assert suggest(history(ocf=ocf, capex=flat(10))) is not BusinessType.CYCLICAL
    ocf = rising(start=300) | {2020: 160}
    business_type, reasons = suggest_business_type(history(ocf=ocf, capex=flat(10)), OTHER)
    assert business_type is BusinessType.CYCLICAL
    assert any(r.startswith("OCF: fell more than 50% in FY2020") for r in reasons)


def test_consistent_fcf_comes_before_the_swing_test():
    company = history(net_income={2021: 1})
    assert suggest(company) is BusinessType.CONSISTENT_FCF


def test_assess_joins_all_parts_with_sources_and_survives_json():
    bank = industry(6021, "National Commercial Banks")
    report = assess(history(), bank, splits=[])
    assert report.fy == LATEST and report.suggestion.business_type is BusinessType.BANK
    assert set(report.gates) == set(GateName) and set(report.flags) == set(FlagName)
    assert [s.url for s in report.sources] == ["https://data.sec.gov/test", bank.url]
    assert any("FY2025 ends 2025-12-31" in n for n in report.notes)
    assert any("industrial companies" in n for n in report.notes)
    assert QualityReport.model_validate_json(report.model_dump_json()) == report


def test_roic_is_the_10_year_median_of_nopat_over_the_invested_capital():
    """Operating income is 25% of revenue, which grows 12% a year. Capital: debt 300 + equity 1000, no cash."""
    roic = capital_returns(history())["roic"]
    expected = statistics.median(0.25 * 1000 * 1.12**k * (1 - 0.21) / 1300 for k in range(10))
    assert roic.value == pytest.approx(expected) and roic.level is Level.HIGH
    assert roic.note == "median of 10 years, FY2016-FY2025; NOPAT = operating income x (1 - 21%)"


def test_cash_and_finance_leases_change_the_invested_capital():
    with_leases = capital_returns(history(finance_leases=flat(200), cash_and_sti=flat(500)))["roic"]
    expected = statistics.median(0.25 * 1000 * 1.12**k * (1 - 0.21) / 1000 for k in range(10))
    assert with_leases.value == pytest.approx(expected)


def test_incremental_roic_is_the_nopat_gain_over_the_capital_added_in_5_years():
    """Equity grows as fast as operating income, so the ratio is the NOPAT margin on the new equity."""
    step = capital_returns(history(equity=grow(1000)))["incremental_roic"]
    assert step.value == pytest.approx(0.25 * (1 - 0.21)) and step.level is Level.HIGH
    assert step.note.startswith("FY2020-FY2025: NOPAT +")


@pytest.mark.parametrize(
    ("changes", "roic_known", "note"),
    [
        ({}, True, "The capital did not grow, so no ratio"),
        ({"equity": {2020: None}}, True, "needs NOPAT and invested capital for FY2020 and FY2025"),
        ({"cash_and_sti": flat(1300)}, False, "The capital did not grow, so no ratio"),
    ],
)
def test_a_return_without_a_value_says_why(changes, roic_known, note):
    returns = capital_returns(history(**changes))
    step = returns["incremental_roic"]
    assert (step.value, step.level) == (None, Level.UNKNOWN) and note in step.note
    assert (returns["roic"].value is not None) is roic_known
    if not roic_known:
        assert returns["roic"].note == "0 years with NOPAT and a positive invested capital; a value needs 5"


def test_a_bank_has_no_roic_and_a_new_filer_has_no_returns():
    report = assess(history(), industry(6021, "National Commercial Banks"))
    assert {m.level for m in report.returns.values()} == {Level.UNKNOWN}
    assert all("Use ROE" in m.note for m in report.returns.values())
    assert set(assess(history(), OTHER).returns) == {"roic", "incremental_roic"}


def test_assess_without_industry_or_splits_keeps_those_parts_unknown():
    report = assess(history())
    assert len(report.sources) == 1
    assert report.flags[FlagName.SHARE_DILUTION].raised is None
    assert not any("industrial companies" in n for n in report.notes)


def test_mastercard_fixture_passes_the_gates_and_suggests_consistent_fcf():
    facts = json.loads((Path(__file__).parent / "fixtures" / "companyfacts_ma.json").read_text())
    ma = parse_companyfacts(facts, "MA", "https://data.sec.gov/test", date(2026, 11, 29))
    report = assess(ma, industry(7389, "Services-Business Services, NEC"), splits=[])
    assert report.fy == 2025
    assert {g.status for g in report.gates.values()} == {Status.PASS}
    assert report.gates[GateName.CURRENT_RATIO].value == pytest.approx(23558 / 22762)
    assert report.gates[GateName.DEBT_TO_EBITDA].value == pytest.approx(19000 / (18897 + 1143))
    assert report.suggestion.business_type is BusinessType.CONSISTENT_FCF
    assert report.flags[FlagName.ACCRUALS_RATIO].raised is False
    assert report.flags[FlagName.SHARE_DILUTION].value == pytest.approx(906 / 1006 - 1)


def test_current_ratio_is_unknown_without_current_liabilities():
    gate = debt_gates(history(current_liabilities={LATEST: 0}))[GateName.CURRENT_RATIO]
    assert (gate.status, gate.value) == (Status.UNKNOWN, None)


def test_fcf_conversion_is_unknown_without_ocf_and_names_it():
    flag = earnings_flags(history(drop=[Concept.OCF]), [])[FlagName.FCF_CONVERSION]
    assert (flag.raised, flag.value) == (None, None) and "ocf" in flag.note


def test_a_company_with_3_years_of_data_is_outside_the_method_and_each_rule_says_why():
    """A new 10-K filer has too few years for the growth, CapEx, and swing rules."""
    gone = {fy: None for fy in YEARS if fy < 2023}
    business_type, reasons = suggest_business_type(history(**{c.value: gone for c in base()}), OTHER)
    assert business_type is BusinessType.OUTSIDE_METHOD
    assert "FCF: 2 year pairs in the window; the rule needs 4" in reasons
    assert "CapEx jump unknown: the rule needs CapEx for FY2020-FY2025" in reasons
    assert "OCF: 3 years in the window; the swing rule needs 5" in reasons


def test_the_ocf_to_net_income_rule_is_unknown_when_net_income_sums_to_a_loss():
    income = {2021: 10, 2022: -50, 2023: 10, 2024: 10, 2025: 10}
    company = history(ocf=rising((2018, 2020, 2022), start=300), capex=flat(10), net_income=income)
    business_type, reasons = suggest_business_type(company, OTHER)
    assert business_type is BusinessType.OUTSIDE_METHOD
    assert "OCF / net income of FY2021-FY2025 unknown: the sum of net income is not positive" in reasons
