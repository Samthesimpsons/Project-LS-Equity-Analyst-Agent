"""Live check of the levels engine (plan phase P5) through the command line.

- MSFT and NVDA: zones and trend only (no StockAnalysis).
- MA: value levels from `lsea fundamentals MA`, `lsea analyze` with tests/fixtures/ma_inputs.json, and `lsea levels`.
These tests download from SEC EDGAR and Yahoo Finance, so the default test run leaves them out.
Run them with: uv run pytest -m live -s tests/test_levels_live.py
"""

from pathlib import Path

import pytest

from lsea.cli import main
from lsea.levels import LevelPlan, Mode

pytestmark = pytest.mark.live

FIXTURES = Path(__file__).parent / "fixtures"


def run(capsys, *argv: str) -> str:
    assert main(list(argv)) == 0, capsys.readouterr().err
    return capsys.readouterr().out


def show(result: LevelPlan) -> None:
    t = result.trend
    print(f"\n{result.ticker} {result.as_of}: close {result.close:.2f}, ATR {result.atr:.2f}, mode {result.mode}")
    high = f"{t.from_52w_high:+.1%}" if t.from_52w_high is not None else "n/a"
    rel = ", ".join(f"{r.window} {r.stock:+.1%} (SPY {r.benchmark:+.1%}, rel {r.relative:+.1%})" for r in t.returns)
    sma = ", ".join(f"SMA{d} {v:.2f} {'above' if t.above_sma[d] else 'below'}" for d, v in t.sma.items())
    print(f"  trend: from 52w high {high}; {rel}\n  {sma}\n  clear downtrend: {t.clear_downtrend} ({t.downtrend_note})")
    for z in result.zones:
        state = f"broken {z.broken_on}" if z.broken_on else "intact"
        print(f"  zone {z.bottom:.2f}-{z.top:.2f}: {len(z.touches)} touches ({z.strength}), "
              f"score {z.score:.2f}, last {z.touches[-1]}, {state}")
    if result.value:
        v = result.value
        print(f"  value: base {v.base:.2f}, bull {v.bull:.2f}, moat {v.moat}, MoS {v.margin_of_safety:.0%} "
              f"-> MoS price {v.mos_price:.2f}")
    for a in result.add_zones:
        print(f"  add zone {a.zone.bottom:.2f}-{a.zone.top:.2f} ({a.from_close:+.1%}), tranche {a.tranche:.2f}, "
              f"demand sign first: {a.needs_demand_sign}")
    if result.no_add_reason:
        print(f"  no add zone: {result.no_add_reason}")
    if result.value_exit:
        print(f"  value exit at {result.value_exit.price:.2f} ({result.value_exit.from_close:+.1%}), "
              f"reached: {result.value_exit.reached}")
    for trigger in result.thesis_exit + result.review:
        print(f"  {trigger.name}: {trigger.status} {trigger.values} {trigger.note}")


@pytest.mark.parametrize("ticker", ["MSFT", "NVDA"])
def test_zones_and_trend_without_an_analysis(ticker, capsys):
    result = LevelPlan.model_validate_json(run(capsys, "levels", ticker, "--refresh"))
    show(result)
    assert result.mode is Mode.PRICE_ONLY and result.add_zones == [] and len(result.trend.returns) == 2
    assert all(z.bottom < z.top for z in result.zones)


def test_ma_value_levels_from_the_fixture_inputs(capsys, tmp_path):
    fundamentals = tmp_path / "ma_fundamentals.json"
    fundamentals.write_text(run(capsys, "fundamentals", "MA", "--refresh"))
    analysis = tmp_path / "ma_analysis.json"
    analysis.write_text(run(capsys, "analyze", "--fundamentals", str(fundamentals),
                            "--inputs", str(FIXTURES / "ma_inputs.json")))
    result = LevelPlan.model_validate_json(run(capsys, "levels", "MA", "--analysis", str(analysis)))
    show(result)
    assert result.mode is Mode.INVESTMENT and result.value.moat == "wide"
    assert result.value.mos_price == pytest.approx(result.value.base * 0.85)
    assert bool(result.add_zones) != bool(result.no_add_reason)
