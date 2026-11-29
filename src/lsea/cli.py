"""Command line: uv run lsea <command>."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.report import changes, load_run, render, summary_text, write_journal
from lsea.contract import AnalystInputs, BearCase, Fundamentals, HoldingsSnapshot, Kind, StockAnalysis
from lsea.data.cache import DataError
from lsea.data.edgar import load_history, load_industry
from lsea.data.fundamentals import load_fundamentals
from lsea.data.prices import load_prices
from lsea.levels import plan_levels
from lsea.provenance import check
from lsea.quality import assess
from lsea.screen import run as run_screen
from lsea.valuation import ValuationInputError

# The benchmark of the trend context and the relative review trigger (plan LS-6, PM-3).
BENCHMARK = "SPY"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lsea")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="Compute a StockAnalysis from fundamentals and analyst inputs.")
    a.add_argument("--fundamentals", type=Path, required=True)
    a.add_argument("--inputs", type=Path, required=True)
    a.add_argument("--discount-rate", type=float, help="Use this rate instead of the analyst rate, e.g. 0.06.")
    c = sub.add_parser("check-snapshot", help="Validate a holdings snapshot against the broker totals.")
    c.add_argument("path", type=Path)
    us = sub.add_parser("us-stocks", help="List the US stocks of a holdings snapshot with their cost (JSON).")
    us.add_argument("path", type=Path)
    f = sub.add_parser("fundamentals", help="Load Fundamentals for a ticker from SEC EDGAR and Yahoo Finance.")
    f.add_argument("ticker")
    f.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    q = sub.add_parser("quality", help="Compute debt gates, quality ranks, earnings flags, and a business type.")
    q.add_argument("ticker")
    q.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    lv = sub.add_parser("levels", help="Compute support zones, trend, add zones, the value exit, and exit and review triggers.")
    lv.add_argument("ticker")
    lv.add_argument("--cost", type=float, help="Cost basis per share. Adds the review triggers.")
    lv.add_argument("--analysis", type=Path, help="StockAnalysis JSON (lsea analyze). Adds the value levels.")
    lv.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    v = sub.add_parser("validate", help="Validate an agent file: analyst inputs or a bear case.")
    v.add_argument("kind", choices=["inputs", "bear"])
    v.add_argument("path", type=Path)
    rp = sub.add_parser("report", help="Write report.html for a run folder and update the journal (plan P8).")
    rp.add_argument("run", type=Path, help="A run folder, for example runs/2026-11-29.")
    rp.add_argument("--previous", type=Path, help="The last run folder. Adds what changed (plan P11).")
    sc = sub.add_parser("screen", help="Screen the S&P 500 and a watchlist; write RUN/screen.json (plan P10).")
    sc.add_argument("run", type=Path, help="A run folder. Its holdings.json US stocks get no idea deep dive.")
    sc.add_argument("--watchlist", type=Path, help="A text file: one ticker per line, '#' starts a comment.")
    sc.add_argument("--top", type=int, default=5, help="The number of new ideas for a deep dive (default 5).")
    pv = sub.add_parser("provenance", help="Check that each number in the agent text has a source (plan D4).")
    pv.add_argument("folder", type=Path, help="A stock folder with the engine files and the agent files.")
    args = parser.parse_args(argv)

    try:
        if args.command == "analyze":
            fund = Fundamentals.model_validate_json(args.fundamentals.read_text())
            inputs = AnalystInputs.model_validate_json(args.inputs.read_text())
            if args.discount_rate is not None:  # validate again: a method that does not discount refuses a rate
                inputs = AnalystInputs.model_validate(inputs.model_dump() | {"discount_rate": args.discount_rate})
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
        elif args.command == "validate":
            model = AnalystInputs if args.kind == "inputs" else BearCase
            model.model_validate_json(args.path.read_text())
            print(f"OK: {args.path} is a valid {model.__name__}")
        elif args.command == "provenance":
            findings = check(args.folder)
            unmatched = [f for f in findings if f.status == "unmatched"]
            for f in unmatched:
                print(f"UNMATCHED {f.file} {f.field}: {f.text}")
            print(f"{len(findings)} numbers: {len(findings) - len(unmatched)} matched or cited, {len(unmatched)} unmatched")
            if unmatched:
                return 1
        elif args.command == "report":
            old = load_run(args.previous)[1] if args.previous else None
            snap, cards = load_run(args.run, previous=old)
            diff = changes(cards, old) if old is not None else None
            (args.run / "report.html").write_text(render(args.run, snap, cards, diff))
            write_journal(args.run.parent / "journal.csv", args.run, cards)
            print(f"OK: {args.run / 'report.html'}: {len(cards)} stock cards; journal {args.run.parent / 'journal.csv'}")
            print(summary_text(cards))
            if diff is not None:
                print("WHAT CHANGED SINCE " + args.previous.name)
                print("\n".join(diff) or "No change.")
        elif args.command == "screen":
            result = run_screen(args.run, args.watchlist, args.top)
            print(f"OK: {args.run / 'screen.json'}: {result.screened} screened, {result.passed} passed, "
                  f"{result.seconds:.0f} s; deep dive: {', '.join(result.deep_dive) or 'none'}")
            print("FAILED BY RULE: " + ", ".join(f"{k} {v}" for k, v in sorted(result.failed_by_rule().items())))
            print(f"{'STOCK':<7}{'PRICE/VALUE':>12}{'ROE':>8}{'F-SCORE':>9}  METHOD")
            for c in result.candidates[:result.passed]:
                held = "  (held)" if c.held else ""
                print(f"{c.ticker:<7}{c.price_to_value:>12.2f}{c.roe:>8.1%}{c.piotroski:>9}  {c.method}{held}")
        elif args.command == "us-stocks":
            snap = HoldingsSnapshot.model_validate_json(args.path.read_text())
            print(json.dumps([
                {"symbol": p.symbol, "ticker": p.ticker, "cost": p.average_price}
                for p in snap.positions if p.kind is Kind.US_STOCK
            ], indent=2))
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
