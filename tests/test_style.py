"""The bullet format of the agent text and the ASD-STE100 checks of lsea validate (plan decision 22)."""

import ast
import json
import re
from pathlib import Path

import mock_run
import pytest

from lsea.cli import main
from lsea.contract import MAX_WORDS, AnalystInputs, BearCase, BearPoint, sentences, style_problems

FIXTURES = Path(__file__).parent / "fixtures"
MA_INPUTS = json.loads((FIXTURES / "ma_inputs.json").read_text())
WORDS_21 = " ".join(["word"] * 20) + " end."


def bear_case(**changes) -> BearCase:
    points = [{"claim": f"Risk {i} can cut the value.", "severity": "low"} for i in range(3)]
    data = {
        "ticker": "MA",
        "as_of": "2026-12-10",
        "verdict": "thesis_holds",
        "summary": ["It holds."],
        "points": points,
    }
    return BearCase.model_validate(data | changes)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Sales rose. Costs fell.", ["Sales rose.", "Costs fell."]),
        ("It rose 1.5% in Q3. 2027 is next.", ["It rose 1.5% in Q3.", "2027 is next."]),
        ("U.S. stocks rose. ($5 billion) came in!", ["U.S. stocks rose.", "($5 billion) came in!"]),
        ("  One sentence without a stop  ", ["One sentence without a stop"]),
        ("", []),
    ],
)
def test_a_text_splits_into_sentences_at_a_stop_before_a_capital_a_digit_or_a_bracket(text, expected):
    assert sentences(text) == expected


def test_an_old_analyst_file_with_one_text_per_field_loads_as_one_bullet_per_sentence():
    old = AnalystInputs.model_validate(MA_INPUTS | {"method_reason": "First. Second.", "variant_view": "One view."})
    assert (old.method_reason, old.variant_view) == (["First.", "Second."], ["One view."])


def test_an_old_red_team_claim_splits_into_a_claim_and_its_evidence():
    point = BearPoint.model_validate({"claim": "Growth slows. Sales fell 5%. Costs rose.", "severity": "high"})
    assert (point.claim, point.evidence) == ("Growth slows.", ["Sales fell 5%.", "Costs rose."])
    new = BearPoint.model_validate({"claim": "Growth slows.", "evidence": ["Sales fell 5%."], "severity": "low"})
    assert new.evidence == ["Sales fell 5%."]
    assert BearPoint.model_validate({"claim": "Only one sentence.", "severity": "low"}).evidence == []


def test_the_fixture_and_a_short_red_team_file_meet_the_style_rules():
    assert style_problems(AnalystInputs.model_validate(MA_INPUTS)) == []
    assert style_problems(bear_case()) == []


def test_the_style_check_finds_each_rule_break_with_its_field():
    bad = AnalystInputs.model_validate(
        MA_INPUTS
        | {
            "method_reason": ["One.", "Two. Three. Four."],
            "variant_view": ["View."] * 7,
            "catalysts": [{"event": WORDS_21, "expected": "2027-Q1"}],
            "kill_criteria": ["Sales fall on secular headwinds."],
        }
    )
    assert style_problems(bad) == [
        "variant_view: 7 bullets (limit 6). Keep the most important ones.",
        f'catalysts[0].event: 21 words (limit {MAX_WORDS}): "{WORDS_21[:67]}..." Split it.',
        "method_reason[1]: 3 sentences (limit 2). Move the others to a new bullet.",
        "kill_criteria[0]: the idiom \"headwind\". Write the cause and its effect, for example 'higher rates cut sales'.",
        "kill_criteria[0]: the idiom \"secular\". Write 'long-term'.",
    ]


def test_a_red_team_claim_has_one_sentence_and_its_evidence_at_most_5_bullets():
    point = {"claim": "Growth slows.", "evidence": ["Fact."] * 6, "severity": "high"}
    two = {"claim": "Growth slows. Sales fell.", "evidence": [], "severity": "low"}
    problems = style_problems(bear_case(points=[point, two, two], summary=["Abc."] * 5))
    assert problems[:3] == [
        "summary: 5 bullets (limit 4). Keep the most important ones.",
        "points[0].evidence: 6 bullets (limit 5). Keep the most important ones.",
        "points[1].claim: 2 sentences (limit 1). Move the others to the evidence.",
    ]


def test_cli_validate_refuses_a_new_analyst_file_without_share_issues(tmp_path, capsys):
    """A file of an older run has no share_issues and still loads. A new agent file must have the field."""
    old = {k: v for k, v in MA_INPUTS.items() if k != "share_issues"}
    assert AnalystInputs.model_validate(old).share_issues is None
    path = tmp_path / "inputs.json"
    path.write_text(json.dumps(old))
    assert main(["validate", "inputs", str(path)]) == 1
    assert "share_issues is missing. Search the 10-Q, the 8-Ks, and the 424B and S-3 filings" in capsys.readouterr().err


def test_share_issues_follow_the_bullet_limit():
    issues = ["An ATM program of up to 5% of the shares."] * 5
    problems = style_problems(AnalystInputs.model_validate(MA_INPUTS | {"share_issues": issues}))
    assert problems == ["share_issues: 5 bullets (limit 4). Keep the most important ones."]


def test_cli_validate_prints_each_style_problem_and_fails(tmp_path, capsys):
    path = tmp_path / "inputs.json"
    path.write_text(json.dumps(MA_INPUTS | {"variant_view": [WORDS_21]}))
    assert main(["validate", "inputs", str(path)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("STYLE variant_view[0]: 21 words (limit 20)")
    assert out[-1] == "1 style problems (ASD-STE100, rules §8). Fix them, then run this command again."
    path.write_text(json.dumps(MA_INPUTS))
    assert main(["validate", "inputs", str(path)]) == 0
    assert capsys.readouterr().out == f"OK: {path} is a valid AnalystInputs\n"


def _code_texts(path: Path):
    """The string literals of a module without its docstrings, CSS, and JS. A formatted value is one word "X"."""
    tree = ast.parse(path.read_text())
    skip = {
        id(n.body[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.FunctionDef | ast.ClassDef) and n.body and isinstance(n.body[0], ast.Expr)
    }
    skip |= {
        id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) in ("CSS", "JS")
    }
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value
        elif isinstance(node, ast.JoinedStr):
            yield node.lineno, "".join(v.value if isinstance(v, ast.Constant) else "X" for v in node.values)


def test_each_sentence_that_the_code_writes_has_at_most_20_words():
    """The notes, rules, flags, and report text that the engine writes follow the limit of the agent text."""
    src = Path(__file__).parents[1] / "src" / "lsea"
    long = [
        f"{path.relative_to(src)}:{line}: {s}"
        for path in sorted(src.rglob("*.py"))
        for line, text in _code_texts(path)
        for s in sentences(" ".join(re.sub(r"<[^>]*>", " ", text).split()))
        if len(s.split()) > MAX_WORDS
    ]
    assert long == []


def test_the_agent_files_of_the_mock_run_meet_the_style_rules(tmp_path):
    """The preview shows the format that the agents must write."""
    run, _ = mock_run.build(tmp_path)
    for folder in sorted(p for p in run.iterdir() if (p / "bear.json").exists()):
        assert style_problems(AnalystInputs.model_validate_json((folder / "inputs.json").read_text())) == []
        assert style_problems(BearCase.model_validate_json((folder / "bear.json").read_text())) == []
