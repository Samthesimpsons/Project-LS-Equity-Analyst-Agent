---
name: stock-deep-dive
description: Full long-only analysis of one US stock - SEC data, quality gates, intrinsic value range, add levels from support zones, exit levels, and a red-team review. Use for "/stock-deep-dive TICKER", "analyze TICKER", "is TICKER worth adding", or when the portfolio-review skill needs one stock.
argument-hint: TICKER [--cost PRICE] [--rate PERCENT]
---

# Stock deep dive

Arguments: `$ARGUMENTS` (a ticker, an optional `--cost PRICE` for a stock that you hold, and an optional `--rate PERCENT` discount rate that replaces the default in `references/rules.md` §4).

The portfolio is long-only. The `lsea` engine computes every number. The agents write judgment only. Output goes to `runs/`, which git ignores. Never commit anything from `runs/`.

## Steps

1. **Folder.** Upper-case the ticker `T`. Set `F=runs/data/$(date +%F)/T` and run `mkdir -p F`.
2. **Data.** Run:
   - `uv run lsea fundamentals T > F/fundamentals.json`
   - `uv run lsea quality T > F/quality.json`

   If `lsea fundamentals` fails, stop. Tell the user the reason. For example, v1 does not analyze a 20-F filer, an ETF, a non-US stock, or a new listing with fewer than 14 daily bars.
3. **Analyst.** Start the `equity-analyst` agent with this prompt: `Stock folder: F. Ticker: T. Today: <YYYY-MM-DD>.` With `--rate`, add `Discount rate: <rate as a decimal> (set by the user).` Wait for it.
4. **Check.** Run `uv run lsea validate inputs F/inputs.json` and make sure that `F/analysis.json` exists. If either fails, send the error to the analyst once. If it fails again, stop and report.
5. **Levels.** Run `uv run lsea levels T --analysis F/analysis.json > F/levels.json`. Add `--cost PRICE` when the user gave a cost.
6. **Red team.** Start the `bear-analyst` agent with this prompt: `Stock folder: F. Ticker: T. Today: <YYYY-MM-DD>.` Wait for it.
7. **Provenance.** Run `uv run lsea provenance F`. It must exit with code 0. If it does not, show the UNMATCHED lines to the user. Do not change the agent text yourself.
8. **Summary.** Show the user one table and a short thesis:
   - price; intrinsic value range (bear, base, bull; the final IV is the base value); price ÷ IV; upside ÷ downside (`upside_downside`); the FCF growth that the price implies (`expectation`), also with SBC as a cost;
   - exit: the value exit (sell at or above the bull value) and each thesis-exit trigger with its status;
   - add: the margin-of-safety price and each add zone with its tranche, or the reason for no add;
   - stop-managed instead (`outside_method`): the stop and the target;
   - review triggers that fire; trend (52-week high distance, clear downtrend);
   - analyst method and moat; EV/EBITDA and P/E against the peer median (`peers.json`); bear verdict and its top point;
   - data flags that limit the result.

   Copy each number from the JSON files in `F`. Do not calculate new numbers.

   For a discounted method, tell the user how to see the values at another rate without a new agent run: `uv run lsea analyze --fundamentals F/fundamentals.json --inputs F/inputs.json --discount-rate 0.06`.

## Rules

- The analyst rules are in `references/rules.md`.
- Do not trade and do not call any IBKR order tool. This skill does not need the broker.
