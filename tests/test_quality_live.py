"""Live check of the quality layer (plan phase P4): the known cases from the notes.

- ORCL fails the Debt/EBITDA gate (docs/stockoracle/stockoracle-notes.md:393).
- MU is cyclical (stockoracle-notes.md:391; docs/cheap-or-expensive/part-2-notes.md:189).
- MA passes the debt gates, and its FCF grows consistently (part-2-notes.md:128-129).
- JPM is a bank, and PGR is an insurer (part-2-notes.md:104-105).
These tests download from SEC EDGAR and Yahoo Finance, so the default test run leaves them out.
Run them with: uv run pytest -m live -s
"""

import pytest

from lsea.contract import BusinessType
from lsea.data.edgar import load_history, load_industry
from lsea.data.prices import load_prices
from lsea.quality import GateName, QualityReport, Status, assess

pytestmark = pytest.mark.live


def live_report(ticker: str) -> QualityReport:
    history = load_history(ticker, refresh=True)
    industry = load_industry(history.cik, refresh=True)
    report = assess(history, industry, load_prices(ticker, refresh=True).splits)
    gates = ", ".join(
        f"{name} {gate.status}" + (f" {gate.value:.2f}" if gate.value is not None else "")
        for name, gate in report.gates.items()
    )
    print(f"\n{ticker} FY{report.fy} SIC {industry.sic}: {report.suggestion.business_type}\n  gates: {gates}")
    for reason in report.suggestion.reasons:
        print(f"  reason: {reason}")
    return report


def test_orcl_fails_the_debt_to_ebitda_gate():
    gate = live_report("ORCL").gates[GateName.DEBT_TO_EBITDA]
    assert gate.status is Status.FAIL and gate.value > 3


def test_mu_is_suggested_as_cyclical():
    assert live_report("MU").suggestion.business_type is BusinessType.CYCLICAL


def test_ma_passes_the_gates_and_is_suggested_as_consistent_fcf():
    report = live_report("MA")
    assert {gate.status for gate in report.gates.values()} == {Status.PASS}
    assert report.suggestion.business_type is BusinessType.CONSISTENT_FCF


@pytest.mark.parametrize("ticker, expected", [("JPM", BusinessType.BANK), ("PGR", BusinessType.FINANCIAL)])
def test_banks_and_insurers_are_suggested_from_the_sic_code(ticker, expected):
    assert live_report(ticker).suggestion.business_type is expected
