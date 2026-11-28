"""Command line: uv run lsea <command>."""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.contract import AnalystInputs, Fundamentals, HoldingsSnapshot
from lsea.valuation import ValuationInputError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lsea")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="Compute a StockAnalysis from fundamentals and analyst inputs.")
    a.add_argument("--fundamentals", type=Path, required=True)
    a.add_argument("--inputs", type=Path, required=True)
    c = sub.add_parser("check-snapshot", help="Validate a holdings snapshot against the broker totals.")
    c.add_argument("path", type=Path)
    args = parser.parse_args(argv)

    try:
        if args.command == "analyze":
            fund = Fundamentals.model_validate_json(args.fundamentals.read_text())
            inputs = AnalystInputs.model_validate_json(args.inputs.read_text())
            print(analyze(fund, inputs).model_dump_json(indent=2))
        else:
            snap = HoldingsSnapshot.model_validate_json(args.path.read_text())
            kinds = sorted({p.kind.value for p in snap.positions})
            print(f"OK: {len(snap.positions)} positions; kinds: {', '.join(kinds)}")
    except (ValidationError, ValuationInputError, ValueError) as e:
        print(f"lsea {args.command}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
