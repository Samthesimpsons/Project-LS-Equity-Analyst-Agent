"""Command line: uv run lsea <command>."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from lsea.analysis import analyze
from lsea.contract import (
    AGENT_FILE,
    AnalystInputs,
    BearCase,
    Fundamentals,
    HoldingsSnapshot,
    Kind,
    StockAnalysis,
    style_problems,
)
from lsea.data.cache import DataError
from lsea.data.edgar import resolve, ticker_rows
from lsea.data.fundamentals import load_fundamentals
from lsea.peers import MAX_PEERS
from lsea.pipeline import SITE, fed_regime, level_plan, peer_table, quality_report, write_report, write_site
from lsea.provenance import BEAR_FILE, INPUTS_FILE, check
from lsea.report import report_path, summary_text
from lsea.valuation import ValuationInputError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lsea")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="Compute a StockAnalysis from fundamentals and analyst inputs.")
    a.add_argument("--fundamentals", type=Path, required=True)
    a.add_argument("--inputs", type=Path, required=True)
    a.add_argument("--discount-rate", type=float, help="Use this rate in place of the analyst rate, for example 0.06.")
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
    lv = sub.add_parser(
        "levels", help="Compute support zones, trend, add zones, the value exit, and exit and review triggers."
    )
    lv.add_argument("ticker")
    lv.add_argument("--cost", type=float, help="Cost basis per share. Adds the review triggers.")
    lv.add_argument("--analysis", type=Path, help="StockAnalysis JSON (lsea analyze). Adds the value levels.")
    lv.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    pe = sub.add_parser("peers", help="Compare a stock with its peers: EV/EBITDA, P/E, growth, margin, ROIC (JSON).")
    pe.add_argument("ticker")
    pe.add_argument("peers", nargs="+", help=f"1 to {MAX_PEERS} peer tickers, for example ORCL CRM.")
    pe.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    rg = sub.add_parser("regime", help="Show the Fed quadrant from the policy rate and the balance sheet (JSON).")
    rg.add_argument("--refresh", action="store_true", help="Download again. Do not use the cache.")
    v = sub.add_parser("validate", help="Validate an agent file: analyst inputs or a bear case.")
    v.add_argument("kind", choices=["inputs", "bear"])
    v.add_argument("path", type=Path)
    rp = sub.add_parser("report", help="Write the report of a run folder to runs/report/.")
    rp.add_argument("run", type=Path, help="A run folder, for example runs/data/2026-11-29.")
    rp.add_argument(
        "--previous", type=Path, help="The last run folder, for the stop check and the moat-downgrade exit."
    )
    st = sub.add_parser(
        "site", help="Write runs/site/: one page per finished review with a date menu, and index.html (the newest)."
    )
    st.add_argument("runs", type=Path, nargs="?", default=Path("runs"), help="The runs folder. Default: runs.")
    rs = sub.add_parser("resolve", help="Find the ticker for each ticker or company name (SEC ticker list, JSON).")
    rs.add_argument("queries", nargs="+", help='Tickers or company names, for example INTU "Allstate".')
    pv = sub.add_parser("provenance", help="Check that each number in the agent text has a source.")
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
            print(quality_report(args.ticker, refresh=args.refresh).model_dump_json(indent=2))
        elif args.command == "levels":
            analysis = StockAnalysis.model_validate_json(args.analysis.read_text()) if args.analysis else None
            print(level_plan(args.ticker, analysis, args.cost, refresh=args.refresh).model_dump_json(indent=2))
        elif args.command == "peers":
            ticker, peers = args.ticker.upper(), [p.upper() for p in args.peers]
            if len(peers) > MAX_PEERS or len(set(peers)) < len(peers) or ticker in peers:
                raise ValueError(f"give 1 to {MAX_PEERS} different peers, and not the stock itself")
            print(peer_table(ticker, peers, refresh=args.refresh).model_dump_json(indent=2))
        elif args.command == "regime":
            print(fed_regime(refresh=args.refresh).model_dump_json(indent=2))
        elif args.command == "validate":
            model = AnalystInputs if args.kind == "inputs" else BearCase
            agent_file = model.model_validate_json(args.path.read_text(), context={AGENT_FILE: True})
            if problems := style_problems(agent_file):
                for p in problems:
                    print(f"STYLE {p}")
                print(f"{len(problems)} style problems (ASD-STE100, rules §8). Fix them, then run this command again.")
                return 1
            print(f"OK: {args.path} is a valid {model.__name__}")
        elif args.command == "provenance":
            if not any((args.folder / name).exists() for name in (INPUTS_FILE, BEAR_FILE)):
                raise FileNotFoundError(f"{args.folder} has no {INPUTS_FILE} or {BEAR_FILE}")
            findings = check(args.folder)
            unmatched = [f for f in findings if f.status == "unmatched"]
            for f in unmatched:
                print(f"UNMATCHED {f.file} {f.field}: {f.text}")
            print(
                f"{len(findings)} numbers: {len(findings) - len(unmatched)} matched or cited, {len(unmatched)} unmatched"
            )
            if unmatched:
                return 1
        elif args.command == "report":
            cards = write_report(args.run, args.previous)
            print(f"OK: {report_path(args.run)}: {len(cards)} stock cards")
            print(summary_text(cards))
        elif args.command == "site":
            dates = write_site(args.runs)
            print(f"OK: {args.runs / SITE}: reviews {', '.join(dates)}; index.html opens {dates[0]}")
        elif args.command == "resolve":
            rows = ticker_rows()
            print(json.dumps([resolve(q, rows) for q in args.queries], indent=2))
        elif args.command == "us-stocks":
            snap = HoldingsSnapshot.model_validate_json(args.path.read_text())
            print(
                json.dumps(
                    [
                        {"symbol": p.symbol, "ticker": p.ticker, "cost": p.average_price}
                        for p in snap.positions
                        if p.kind is Kind.US_STOCK
                    ],
                    indent=2,
                )
            )
        else:
            snap = HoldingsSnapshot.model_validate_json(args.path.read_text())
            kinds = sorted({p.kind.value for p in snap.positions})
            print(f"OK: {len(snap.positions)} positions; kinds: {', '.join(kinds)}")
    except (ValidationError, ValuationInputError, ValueError, DataError, OSError) as e:
        print(f"lsea {args.command}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
