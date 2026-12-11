"""Provenance check: each number in the agent text comes from the engine files or a cited source."""

import json
import re
from pathlib import Path

from pydantic import BaseModel

ENGINE_FILES = ("fundamentals.json", "quality.json", "analysis.json", "levels.json", "peers.json")
INPUTS_FILE = "inputs.json"
BEAR_FILE = "bear.json"

NOT_VALUES = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{4}-Q[1-4]\b|:\d+(?:-\d+)?\b|S&P\s?500")
NUMBER = re.compile(
    r"(?<![\w.])(?<![A-Za-z]-)(?P<cur>\$)?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?"
    r"(?:\s?(?P<unit>%|x\b|bn\b|billion\b|B\b|m\b|million\b|M\b))?"
    r"(?(unit)|(?![\dA-Z(]|-[A-Z]))"  # without a unit, "13F", "20-F", and "401(k)" are names, not values
)
SPAN = re.compile(r"[\s-]?(?:years?|months?|weeks?|days?|quarters?|bars?|tranches?|zones?|points?|of)\b", re.IGNORECASE)
YEARS = range(1990, 2101)
SMALL_COUNT = 12
BILLION_UNITS = {"bn", "billion", "B"}
SCALE = {"%": 0.01} | dict.fromkeys(BILLION_UNITS, 1000.0)


class Finding(BaseModel):
    """One number in the agent text. status: "matched", "cited", or "unmatched"."""

    file: str
    field: str
    text: str
    status: str


def _numbers(value, text: bool = True) -> list[float]:
    """Every number in a JSON value, at any depth. text=False skips the numbers inside strings.

    The analyst inputs inside analysis.json add their numbers, but not the numbers in their text.
    """
    if isinstance(value, bool):
        return []
    if isinstance(value, int | float):
        return [float(value)]
    if isinstance(value, dict):
        return [n for k, v in value.items() for n in _numbers(v, text and k != "inputs")]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v, text)]
    if isinstance(value, str) and text:
        return [v * SCALE.get(unit, 1.0) for _, v, _, unit in _tokens(value, keep_all=True)]
    return []


def _tokens(text: str, keep_all: bool = False) -> list[tuple[str, float, float, str]]:
    """The checked numbers in a text: (as written, value, tolerance, unit).

    It skips dates, line references, and names: "2027-Q1", "notes.md:88", "S&P 500", "DFCF-20", "20-F", "401(k)".
    Without keep_all, it also skips plain integers: years, counts up to SMALL_COUNT, and spans ("5-year").
    """
    text = NOT_VALUES.sub(" ", text)
    out = []
    for m in NUMBER.finditer(text):
        whole, dec, unit = m["int"].replace(",", ""), m["dec"] or "", m["unit"] or ""
        value = float(whole + dec)
        plain = not unit and not m["cur"] and not dec
        if plain and not keep_all and (int(whole) in YEARS or int(whole) <= SMALL_COUNT or SPAN.match(text, m.end())):
            continue
        tolerance = 0.5 * 10 ** -(len(dec) - 1) if dec else 0.5
        out.append((m[0].strip(), value, tolerance, unit))
    return out


def _forms(v: float, unit: str) -> list[float]:
    """The display forms of an engine value for a unit."""
    v = abs(v)
    if unit == "%":
        return [100 * v, 100 * abs(1 - v)]
    if unit in BILLION_UNITS:
        return [v / 1000]
    return [v]


def _in(value: float, tolerance: float, unit: str, pool: list[float]) -> bool:
    return any(abs(form - value) <= tolerance for v in pool for form in _forms(v, unit))


def _bullets(path: str, value: str | list[str]) -> list[tuple[str, str]]:
    """A text field as (path, text) pairs: one pair per bullet, or one pair for a text from before the bullets."""
    if isinstance(value, str):
        return [(path, value)]
    return [(f"{path}[{i}]", v) for i, v in enumerate(value)]


def _texts(name: str, data: dict) -> list[tuple[str, str]]:
    """The free-text fields of an agent file: (field path, text)."""
    if name == INPUTS_FILE:
        out = _bullets("method_reason", data.get("method_reason", "")) + _bullets(
            "variant_view", data.get("variant_view", "")
        )
        out += [(f"catalysts[{i}].event", c.get("event", "")) for i, c in enumerate(data.get("catalysts", []))]
        out += [(f"kill_criteria[{i}]", k) for i, k in enumerate(data.get("kill_criteria", []))]
        return out + _bullets("share_issues", data.get("share_issues") or [])
    out = _bullets("summary", data.get("summary", ""))
    for i, p in enumerate(data.get("points", [])):
        out += [(f"points[{i}].claim", p.get("claim", "")), *_bullets(f"points[{i}].evidence", p.get("evidence", []))]
    return out


def _claims(data: dict) -> list[str]:
    claims = [s.get("claim", "") for s in data.get("sources", [])]
    return claims + [s.get("claim", "") for p in data.get("points", []) for s in p.get("sources", [])]


def check(folder: Path) -> list[Finding]:
    """Check the agent files in one stock folder. A missing engine or agent file is skipped.

    A number matches an engine value, also in display form: percent, billions, or 1 - ratio.
    It also matches a cited claim in the same base unit: "$80.9 billion" matches "80,922 million".
    The bear text can also use the inputs.json sources. Other numbers are "unmatched".
    The tolerance follows the shown decimals: "13%" matches 0.125 to 0.135.
    """
    engine = [n for f in ENGINE_FILES if (folder / f).exists() for n in _numbers(json.loads((folder / f).read_text()))]
    findings = []
    claims: list[str] = []
    for name in (INPUTS_FILE, BEAR_FILE):
        if not (folder / name).exists():
            continue
        data = json.loads((folder / name).read_text())
        claims += _claims(data)
        cited = [(v, v * SCALE.get(u, 1.0)) for claim in claims for _, v, _, u in _tokens(claim)]
        for field, text in _texts(name, data):
            for written, value, tolerance, unit in _tokens(text):
                s = SCALE.get(unit, 1.0)
                if _in(value, tolerance, unit, engine):
                    status = "matched"
                elif any(
                    abs(raw - value) <= tolerance or abs(base - value * s) <= tolerance * s for raw, base in cited
                ):
                    status = "cited"
                else:
                    status = "unmatched"
                findings.append(Finding(file=name, field=field, text=written, status=status))
    return findings
