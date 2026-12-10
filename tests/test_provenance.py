"""Tests for lsea.provenance, the BearCase model, and the validate and provenance commands."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from lsea.cli import main
from lsea.contract import BearCase
from lsea.provenance import _tokens, check

FIXTURES = Path(__file__).parent / "fixtures"
MA_INPUTS = json.loads((FIXTURES / "ma_inputs.json").read_text())
SOURCE = {"claim": "Q3 2026 earnings release", "url": "https://example.com/q3", "accessed": "2026-11-29"}


def bear(**changes) -> dict:
    data = {
        "ticker": "MA",
        "as_of": "2026-11-29",
        "verdict": "thesis_at_risk",
        "summary": "The price already implies strong growth.",
        "points": [
            {"claim": "The implied growth leaves little room for error.", "severity": "high"},
            {"claim": "Regulation can cut interchange fees.", "severity": "medium"},
            {"claim": "Stablecoins can take payment volume.", "severity": "low"},
        ],
    }
    return data | changes


def folder(tmp_path: Path, inputs: dict | None = None, bear_case: dict | None = None) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "analysis.json").write_text(
        json.dumps({"base": 607.1729, "price_to_value": 0.94513, "implied_growth": 0.13289, "price": 573.85})
    )
    (tmp_path / "fundamentals.json").write_text(json.dumps({"fcf": 15763.0, "debt": 24643.0, "shares": 883.0}))
    (tmp_path / "quality.json").write_text(
        json.dumps(
            {
                "ranks": {"growth": {"value": 0.147, "flag": True}},
                "suggestion": {
                    "reasons": ["FY2025 CapEx 91,447 against the mean 25,868 of FY2020-FY2024: a CapEx jump"]
                },
            }
        )
    )
    if inputs is not None:
        (tmp_path / "inputs.json").write_text(json.dumps(inputs))
    if bear_case is not None:
        (tmp_path / "bear.json").write_text(json.dumps(bear_case))
    return tmp_path


def statuses(tmp_path: Path, text: str, sources: list | None = None) -> dict[str, str]:
    inputs = MA_INPUTS | {"variant_view": text, "sources": sources or MA_INPUTS["sources"]}
    return {f.text: f.status for f in check(folder(tmp_path, inputs)) if f.field == "variant_view"}


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("The base value is $607.17.", "$607.17"),
        ("The price implies 13.3% growth.", "13.3%"),
        ("The price implies 13% growth.", "13%"),
        ("The stock trades 5.5% below the base value.", "5.5%"),  # 1 - price_to_value
        ("FCF is 15.8 bn and debt is 24,643 million.", "15.8 bn"),
        ("Revenue grew 14.7% a year.", "14.7%"),
    ],
)
def test_numbers_from_the_engine_files_match_in_their_display_form(tmp_path, text, written):
    assert statuses(tmp_path, text)[written] == "matched"


def test_a_minus_sign_does_not_hide_a_number():
    assert [t[0] for t in _tokens("The stock fell -20% from cost.")] == ["20%"]


def test_a_number_inside_engine_text_matches(tmp_path):
    assert statuses(tmp_path, "The 5-year mean CapEx is 25,868 million.") == {"25,868 million": "matched"}


def test_the_analyst_text_inside_analysis_json_is_not_a_source(tmp_path):
    stage1 = f"{MA_INPUTS['base']['stage1'] * 100:.2f}%"
    inputs = MA_INPUTS | {"variant_view": f"Management guides 18% growth; my base is {stage1}."}
    f = folder(tmp_path, inputs)
    analysis = json.loads((f / "analysis.json").read_text()) | {"inputs": inputs}
    (f / "analysis.json").write_text(json.dumps(analysis))
    found = {x.text: x.status for x in check(f) if x.field == "variant_view"}
    assert found == {"18%": "unmatched", stage1: "matched"}


def test_a_cited_number_matches_across_units(tmp_path):
    source = SOURCE | {"claim": "10-Q: long-term debt of 80,922 million at 2026-09-30"}
    assert statuses(tmp_path, "Debt rose to $80.9 billion.", [source]) == {"$80.9 billion": "cited"}


def test_a_number_from_nowhere_is_unmatched(tmp_path):
    assert statuses(tmp_path, "Management guides 18% growth.") == {"18%": "unmatched"}


def test_a_number_in_a_cited_source_claim_is_cited(tmp_path):
    source = SOURCE | {"claim": "Q3 2026 release: management guides 18% revenue growth"}
    assert statuses(tmp_path, "Management guides 18% growth.", [source]) == {"18%": "cited"}


def test_the_display_precision_sets_the_tolerance(tmp_path):
    # 13.4% stands for 13.35-13.45, and 13.289 is outside.
    assert statuses(tmp_path, "The price implies 13.4% growth.") == {"13.4%": "unmatched"}


@pytest.mark.parametrize(
    "text",
    [
        "Revenue and OCF fall 2 years in a row by FY2027.",
        "The next catalyst is the 2027-Q1 report on 2027-01-29.",
        "A 20-year model with 3 tranches over 5-year averages.",
        "Check the 50-day and 200-day averages in 2026.",
        "The notes select DFCF-20 over DNI-20.",
        "It beats the S&P 500 and the Nasdaq-100.",
        "See part-2-notes.md:101 and rules.md:42.",
    ],
)
def test_years_dates_spans_and_small_counts_are_not_checked(text):
    assert _tokens(text) == []


@pytest.mark.parametrize(
    "text",
    ["The 13F filings show funds sold.", "A 20-F filer and a 40-F filer.", "The 401(k) plan.", "Form 10-K405."],
)
def test_a_number_glued_to_a_form_or_plan_name_is_not_checked(text):
    assert _tokens(text) == []


@pytest.mark.parametrize(
    "text, written",
    [("A cut of 25bps.", "25"), ("Margin rose 120 (from a low base).", "120"), ("Sales of 5 B and 7B.", "5 B")],
)
def test_a_number_with_a_lower_case_suffix_or_a_space_is_still_checked(text, written):
    assert _tokens(text)[0][0] == written


def test_bear_points_and_their_sources_are_checked(tmp_path):
    case = bear()
    case["points"][1] = {"claim": "Fees can fall 30% under the new rule.", "severity": "medium"}
    case["points"][2] = {
        "claim": "Volume can fall 12.5% in a recession.",
        "severity": "low",
        "sources": [SOURCE | {"claim": "Analyst note: volume fell 12.5% in 2009"}],
    }
    found = {(f.field, f.text): f.status for f in check(folder(tmp_path, bear_case=case))}
    assert found == {("points[1].claim", "30%"): "unmatched", ("points[2].claim", "12.5%"): "cited"}


def test_bear_text_can_use_a_source_that_the_analyst_cited(tmp_path):
    inputs = MA_INPUTS | {"sources": [SOURCE | {"claim": "10-Q: nine-month OCF fell to 11,859 million"}]}
    case = bear(summary="OCF fell to 11,859 million in nine months.")
    found = {(f.file, f.field): f.status for f in check(folder(tmp_path, inputs, case))}
    assert found[("bear.json", "summary")] == "cited"


def test_bear_case_needs_three_points_and_a_known_verdict():
    BearCase.model_validate(bear())
    with pytest.raises(ValidationError):
        BearCase.model_validate(bear(points=bear()["points"][:2]))
    with pytest.raises(ValidationError):
        BearCase.model_validate(bear(verdict="sell"))
    with pytest.raises(ValidationError):
        BearCase.model_validate(bear(target_price=500.0))


def test_cli_validate_and_provenance_exit_codes(tmp_path, capsys):
    assert main(["validate", "inputs", str(FIXTURES / "ma_inputs.json")]) == 0
    bad = tmp_path / "bear.json"
    bad.write_text(json.dumps(bear(verdict="sell")))
    assert main(["validate", "bear", str(bad)]) == 1

    clean = folder(tmp_path / "clean", MA_INPUTS | {"variant_view": "The price implies 13.3% growth."})
    assert main(["provenance", str(clean)]) == 0
    dirty = folder(tmp_path / "dirty", MA_INPUTS | {"variant_view": "Management guides 18% growth."})
    assert main(["provenance", str(dirty)]) == 1
    assert "UNMATCHED inputs.json variant_view: 18%" in capsys.readouterr().out


def test_provenance_fails_on_a_folder_without_agent_files(tmp_path, capsys):
    (tmp_path / "engine_only").mkdir()
    (tmp_path / "engine_only" / "analysis.json").write_text("{}")
    assert main(["provenance", str(tmp_path / "engine_only")]) == 1
    assert main(["provenance", str(tmp_path / "missing")]) == 1
    assert "inputs.json" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["report", "{x}"],
        ["report", "{run}", "--previous", "{x}"],
        ["validate", "inputs", "{x}"],
        ["check-snapshot", "{x}"],
        ["us-stocks", "{x}"],
        ["analyze", "--fundamentals", "{x}", "--inputs", "{x}"],
    ],
)
def test_a_missing_path_is_a_clear_error_not_a_traceback(tmp_path, capsys, argv):
    run = tmp_path / "run"
    run.mkdir()
    args = [a.format(x=tmp_path / "missing", run=run) for a in argv]
    assert main(args) == 1
    assert "No such file or directory" in capsys.readouterr().err


def test_each_bullet_and_each_evidence_item_is_a_field_of_its_own(tmp_path):
    inputs = MA_INPUTS | {"variant_view": ["The price fits.", "Sales grow 31.7% a year."]}
    inputs["share_issues"] = ["An ATM program of $750 million."]
    point = {"claim": "Growth slows.", "evidence": ["Volume fell 6.2%."], "severity": "high"}
    findings = check(folder(tmp_path, inputs, bear(points=[point, *bear()["points"][1:]])))
    unmatched = {(f.file, f.field, f.text) for f in findings if f.status == "unmatched"}
    assert unmatched == {
        ("inputs.json", "variant_view[1]", "31.7%"),
        ("inputs.json", "share_issues[0]", "$750 million"),
        ("bear.json", "points[0].evidence[0]", "6.2%"),
    }
