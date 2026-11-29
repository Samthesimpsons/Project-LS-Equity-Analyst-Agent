"""Tests for lsea.contract, lsea.analysis, and the lsea command line.

The snapshot tests use made-up positions. Real holdings never go into tests.
"""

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


# --- analysis on the Mastercard fixture -------------------------------------------------


def test_mastercard_analysis_reproduces_the_three_screen_values():
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs())
    assert (round(result.bear, 2), round(result.base, 2), round(result.bull, 2)) == (559.91, 607.17, 719.28)
    # price_to_value uses the base value: 573.85 / 607.17 - 1 = -5.49% on the screen.
    assert round((result.price_to_value - 1) * 100, 2) == -5.49


def test_temporary_capex_uses_normalized_fcf_not_reported_fcf():
    # OCF 1000; last 5 CapEx 100, 100, 100, 100, 600 -> mean 200 -> normalized FCF 800.
    fund = Fundamentals.model_validate(
        MA_FUND | {"fcf": 400, "ocf": 1000, "capex_history": [100, 100, 100, 100, 600]}
    )
    temporary = analyze(fund, inputs(business_type="temporary_capex"))
    with_800 = analyze(Fundamentals.model_validate(MA_FUND | {"fcf": 800}), inputs())
    assert temporary.base == pytest.approx(with_800.base)


@pytest.mark.parametrize(
    ("stage2", "screen_discount_pct"),
    [(0.1722, -20.22), (0.095, 2.49), (0.12, -5.49)],
)
def test_price_to_value_matches_the_screen_discount(stage2, screen_discount_pct):
    # docs/cheap-or-expensive/part-2-notes.md:166-170: the screen shows price / value - 1.
    base = {"stage1": 0.1565, "stage2": stage2, "stage3": 0.04}
    scenario = {"bear": base, "base": base, "bull": base}
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs(**scenario))
    assert round((result.price_to_value - 1) * 100, 2) == screen_discount_pct


def test_mastercard_analysis_has_grid_reverse_dcf_and_missing_secondary_data():
    result = analyze(Fundamentals.model_validate(MA_FUND), inputs())
    assert round(result.sensitivity["values"][2][2], 2) == 607.17
    assert result.implied_growth == pytest.approx(0.1329, abs=0.0001)
    assert {v.method for v in result.secondary} == {Method.MEAN_PE, Method.MEAN_PS, Method.MEAN_PB}
    assert all(v.value is None and "missing" in v.note for v in result.secondary)


def test_relative_method_and_outside_method_take_no_discount_rate():
    inputs(business_type="bank", primary_method="Mean P/B", discount_rate=None, bear=None, base=None, bull=None)
    inputs(business_type="outside_method", primary_method=None, discount_rate=None, bear=None, base=None, bull=None)


def test_relative_method_range_uses_lowest_mean_and_highest_multiple():
    fund = Fundamentals.model_validate(
        MA_FUND | {"book_per_share": 10.0, "pb_history": [9.0, 1.0, 1.2, 1.4, 1.3, 1.1]}
    )
    bank = inputs(business_type="bank", primary_method="Mean P/B", discount_rate=None, bear=None, base=None, bull=None)
    result = analyze(fund, bank)
    # Last 5 years: 1.0, 1.2, 1.4, 1.3, 1.1. Mean 1.2.
    assert (result.bear, result.base, result.bull) == pytest.approx((10.0, 12.0, 14.0))
    assert result.implied_growth is None and result.sensitivity is None


def test_outside_method_gives_no_value():
    result = analyze(
        Fundamentals.model_validate(MA_FUND),
        inputs(business_type="outside_method", primary_method=None, discount_rate=None, bear=None, base=None, bull=None),
    )
    assert result.base is None and result.price_to_value is None


def test_analysis_rejects_a_ticker_mismatch():
    with pytest.raises(ValueError):
        analyze(Fundamentals.model_validate(MA_FUND | {"ticker": "V"}), inputs())


# --- analyst input rules ----------------------------------------------------------------


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"business_type": "bank"}, id="bank-cannot-use-dfcf"),
        pytest.param({"primary_method": "DFCF-Terminal"}, id="terminal-is-not-primary"),
        pytest.param({"primary_method": "PSG", "business_type": "unprofitable_growth"}, id="psg-is-not-primary"),
        pytest.param({"business_type": "outside_method"}, id="outside-method-needs-null-method"),
        pytest.param({"bear": None}, id="discounted-method-needs-scenarios"),
        pytest.param(
            {"bear": {"stage1": 0.1565, "stage2": 0.13, "stage3": 0.04}}, id="bear-above-base"
        ),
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


# --- holdings snapshot ------------------------------------------------------------------


def snapshot(**changes) -> dict:
    data = {
        "as_of": "2026-01-02T10:00:00+08:00",
        "base_currency": "SGD",
        "net_liquidation": 4000.0,
        "total_cash": 100.0,
        "gross_position_value": 3900.0,
        "fx_to_base": {"USD": 1.3},
        "positions": [
            {"contract_id": 1, "symbol": "AAA", "kind": "us_stock", "quantity": 10, "currency": "USD",
             "market_price": 100.0, "market_value": 1000.0, "average_price": 90.0, "unrealized_pnl": 100.0},
            {"contract_id": 2, "symbol": "BBB", "kind": "index_etf", "quantity": 20, "currency": "USD",
             "market_price": 50.0, "market_value": 1000.0, "average_price": 55.0, "unrealized_pnl": -100.0},
            {"contract_id": 3, "symbol": "CCC", "kind": "sg_stock", "quantity": 100, "currency": "SGD",
             "market_price": 13.0, "market_value": 1300.0, "average_price": 12.0, "unrealized_pnl": 100.0},
        ],
    }
    return data | changes


def test_snapshot_with_two_currencies_matches_the_broker_total():
    snap = HoldingsSnapshot.model_validate(snapshot())  # 1000*1.3 + 1000*1.3 + 1300 = 3900
    assert len(snap.positions) == 3


def test_snapshot_rejects_a_missing_fx_rate():
    with pytest.raises(ValidationError, match="no rate"):
        HoldingsSnapshot.model_validate(snapshot(fx_to_base={}))


def test_snapshot_rejects_a_copy_error_in_one_position():
    data = snapshot()
    data["positions"][0]["market_value"] = 10000.0  # one extra zero
    with pytest.raises(ValidationError, match="quantity x price"):
        HoldingsSnapshot.model_validate(data)


def test_snapshot_rejects_a_total_that_does_not_match_the_broker():
    with pytest.raises(ValidationError, match="gross_position_value"):
        HoldingsSnapshot.model_validate(snapshot(gross_position_value=5000.0))


# --- command line -----------------------------------------------------------------------


def test_cli_analyze_prints_a_valid_stock_analysis(capsys):
    code = main(["analyze", "--fundamentals", str(FIXTURES / "ma_fundamentals.json"),
                 "--inputs", str(FIXTURES / "ma_inputs.json")])
    assert code == 0
    result = StockAnalysis.model_validate_json(capsys.readouterr().out)
    assert round(result.base, 2) == 607.17


def test_cli_analyze_discount_rate_override_changes_only_the_rate(tmp_path, capsys):
    # Plan decision 10: the rules give a default rate; the user can set another one.
    args = ["analyze", "--fundamentals", str(FIXTURES / "ma_fundamentals.json"),
            "--inputs", str(FIXTURES / "ma_inputs.json")]
    assert main([*args, "--discount-rate", "0.0679"]) == 0
    result = StockAnalysis.model_validate_json(capsys.readouterr().out)
    assert result.inputs.discount_rate == 0.0679 and round(result.bull, 2) == 644.65  # fixture rate + 1 point
    assert result.inputs.base == AnalystInputs.model_validate(MA_INPUTS).base
    bank = tmp_path / "bank.json"
    bank.write_text(json.dumps(MA_INPUTS | {"business_type": "bank", "primary_method": "Mean P/B",
                                            "discount_rate": None, "bear": None, "base": None, "bull": None}))
    assert main(["analyze", "--fundamentals", args[2], "--inputs", str(bank), "--discount-rate", "0.08"]) == 1
    assert "uses no discount rate" in capsys.readouterr().err


def test_cli_us_stocks_lists_only_us_stocks_with_cost_and_ticker(tmp_path, capsys):
    # Plan decision 14: the holdings give the US stocks to analyze. ETFs and SG stocks are not analyzed.
    data = snapshot()
    data["positions"].append({"contract_id": 4, "symbol": "BRK B", "kind": "us_stock", "quantity": 1, "currency": "USD",
                              "market_price": 500.0, "market_value": 500.0, "average_price": 450.0,
                              "unrealized_pnl": 50.0})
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
