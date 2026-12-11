"""Tests for lsea.contract, lsea.analysis, and the lsea command line. Snapshots use made-up positions."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.cli import main
from lsea.contract import AnalystInputs, Fundamentals, HoldingsSnapshot, StockAnalysis
from lsea.valuation import Method

FIXTURES = Path(__file__).parent / "fixtures"
MA_FUND = json.loads((FIXTURES / "ma_fundamentals.json").read_text())
MA_INPUTS = json.loads((FIXTURES / "ma_inputs.json").read_text())


def inputs(**changes) -> AnalystInputs:
    return AnalystInputs.model_validate(MA_INPUTS | changes)


def test_mastercard_analysis_reproduces_the_three_screen_values():
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs())
    assert (round(result.bear, 2), round(result.base, 2), round(result.bull, 2)) == (559.91, 607.17, 719.28)
    # Price 573.85 / base 607.17 - 1 = -5.49%.
    assert round((result.price_to_value - 1) * 100, 2) == -5.49


def test_temporary_capex_uses_normalized_fcf_not_reported_fcf():
    fund = Fundamentals.model_validate(MA_FUND | {"fcf": 400, "ocf": 1000, "capex_history": [100, 100, 100, 100, 600]})
    temporary = analyze(fund, inputs(business_type="temporary_capex"))
    with_800 = analyze(Fundamentals.model_validate(MA_FUND | {"fcf": 800}), inputs())
    assert temporary.base == pytest.approx(with_800.base)


@pytest.mark.parametrize(
    ("stage2", "screen_discount_pct"),
    [(0.1722, -20.22), (0.095, 2.49), (0.12, -5.49)],
)
def test_price_to_value_matches_the_screen_discount(stage2, screen_discount_pct):
    base = {"stage1": 0.1565, "stage2": stage2, "stage3": 0.04}
    scenario = {"bear": base, "base": base, "bull": base}
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs(**scenario))
    assert round((result.price_to_value - 1) * 100, 2) == screen_discount_pct


def test_mastercard_analysis_has_grid_reverse_dcf_and_missing_secondary_data():
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs())
    assert round(result.sensitivity["values"][2][2], 2) == 607.17
    assert result.implied_growth == pytest.approx(0.1329, abs=0.0001)
    assert {v.method for v in result.secondary} == {
        Method.MEAN_PE,
        Method.MEAN_PS,
        Method.MEAN_PB,
        Method.NORMALIZED_PE,
        Method.PEG,
    }
    assert all(v.value is None and "missing" in v.note for v in result.secondary)


CYCLE = {
    "margin_history": [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50],
    "pe_history": [10, 12, -5, 14, 16, 18, 20, 22, 24, 100],
    "sales_per_share": 50.0,
}
CYCLICAL = {"business_type": "cyclical", "primary_method": "Normalized P/E", "discount_rate": None}


@pytest.mark.parametrize("method", ["Normalized P/E", "Mean P/B"])
def test_a_cyclical_uses_normalized_pe_or_mean_pb(method):
    assert inputs(**CYCLICAL | {"primary_method": method}).primary_method.value == method


@pytest.mark.parametrize("method", ["Mean P/E without NRI", "Mean P/S"])
def test_a_cyclical_cannot_use_a_multiple_of_current_earnings_or_sales(method):
    with pytest.raises(ValidationError, match="cyclical allows"):
        inputs(**CYCLICAL | {"primary_method": method})


def test_a_cyclical_gets_the_normalized_pe_range_and_a_note():
    result = analyze(Fundamentals.model_validate(MA_FUND | CYCLE), inputs(**CYCLICAL))
    assert (result.bear, result.base, result.bull) == pytest.approx((146.25, 247.5, 348.75))
    assert result.implied_growth is None and result.sensitivity is None
    assert any(
        "median net margin 27.5% x median P/E 18.0" in n
        and "The margin uses 10 years" in n
        and "latest net margin is 50.0%" in n
        for n in result.notes
    )
    assert Method.NORMALIZED_PE not in {v.method for v in result.secondary}


def test_normalized_pe_is_a_cross_check_for_other_methods():
    result = analyze(Fundamentals.model_validate(MA_FUND | CYCLE), inputs())
    assert secondary(result, Method.NORMALIZED_PE).value == pytest.approx(247.5)


def secondary(result: StockAnalysis, method: Method):
    return next(v for v in result.secondary if v.method is method)


def test_peg_cross_check_uses_the_historical_eps_growth():
    # PEG 1: value = growth 12 x EPS 20 = 240.
    result = analyze(Fundamentals.model_validate(MA_FUND | {"eps_without_nri": 20.0, "eps_growth": 0.12}), inputs())
    peg = secondary(result, Method.PEG)
    assert peg.value == pytest.approx(240.0)
    assert "12.0% a year" in peg.note and "history, not a forecast" in peg.note


def test_peg_cross_check_caps_the_growth_at_25_percent():
    result = analyze(Fundamentals.model_validate(MA_FUND | {"eps_without_nri": 20.0, "eps_growth": 0.95}), inputs())
    peg = secondary(result, Method.PEG)
    assert peg.value == pytest.approx(25 * 20.0)
    assert "95.0% a year" in peg.note and "capped at 25%" in peg.note


@pytest.mark.parametrize("changes", [{"eps_without_nri": 20.0, "eps_growth": -0.02}, {"eps_without_nri": 20.0}])
def test_peg_cross_check_has_no_value_without_positive_growth(changes):
    peg = secondary(analyze(Fundamentals.model_validate(MA_FUND | changes), inputs()), Method.PEG)
    assert peg.value is None and peg.note


BANK = {
    "business_type": "bank",
    "primary_method": "Mean P/B",
    "discount_rate": None,
    "bear": None,
    "base": None,
    "bull": None,
}


@pytest.mark.parametrize("before, noted", [(0.8, True), (1.0, True), (1.01, False)])
def test_an_expanded_mean_multiple_gives_a_note(before, noted):
    """A mean multiple of at least 1.3 times the mean of the 5 years before gives a note."""
    history = [9.0] + [before] * 5 + [1.1, 1.2, 1.3, 1.4, 1.5]
    fund = Fundamentals.model_validate(MA_FUND | {"book_per_share": 10.0, "pb_history": history})
    result = analyze(fund, inputs(**BANK))
    assert bool(result.notes) is noted
    if noted:
        assert result.notes[0].startswith(f"The mean P/B of the last 5 years (1.3) is {1.3 / before:.2f} times")
    pe = Fundamentals.model_validate(MA_FUND | {"eps_without_nri": 10.0, "pe_history": history})
    assert ("times the mean of the 5 years before" in secondary(analyze(pe, inputs()), Method.MEAN_PE).note) is noted


def test_the_expansion_test_needs_10_years_of_multiples():
    fund = Fundamentals.model_validate(MA_FUND | {"book_per_share": 10.0, "pb_history": [0.5, 1.1, 1.2, 1.3, 1.4, 1.5]})
    assert analyze(fund, inputs(**BANK)).notes == []


@pytest.mark.parametrize("rate", [0.0, 0.005, 0.01])
def test_a_discount_rate_of_1_percent_or_less_is_refused(rate):
    """The sensitivity grid goes 1 point below the rate, and a discounted value needs a rate above 0."""
    with pytest.raises(ValidationError, match="discount_rate"):
        AnalystInputs.model_validate(MA_INPUTS | {"discount_rate": rate})


def test_the_lowest_accepted_discount_rate_gives_a_full_analysis():
    analysis = analyze(
        Fundamentals.model_validate(MA_FUND), AnalystInputs.model_validate(MA_INPUTS | {"discount_rate": 0.011})
    )
    assert analysis.sensitivity is not None and min(analysis.sensitivity["discount_rates"]) > 0


def test_relative_method_and_outside_method_take_no_discount_rate():
    inputs(business_type="bank", primary_method="Mean P/B", discount_rate=None, bear=None, base=None, bull=None)
    inputs(business_type="outside_method", primary_method=None, discount_rate=None, bear=None, base=None, bull=None)


def test_relative_method_range_uses_lowest_mean_and_highest_multiple():
    fund = Fundamentals.model_validate(MA_FUND | {"book_per_share": 10.0, "pb_history": [9.0, 1.0, 1.2, 1.4, 1.3, 1.1]})
    bank = inputs(business_type="bank", primary_method="Mean P/B", discount_rate=None, bear=None, base=None, bull=None)
    result = analyze(fund, bank)
    assert (result.bear, result.base, result.bull) == pytest.approx((10.0, 12.0, 14.0))
    assert result.implied_growth is None and result.sensitivity is None


def test_outside_method_gives_no_value():
    result = analyze(
        Fundamentals.model_validate(MA_FUND),
        inputs(
            business_type="outside_method", primary_method=None, discount_rate=None, bear=None, base=None, bull=None
        ),
    )
    assert result.base is None and result.price_to_value is None


def test_analysis_rejects_a_ticker_mismatch():
    with pytest.raises(ValueError):
        analyze(Fundamentals.model_validate(MA_FUND | {"ticker": "V"}), inputs())


def test_the_expectation_of_a_dfcf_stock_is_the_implied_growth_of_the_method():
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs())
    x = result.expectation
    assert (x.flow_name, x.flow, x.rate, x.stage3) == ("fcf", 15763, 0.0579, 0.04)
    assert x.growth == pytest.approx(result.implied_growth)
    assert x.growth_after_sbc is None and x.notes == ["SBC is missing, so there is no growth after SBC."]


@pytest.mark.parametrize(
    ("price", "ratio"), [(None, "above 1"), (700.0, "below 1"), (800.0, "below 1"), ("bear", None), (500.0, None)]
)
def test_the_upside_downside_ratio_is_the_gain_to_bull_per_loss_to_bear(price, ratio):
    """MA: bear 559.91, bull 719.28, price 573.85. Above the bull value, the ratio is below 0. At the bear value or below it, no ratio."""
    first = analyze(Fundamentals.model_validate(MA_FUND), inputs())
    if price == "bear":
        price = first.bear
    a = analyze(Fundamentals.model_validate(MA_FUND | ({"price": price} if price else {})), inputs())
    if ratio is None:
        assert a.upside_downside is None
    else:
        assert a.upside_downside == pytest.approx((a.bull - a.price) / (a.price - a.bear))
        assert (a.upside_downside < 1) == (ratio == "below 1")


def test_sbc_as_a_cost_needs_more_growth_and_gives_a_lower_value():
    with_sbc = analyze(Fundamentals.model_validate(MA_FUND | {"sbc": 700}), inputs())
    smaller_fcf = analyze(Fundamentals.model_validate(MA_FUND | {"fcf": 15763 - 700}), inputs())
    assert with_sbc.base_after_sbc == pytest.approx(smaller_fcf.base)
    assert with_sbc.expectation.growth_after_sbc == pytest.approx(smaller_fcf.implied_growth)
    assert with_sbc.expectation.growth_after_sbc > with_sbc.expectation.growth


def test_a_mean_pe_stock_gets_the_fcf_expectation_at_the_default_rate():
    """A relative method has no implied growth of its own. The expectation uses 8% and 4% for years 11-20."""
    earnings = inputs(
        business_type="consistent_earnings",
        primary_method="Mean P/E without NRI",
        discount_rate=None,
        bear=None,
        base=None,
        bull=None,
    )
    pe = {"sbc": 700, "eps_without_nri": 15.0, "pe_history": [30.0, 35.0, 40.0]}
    result = analyze(Fundamentals.model_validate(MA_FUND | pe), earnings)
    at_8 = analyze(Fundamentals.model_validate(MA_FUND), inputs(discount_rate=0.08))
    assert result.implied_growth is None and result.base_after_sbc is None
    assert (result.expectation.rate, result.expectation.stage3) == (0.08, 0.04)
    assert result.expectation.growth == pytest.approx(at_8.implied_growth)
    assert result.expectation.growth_after_sbc is not None


@pytest.mark.parametrize(
    ("margins", "note"),
    [
        ([0.20] * 9 + [0.30], "The latest net margin of 30.0% is above the 10-year median of 20.0%."),
        ([0.20, 0.25, 0.30], "The latest net margin of 30.0% is above the 3-year median of 25.0%."),
        ([0.30] * 9 + [0.20], None),
        ([], None),
    ],
)
def test_mean_pe_notes_a_latest_net_margin_above_the_median(margins, note):
    """Mean P/E applies the mean multiple to the latest EPS. A margin above the median can be a peak."""
    earnings = inputs(
        business_type="consistent_earnings",
        primary_method="Mean P/E without NRI",
        discount_rate=None,
        bear=None,
        base=None,
        bull=None,
    )
    pe = {"eps_without_nri": 15.0, "pe_history": [30.0, 35.0, 40.0], "margin_history": margins}
    notes = analyze(Fundamentals.model_validate(MA_FUND | pe), earnings).notes
    peak = [n for n in notes if "net margin" in n]
    assert peak == ([] if note is None else [f"{note} The value assumes that this margin lasts."])


def test_the_mean_capex_expectation_uses_ocf_less_the_mean_capex_of_5_years():
    """A CapEx build-out lowers the FCF. With the 5-year mean CapEx, the price needs less growth."""
    build_out = {"fcf": 1000.0, "ocf": 9000.0, "capex_history": [9000.0, 1000.0, 2000.0, 3000.0, 4000.0, 8000.0]}
    x = analyze(Fundamentals.model_validate(MA_FUND | build_out), inputs()).expectation
    mean_capex = analyze(Fundamentals.model_validate(MA_FUND | {"fcf": 9000.0 - 3600.0}), inputs()).expectation
    assert x.growth_mean_capex == pytest.approx(mean_capex.growth)
    assert x.growth_mean_capex < x.growth


def test_a_bank_expectation_uses_net_income_and_no_sbc_step():
    book = {"net_income": 12000, "sbc": 700, "book_per_share": 10.0, "pb_history": [1.0, 1.2]}
    result = analyze(Fundamentals.model_validate(MA_FUND | book), inputs(**BANK))
    x = result.expectation
    assert (x.flow_name, x.flow, x.growth_after_sbc, x.notes) == ("net_income", 12000, None, [])
    assert x.growth_mean_capex is None
    assert x.growth is not None


@pytest.mark.parametrize(
    ("changes", "note"),
    [
        ({"fcf": -10.0, "sbc": 5.0}, "The FCF is missing or not positive"),
        ({"fcf": None}, "The FCF is missing or not positive"),
        ({"fcf": 600.0, "sbc": 700.0}, "The FCF after SBC is missing or not positive"),
        ({"debt": None}, "No implied growth: debt is missing."),
        ({"fcf": 1.0, "sbc": 0.0}, "No growth from -50% to 100% a year gives the price with the FCF."),
    ],
)
def test_an_expectation_without_a_growth_says_why(changes, note):
    outside = inputs(
        business_type="outside_method", primary_method=None, discount_rate=None, bear=None, base=None, bull=None
    )
    x = analyze(Fundamentals.model_validate(MA_FUND | changes), outside).expectation
    assert any(n.startswith(note) for n in x.notes)
    assert x.growth is None or x.growth_after_sbc is None


def test_sbc_above_the_flow_gives_no_value_after_sbc_and_a_note():
    result = analyze(Fundamentals.model_validate(MA_FUND | {"sbc": 20000}), inputs())
    assert result.base_after_sbc is None
    assert "SBC of 20,000 is at least the flow of 15,763: no value after SBC." in result.notes


def test_dni_20_has_no_value_after_sbc_because_net_income_deducts_it():
    financial = inputs(business_type="financial", primary_method="DNI-20")
    result = analyze(Fundamentals.model_validate(MA_FUND | {"net_income": 12000, "sbc": 700}), financial)
    assert result.base_after_sbc is None and result.expectation.flow_name == "net_income"


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"business_type": "bank"}, id="bank-cannot-use-dfcf"),
        pytest.param({"business_type": "outside_method"}, id="outside-method-needs-null-method"),
        pytest.param({"bear": None}, id="discounted-method-needs-scenarios"),
        pytest.param({"bear": {"stage1": 0.1565, "stage2": 0.13, "stage3": 0.04}}, id="bear-above-base"),
        pytest.param({"kill_criteria": []}, id="needs-kill-criteria"),
        pytest.param({"sources": []}, id="needs-sources"),
        pytest.param({"intrinsic_value": 700.0}, id="agent-cannot-add-a-number-field"),
        pytest.param({"discount_rate": 0.0}, id="discount-rate-must-be-positive"),
        pytest.param({"discount_rate": None}, id="discounted-method-needs-a-discount-rate"),
        pytest.param(
            {"business_type": "bank", "primary_method": "Mean P/B", "bear": None, "base": None, "bull": None},
            id="relative-method-must-not-have-a-discount-rate",
        ),
    ],
)
def test_analyst_inputs_reject_rule_breaks(changes):
    with pytest.raises(ValidationError):
        inputs(**changes)


def snapshot(**changes) -> dict:
    data = {
        "as_of": "2026-01-02T10:00:00+08:00",
        "base_currency": "SGD",
        "net_liquidation": 4000.0,
        "total_cash": 100.0,
        "gross_position_value": 3900.0,
        "fx_to_base": {"USD": 1.3},
        "positions": [
            {
                "contract_id": 1,
                "symbol": "AAA",
                "kind": "us_stock",
                "quantity": 10,
                "currency": "USD",
                "market_price": 100.0,
                "market_value": 1000.0,
                "average_price": 90.0,
                "unrealized_pnl": 100.0,
            },
            {
                "contract_id": 2,
                "symbol": "BBB",
                "kind": "index_etf",
                "quantity": 20,
                "currency": "USD",
                "market_price": 50.0,
                "market_value": 1000.0,
                "average_price": 55.0,
                "unrealized_pnl": -100.0,
            },
            {
                "contract_id": 3,
                "symbol": "CCC",
                "kind": "sg_stock",
                "quantity": 100,
                "currency": "SGD",
                "market_price": 13.0,
                "market_value": 1300.0,
                "average_price": 12.0,
                "unrealized_pnl": 100.0,
            },
        ],
    }
    return data | changes


def test_snapshot_with_two_currencies_matches_the_broker_total():
    snap = HoldingsSnapshot.model_validate(snapshot())
    assert len(snap.positions) == 3


def test_snapshot_rejects_a_missing_fx_rate():
    with pytest.raises(ValidationError, match="no rate"):
        HoldingsSnapshot.model_validate(snapshot(fx_to_base={}))


def test_snapshot_rejects_a_copy_error_in_one_position():
    data = snapshot()
    data["positions"][0]["market_value"] = 10000.0
    with pytest.raises(ValidationError, match="quantity x price"):
        HoldingsSnapshot.model_validate(data)


def test_snapshot_rejects_a_total_that_does_not_match_the_broker():
    with pytest.raises(ValidationError, match="gross_position_value"):
        HoldingsSnapshot.model_validate(snapshot(gross_position_value=5000.0))


def test_cli_analyze_prints_a_valid_stock_analysis(capsys):
    code = main(
        [
            "analyze",
            "--fundamentals",
            str(FIXTURES / "ma_fundamentals.json"),
            "--inputs",
            str(FIXTURES / "ma_inputs.json"),
        ]
    )
    assert code == 0
    result = StockAnalysis.model_validate_json(capsys.readouterr().out)
    assert round(result.base, 2) == 607.17


def test_cli_analyze_discount_rate_override_changes_only_the_rate(tmp_path, capsys):
    args = [
        "analyze",
        "--fundamentals",
        str(FIXTURES / "ma_fundamentals.json"),
        "--inputs",
        str(FIXTURES / "ma_inputs.json"),
    ]
    assert main([*args, "--discount-rate", "0.0679"]) == 0
    result = StockAnalysis.model_validate_json(capsys.readouterr().out)
    assert result.inputs.discount_rate == 0.0679 and round(result.bull, 2) == 644.65
    assert result.inputs.base == AnalystInputs.model_validate(MA_INPUTS).base
    bank = tmp_path / "bank.json"
    bank.write_text(
        json.dumps(
            MA_INPUTS
            | {
                "business_type": "bank",
                "primary_method": "Mean P/B",
                "discount_rate": None,
                "bear": None,
                "base": None,
                "bull": None,
            }
        )
    )
    assert main(["analyze", "--fundamentals", args[2], "--inputs", str(bank), "--discount-rate", "0.08"]) == 1
    assert "uses no discount rate" in capsys.readouterr().err


def test_cli_us_stocks_lists_only_us_stocks_with_cost_and_ticker(tmp_path, capsys):
    data = snapshot()
    data["positions"].append(
        {
            "contract_id": 4,
            "symbol": "BRK B",
            "kind": "us_stock",
            "quantity": 1,
            "currency": "USD",
            "market_price": 500.0,
            "market_value": 500.0,
            "average_price": 450.0,
            "unrealized_pnl": 50.0,
        }
    )
    data["gross_position_value"] = 3900.0 + 500.0 * 1.3
    path_ = tmp_path / "holdings.json"
    path_.write_text(json.dumps(data))
    assert main(["us-stocks", str(path_)]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"symbol": "AAA", "ticker": "AAA", "cost": 90.0},
        {"symbol": "BRK B", "ticker": "BRK-B", "cost": 450.0},
    ]


def test_cli_check_snapshot_fails_with_exit_code_1(tmp_path, capsys):
    bad = tmp_path / "holdings.json"
    bad.write_text(json.dumps(snapshot(gross_position_value=5000.0)))
    assert main(["check-snapshot", str(bad)]) == 1
    assert "gross_position_value" in capsys.readouterr().err
