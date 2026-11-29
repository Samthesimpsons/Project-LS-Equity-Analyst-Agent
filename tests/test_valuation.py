"""Tests for lsea.valuation.

Expected values come from the notes in docs/ or from hand calculation.
"""

import pytest

from lsea.valuation import (
    Balance,
    Growth,
    Method,
    ValuationInputError,
    dcf20,
    dfcf20,
    dfcf_terminal,
    dni20,
    mean_pb,
    mean_pe,
    mean_ps,
    normalized_fcf,
    normalized_pe,
    peg_value,
    psg_value,
    reverse_dcf,
    sensitivity_grid,
    value_range,
)

# Mastercard inputs. Source: docs/cheap-or-expensive/part-2-notes.md:158-171.
MA_FCF = 15763
MA_R = 0.0579
MA_BALANCE = Balance(debt=24643, cash=12097, shares=883)
MA_PRICE = 573.85  # docs/cheap-or-expensive/part-2-notes.md:147


def ma_growth(stage2: float) -> Growth:
    return Growth(stage1=0.1565, stage2=stage2, stage3=0.04)


@pytest.mark.parametrize(
    ("stage2", "expected"),
    [(0.1722, 719.28), (0.095, 559.91), (0.12, 607.17)],
)
def test_dfcf20_reproduces_the_stockoracle_mastercard_values(stage2, expected):
    result = dfcf20(MA_FCF, ma_growth(stage2), MA_R, MA_BALANCE)
    assert round(result.value, 2) == expected
    assert result.method == Method.DFCF_20
    assert result.inputs["flow"] == MA_FCF
    assert result.inputs["growth_stage2"] == stage2
    assert result.inputs["discount_rate"] == MA_R


def test_dcf20_and_dni20_use_the_dfcf20_engine_with_their_own_names():
    growth = ma_growth(0.1722)
    assert round(dcf20(MA_FCF, growth, MA_R, MA_BALANCE).value, 2) == 719.28
    assert round(dni20(MA_FCF, growth, MA_R, MA_BALANCE).value, 2) == 719.28
    assert dcf20(MA_FCF, growth, MA_R, MA_BALANCE).method == Method.DCF_20
    assert dni20(MA_FCF, growth, MA_R, MA_BALANCE).method == Method.DNI_20


def test_dfcf_terminal_adds_a_gordon_terminal_value_after_year_10():
    # Flat FCF of 100 for 10 years at r = 10%, then 2% growth forever.
    annuity = 100 * (1 - 1.1**-10) / 0.1
    terminal = 100 * 1.02 / (0.10 - 0.02) / 1.1**10
    expected = (annuity + terminal - 200 + 50) / 10
    result = dfcf_terminal(100, Growth(0.0, 0.0, 0.02), 0.10, Balance(debt=200, cash=50, shares=10))
    assert result.value == pytest.approx(expected)
    assert result.method == Method.DFCF_TERMINAL


def test_dfcf_terminal_rejects_terminal_growth_at_or_above_the_discount_rate():
    with pytest.raises(ValuationInputError):
        dfcf_terminal(100, Growth(0.05, 0.05, 0.08), 0.08, Balance(0, 0, 10))


def test_reverse_dcf_finds_the_growth_that_gives_the_price():
    g = reverse_dcf(MA_PRICE, MA_FCF, MA_R, 0.04, MA_BALANCE)
    assert g is not None
    value = dfcf20(MA_FCF, Growth(g, g, 0.04), MA_R, MA_BALANCE).value
    assert value == pytest.approx(MA_PRICE, abs=0.01)


def test_reverse_dcf_returns_none_when_the_price_is_outside_the_bracket():
    # Above the value at +100% growth.
    assert reverse_dcf(10_000_000, MA_FCF, MA_R, 0.04, MA_BALANCE) is None
    # Below the value at -50% growth (no debt, so that value is positive).
    assert reverse_dcf(0.01, MA_FCF, MA_R, 0.04, Balance(0, 0, 883)) is None


def test_sensitivity_grid_value_falls_with_rate_and_rises_with_growth():
    grid = sensitivity_grid(dfcf20, MA_FCF, ma_growth(0.1722), MA_R, MA_BALANCE)
    assert grid["discount_rates"] == pytest.approx([0.0479, 0.0529, 0.0579, 0.0629, 0.0679])
    assert grid["growth_shifts"] == pytest.approx([-0.03, -0.015, 0.0, 0.015, 0.03])
    values = grid["values"]
    assert len(values) == 5
    assert all(len(row) == 5 for row in values)
    assert round(values[2][2], 2) == 719.28
    for row in values:
        assert all(a < b for a, b in zip(row, row[1:]))
    for column in zip(*values):
        assert all(a > b for a, b in zip(column, column[1:]))


def test_value_range_runs_one_method_on_three_scenarios():
    result = value_range(
        dfcf20,
        MA_FCF,
        MA_R,
        MA_BALANCE,
        bear=ma_growth(0.095),
        base=ma_growth(0.12),
        bull=ma_growth(0.1722),
    )
    assert round(result.bear.value, 2) == 559.91
    assert round(result.base.value, 2) == 607.17
    assert round(result.bull.value, 2) == 719.28


def test_mean_pe_uses_the_last_5_years_only():
    # The last 5 P/E values: 20, 22, 24, 26, 28. Mean = 24. 24 x 5.00 = 120.
    result = mean_pe([90, 80, 20, 22, 24, 26, 28], 5.0)
    assert result.value == pytest.approx(120.0)
    assert result.method == Method.MEAN_PE
    assert result.inputs["mean_pe"] == pytest.approx(24.0)


def test_mean_ps_uses_all_years_when_fewer_than_5():
    # Mean of 4, 5, 6 = 5. 5 x 10.00 = 50.
    assert mean_ps([4.0, 5.0, 6.0], 10.0).value == pytest.approx(50.0)


# Net margins and P/E of 10 years. Median margin 27.5%; quartiles (inclusive) 16.25% and 38.75%.
MARGINS = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
PE = [10, 12, -5, 14, 16, 18, 20, 22, 24, 100]  # a loss year has no P/E; the median of the 9 others is 18


def test_normalized_pe_uses_the_median_margin_and_the_median_positive_pe():
    rng = normalized_pe(MARGINS, PE, 50.0)
    assert rng.base.method is Method.NORMALIZED_PE
    assert rng.base.value == pytest.approx(0.275 * 50 * 18)  # 247.5
    assert rng.bear.value == pytest.approx(0.1625 * 50 * 18)  # lower-quartile margin
    assert rng.bull.value == pytest.approx(0.3875 * 50 * 18)  # upper-quartile margin
    assert rng.base.inputs == {"margin": pytest.approx(0.275), "pe": 18, "years": 10, "pe_years": 9,
                               "sales_per_share": 50.0}


def test_normalized_pe_uses_the_last_10_years_only():
    assert normalized_pe([0.9, 0.9, *MARGINS], [1, 1, *PE], 50.0).base.value == pytest.approx(247.5)


@pytest.mark.parametrize(
    "margins, pe, message",
    [
        pytest.param(MARGINS[:6], PE, "7 years", id="six-margin-years"),
        pytest.param(MARGINS, [10, 12, 14, 16, -1, -1, -1, -1, -1, -1], "5 positive", id="four-positive-pe"),
        pytest.param([-0.2, -0.1, -0.05, 0.01, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1], PE, "mean P/B",
                     id="three-loss-years"),
    ],
)
def test_normalized_pe_needs_a_cycle_of_data_and_profits(margins, pe, message):
    with pytest.raises(ValuationInputError, match=message):
        normalized_pe(margins, pe, 50.0)


def test_mean_pb():
    # Mean of 1.2, 1.3, 1.4, 1.3, 1.3 = 1.3. 1.3 x 50.00 = 65.
    assert mean_pb([1.2, 1.3, 1.4, 1.3, 1.3], 50.0).value == pytest.approx(65.0)


def test_peg_value_is_the_price_at_peg_1():
    # Fair P/E = 12 (growth of 12%). 12 x 5.00 = 60.
    assert peg_value(5.0, 0.12).value == pytest.approx(60.0)


def test_psg_value_is_the_price_at_psg_1():
    # Fair P/S = 10 (growth of 10%). 10 x 20.00 = 200.
    assert psg_value(20.0, 0.10).value == pytest.approx(200.0)


def test_normalized_fcf_subtracts_the_mean_capex_of_the_last_5_years():
    # The last 5 CapEx values: 100, 100, 100, 100, 600. Mean = 200. 1000 - 200 = 800.
    assert normalized_fcf(1000, [50, 300, 100, 100, 100, 100, 600]) == pytest.approx(800.0)


GROWTH = Growth(0.10, 0.08, 0.03)
BALANCE = Balance(debt=100, cash=50, shares=10)
NO_SHARES = Balance(debt=100, cash=50, shares=0)
NEGATIVE_SHARES = Balance(debt=100, cash=50, shares=-5)


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: dcf20(0, GROWTH, 0.08, BALANCE), id="dcf20-zero-ocf"),
        pytest.param(lambda: dfcf20(-1, GROWTH, 0.08, BALANCE), id="dfcf20-negative-fcf"),
        pytest.param(lambda: dni20(-1, GROWTH, 0.08, BALANCE), id="dni20-negative-net-income"),
        pytest.param(lambda: dfcf_terminal(0, GROWTH, 0.08, BALANCE), id="terminal-zero-fcf"),
        pytest.param(lambda: dcf20(100, GROWTH, 0.08, NO_SHARES), id="dcf20-zero-shares"),
        pytest.param(lambda: dfcf20(100, GROWTH, 0.08, NO_SHARES), id="dfcf20-zero-shares"),
        pytest.param(lambda: dni20(100, GROWTH, 0.08, NEGATIVE_SHARES), id="dni20-negative-shares"),
        pytest.param(lambda: dfcf_terminal(100, GROWTH, 0.08, NO_SHARES), id="terminal-zero-shares"),
        pytest.param(lambda: dfcf20(100, GROWTH, 0.0, BALANCE), id="dfcf20-zero-rate"),
        pytest.param(lambda: mean_pe([20] * 5, 0), id="mean-pe-zero-eps"),
        pytest.param(lambda: mean_pe([20, -15, 20, 20, 20], 5.0), id="mean-pe-loss-year"),
        pytest.param(lambda: mean_pe([], 5.0), id="mean-pe-empty-history"),
        pytest.param(lambda: mean_ps([5] * 5, -1), id="mean-ps-negative-sales"),
        pytest.param(lambda: mean_pb([1.3] * 5, -10), id="mean-pb-negative-book"),
        pytest.param(lambda: normalized_pe(MARGINS, PE, 0.0), id="normalized-pe-zero-sales"),
        pytest.param(lambda: peg_value(-2.0, 0.12), id="peg-negative-eps"),
        pytest.param(lambda: peg_value(5.0, 0.0), id="peg-zero-growth"),
        pytest.param(lambda: psg_value(0.0, 0.10), id="psg-zero-sales"),
        pytest.param(lambda: psg_value(20.0, -0.05), id="psg-negative-growth"),
        pytest.param(lambda: normalized_fcf(1000, []), id="normalized-empty-capex"),
        pytest.param(lambda: normalized_fcf(1000, [-100] * 5), id="normalized-negative-capex"),
        pytest.param(lambda: reverse_dcf(500, -1, 0.08, 0.03, BALANCE), id="reverse-negative-fcf"),
        pytest.param(lambda: reverse_dcf(500, 100, 0.08, 0.03, NO_SHARES), id="reverse-zero-shares"),
        pytest.param(lambda: sensitivity_grid(dfcf20, 0, GROWTH, 0.08, BALANCE), id="grid-zero-fcf"),
        pytest.param(
            lambda: value_range(dfcf20, 100, 0.08, NO_SHARES, bear=GROWTH, base=GROWTH, bull=GROWTH),
            id="range-zero-shares",
        ),
    ],
)
def test_invalid_inputs_raise_instead_of_giving_a_value(call):
    with pytest.raises(ValuationInputError):
        call()
