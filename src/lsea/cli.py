"""Command line: uv run lsea <command>."""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.contract import AnalystInputs, Fundamentals, HoldingsSnapshot, StockAnalysis
from lsea.data.cache import DataError
from lsea.data.edgar import load_history, load_industry
from lsea.data.fundamentals import load_fundamentals
from lsea.data.prices import load_prices
from lsea.levels import plan_levels
from lsea.quality import assess
from lsea.valuation import ValuationInputError

# The benchmark of the trend context and the relative review trigger (plan LS-6, PM-3).
BENCHMARK = "SPY"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lsea")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="Compute a StockAnalysis from fundamentals and analyst inputs.")
    a.add_argument("--fundamentals", type=Path, required=True)
    a.add_argument("--inputs", type=Path, required=True)
    c = sub.add_parser("check-snapshot", help="Validate a holdings snapshot against the broker totals.")
    c.add_argument("path", type=Path)
    f = sub.add_parser("fundamentals", help="Load Fundamentals for a ticker from SEC EDGAR and Yahoo Finance.")
    f.add_argument("ticker")
    f.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    q = sub.add_parser("quality", help="Compute debt gates, quality ranks, earnings flags, and a business type.")
    q.add_argument("ticker")
    q.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    lv = sub.add_parser("levels", help="Compute support zones, trend, and add, trim, exit, and review levels.")
    lv.add_argument("ticker")
    lv.add_argument("--cost", type=float, help="Cost basis per share. Adds the review triggers.")
    lv.add_argument("--analysis", type=Path, help="StockAnalysis JSON (lsea analyze). Adds the value levels.")
    lv.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    args = parser.parse_args(argv)

    try:
        if args.command == "analyze":
            fund = Fundamentals.model_validate_json(args.fundamentals.read_text())
            inputs = AnalystInputs.model_validate_json(args.inputs.read_text())
            print(analyze(fund, inputs).model_dump_json(indent=2))
        elif args.command == "fundamentals":
            print(load_fundamentals(args.ticker, refresh=args.refresh).model_dump_json(indent=2))
        elif args.command == "quality":
            history = load_history(args.ticker, refresh=args.refresh)
            industry = load_industry(history.cik, refresh=args.refresh)
            splits = load_prices(history.ticker, refresh=args.refresh).splits  # for the dilution flag
            print(assess(history, industry, splits).model_dump_json(indent=2))
        elif args.command == "levels":
            prices = load_prices(args.ticker, refresh=args.refresh)
            benchmark = load_prices(BENCHMARK, refresh=args.refresh)
            analysis = history = None
            if args.analysis:
                analysis = StockAnalysis.model_validate_json(args.analysis.read_text())
                history = load_history(prices.symbol, refresh=args.refresh)  # for the thesis-exit triggers
            plan = plan_levels(
                prices.symbol, prices.bars, prices.bars[-1].day, benchmark=benchmark.bars,
                analysis=analysis, history=history, cost=args.cost,
            )
            print(plan.model_dump_json(indent=2))
        else:
            snap = HoldingsSnapshot.model_validate_json(args.path.read_text())
            kinds = sorted({p.kind.value for p in snap.positions})
            print(f"OK: {len(snap.positions)} positions; kinds: {', '.join(kinds)}")
    except (ValidationError, ValuationInputError, ValueError, DataError) as e:
        print(f"lsea {args.command}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
