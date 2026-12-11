"""The numbers of the workflow review (.claude/skills/workflow-review): process, judgment inputs, and change.

It reads the run folders as the report does, and prints Markdown tables. It prints no cost and no position size.
"""

import argparse
import re
from collections import Counter
from pathlib import Path

from lsea.contract import Severity, StockAnalysis
from lsea.levels import AddZone
from lsea.quality import RankName
from lsea.report import Card, action, load_run, money, pct

DIGIT = re.compile(r"\d")
SEC = "sec.gov"


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(r) + " |" for r in rows)]


def summary(cards: list[Card]) -> list[str]:
    done = [c for c in cards if not c.problem and c.inputs]
    actions = Counter(action(c)[0] for c in cards)
    verdicts = Counter(c.bear.verdict.value for c in done if c.bear)
    return [
        f"- Stocks: {len(cards)}. With agent files: {len(done)}. Not analyzed: {actions['NOT ANALYZED']}.",
        "- Actions: " + ", ".join(f"{a} {n}" for a, n in sorted(actions.items())) + ".",
        "- Red-team verdicts: " + (", ".join(f"{v} {n}" for v, n in sorted(verdicts.items())) or "none") + ".",
        f"- Numbers without a source: {sum(len(c.unmatched) for c in done)}.",
        f"- Stocks without peers.json: {sum(c.peers is None for c in done)}.",
    ]


def process(cards: list[Card]) -> list[str]:
    """One row per stock: the rule checks that code can count."""
    rows = []
    for c in cards:
        if c.problem or not c.inputs:
            rows.append([c.ticker, action(c)[0], *["—"] * 7])
            continue
        inp, sources = c.inputs, c.inputs.sources
        points = Counter(p.severity for p in c.bear.points) if c.bear else Counter()
        rows.append(
            [
                c.ticker,
                action(c)[0],
                str(len(c.unmatched)),
                f"{sum(SEC in str(s.url) for s in sources)} of {len(sources)}",
                f"{sum(bool(DIGIT.search(k)) for k in inp.kill_criteria)} of {len(inp.kill_criteria)}",
                "no" if inp.share_issues is None else str(len(inp.share_issues)),
                "yes" if c.peers else "no",
                "/".join(str(points[s]) for s in (Severity.HIGH, Severity.MEDIUM, Severity.LOW)),
                c.bear.verdict.value if c.bear else "—",
            ]
        )
    head = ["Stock", "Action", "Unmatched numbers", "SEC sources", "Kill criteria with a number"]
    return _table([*head, "Share issues", "Peers", "Bear points H/M/L", "Verdict"], rows)


def judgment(cards: list[Card]) -> list[str]:
    """One row per analyzed stock: the inputs of the judgment checks."""
    rows = []
    for c in cards:
        if c.problem or not c.inputs or not c.analysis:
            continue
        inp, a, q = c.inputs, c.analysis, c.quality
        roic = q.returns.get("roic") if q else None
        ocf = q.ranks[RankName.GROWTH].measures.get("ocf") if q else None
        half = inp.bear.stage1 / inp.base.stage1 if inp.bear and inp.base and inp.base.stage1 else None
        rows.append(
            [
                c.ticker,
                inp.primary_method.value if inp.primary_method else "none",
                pct(inp.discount_rate),
                inp.moat.value,
                pct(roic.value if roic else None),
                pct(inp.base.stage1 if inp.base else None),
                money(half),
                pct(ocf.value if ocf else None),
                pct(a.expectation.growth if a.expectation else None),
                money(a.price_to_value),
                money(a.upside_downside),
                pct(c.peers.premiums.get("pe") if c.peers else None, sign=True),
            ]
        )
    head = ["Stock", "Method", "Rate", "Moat", "ROIC", "Base growth, years 1-5", "Bear ÷ base growth"]
    return _table(
        [*head, "OCF growth, 10 years", "Price expects", "Price ÷ IV", "Upside ÷ downside", "P/E vs peers"], rows
    )


def _place(price: float, a: StockAnalysis, zones: list[AddZone]) -> str:
    """Where the price is now against the values and the add zones of the last run."""
    marks = [("bear", a.bear), ("base", a.base), ("bull", a.bull)]
    below = [name for name, v in marks if v is not None and price < v]
    place = f"below the last {below[0]}" if below else "above the last bull"
    if any(price <= z.zone.top for z in zones):
        place += ", at or below a last add zone"
    return place


def change(cards: list[Card]) -> list[str]:
    """One row per stock with an analysis in both runs."""
    rows = []
    for c in cards:
        last = c.previous
        if not (c.analysis and last and last.analysis and c.inputs and last.inputs):
            continue
        a, b = c.analysis, last.analysis
        moat = (
            c.inputs.moat.value
            if c.inputs.moat == last.inputs.moat
            else f"{last.inputs.moat.value} → {c.inputs.moat.value}"
        )
        verdicts = [x.bear.verdict.value if x.bear else "—" for x in (last, c)]
        rows.append(
            [
                c.ticker,
                pct(a.price / b.price - 1, sign=True),
                pct(a.base / b.base - 1 if a.base and b.base else None, sign=True),
                moat,
                f"{action(last)[0]} → {action(c)[0]}",
                " → ".join(verdicts),
                _place(a.price, b, last.levels.add_zones if last.levels else []),
            ]
        )
    head = ["Stock", "Price change", "Base IV change", "Moat", "Action", "Verdict", "Price now against the last run"]
    return _table(head, rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the numbers of the workflow review for one run folder.")
    parser.add_argument("run", type=Path, help="a run folder, for example runs/data/2026-12-03")
    parser.add_argument("--previous", type=Path, help="the run folder before it")
    args = parser.parse_args(argv)
    previous: Path | None = args.previous
    last = load_run(previous)[1] if previous else None
    cards = load_run(args.run, previous=last)[1]
    lines = [f"# Review numbers: {args.run.name}", "", *summary(cards), "", "## Process", "", *process(cards)]
    lines += ["", "## Judgment inputs", "", *judgment(cards)]
    if previous:
        lines += ["", f"## Change since {previous.name}", "", *change(cards)]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
