"""Provenance check (plan D4): each number in the agent text comes from the engine files or a cited source.

A stock folder holds the engine files (fundamentals, quality, analysis, levels) and the agent files
(inputs, bear). The check reads the free text in the agent files, finds each number, and looks for it:
1. in the engine files, as written or in a common display form (percent, billions, discount = 1 - ratio),
   also inside engine text such as the reasons in quality.json;
2. in the claim text of a source that the agent cites, as written or in the same base unit
   ("$80.9 billion" matches a claim of "80,922 million"). The bear analyst reads inputs.json, so the bear
   text can also use the sources in inputs.json.
A number that is in neither place is "unmatched". The tolerance follows the decimals that the text shows:
"13%" matches 0.125 to 0.135, and "13.3%" matches 0.1325 to 0.1335.
"""

import json
import re
from pathlib import Path

from pydantic import BaseModel

ENGINE_FILES = ("fundamentals.json", "quality.json", "analysis.json", "levels.json")
INPUTS_FILE = "inputs.json"
BEAR_FILE = "bear.json"

# Dates, line references, and names with numbers in them are not values: "2027-01-29", "2027-Q1",
# "notes.md:88-108", "S&P 500".
NOT_VALUES = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{4}-Q[1-4]\b|:\d+(?:-\d+)?\b|S&P\s?500")
NUMBER = re.compile(
    r"(?<![\w.])(?<![A-Za-z]-)(?P<cur>\$)?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?"
    r"(?:\s?(?P<unit>%|x\b|bn\b|billion\b|B\b|m\b|million\b|M\b))?"
)
# A number before one of these words is a time span or a count, not a measured value: "5-year", "3 tranches".
SPAN = re.compile(r"[\s-]?(?:years?|months?|weeks?|days?|quarters?|bars?|tranches?|zones?|points?|of)\b", re.I)
YEARS = range(1990, 2101)
SMALL_COUNT = 12  # [inferred] a plain integer up to 12 is a count ("2 years in a row"), not a value
BILLION_UNITS = {"bn", "billion", "B"}
MILLION_UNITS = {"m", "million", "M"}
# The engine stores amounts in millions and percentages as fractions. This scale converts a written unit to that base.
SCALE = {"%": 0.01} | dict.fromkeys(BILLION_UNITS, 1000.0)


class Finding(BaseModel):
    file: str
    field: str
    text: str
    status: str  # "matched", "cited", or "unmatched"


def _numbers(value, text: bool = True) -> list[float]:
    """Every number in a JSON value, at any depth. text=False skips the numbers inside strings.

    analysis.json embeds the analyst inputs. Their numbers (growth, discount rate) are the analyst's own
    choices, so they count. Their text does not: a number in it needs a source of its own.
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

    A number right after a letter and a hyphen is part of a name: "DFCF-20", "Nasdaq-100".
    keep_all keeps years, small counts, and spans. Engine text uses it, because there a wider pool costs nothing.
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


def _texts(name: str, data: dict) -> list[tuple[str, str]]:
    """The free-text fields of an agent file: (field path, text)."""
    if name == INPUTS_FILE:
        out = [("method_reason", data.get("method_reason", "")), ("variant_view", data.get("variant_view", ""))]
        out += [(f"catalysts[{i}].event", c.get("event", "")) for i, c in enumerate(data.get("catalysts", []))]
        out += [(f"kill_criteria[{i}]", k) for i, k in enumerate(data.get("kill_criteria", []))]
        return out
    out = [("summary", data.get("summary", ""))]
    return out + [(f"points[{i}].claim", p.get("claim", "")) for i, p in enumerate(data.get("points", []))]


def _claims(data: dict) -> list[str]:
    claims = [s.get("claim", "") for s in data.get("sources", [])]
    return claims + [s.get("claim", "") for p in data.get("points", []) for s in p.get("sources", [])]


def check(folder: Path) -> list[Finding]:
    """Check the agent files in one stock folder. A missing engine or agent file is skipped."""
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
                elif any(abs(raw - value) <= tolerance or abs(base - value * s) <= tolerance * s for raw, base in cited):
                    status = "cited"
                else:
                    status = "unmatched"
                findings.append(Finding(file=name, field=field, text=written, status=status))
    return findings
