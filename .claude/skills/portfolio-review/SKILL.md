---
name: portfolio-review
description: Analyze each US stock in the user's IBKR account - read the positions (read-only), run a full long-only deep dive per US stock with the analyst and red-team agents in parallel, and write one HTML report with the intrinsic value range, when to exit, and where to add. Use for "/portfolio-review", "review my holdings", or "analyze my stocks".
argument-hint: "[--rate PERCENT] [--only TICKER,TICKER]"
---

# Portfolio review

Arguments: `$ARGUMENTS`. `--rate` replaces the default discount rate (see `/stock-deep-dive`). `--only` limits the run to some of the US stocks.

This is a stock analysis, not portfolio management (plan decision 14). The holdings give the list of US stocks and their cost. ETFs and non-US stocks are not analyzed. The `lsea` engine computes every number; the agents write judgment only.

## Safety

- IBKR access is read-only. Call only the read tools below. Never call an order, alert, or watchlist tool.
- Never print, write, or repeat the account ID. Holdings data stays in `runs/`, which git ignores. Never commit anything from `runs/`.

## Steps

1. **Run folder.** Set `R=runs/$(date +%F)` and run `mkdir -p R`.
2. **Snapshot.** Load the tools with ToolSearch: `select:mcp__ibkr__get_account_summary,mcp__ibkr__get_account_positions,mcp__ibkr__get_price_snapshot`. Call `get_account_summary` and `get_account_positions`. Write `R/holdings.json` as a `HoldingsSnapshot`:
   - `as_of`: now, ISO 8601 with the time zone. `base_currency`, `net_liquidation`, `total_cash`, `gross_position_value`: from the summary.
   - `fx_to_base`: for each position currency that is not the base currency, the value of 1 unit in the base currency. Get it with `get_price_snapshot` (for example `USD.SGD`, conid 37928772, when the base is SGD).
   - `positions`: one entry per position with `contract_id`, `symbol`, `kind`, `quantity`, `currency`, `market_price`, `market_value`, `average_price`, `unrealized_pnl`.
   - `kind`: `us_stock` for a common stock that trades in USD on a US exchange; `index_etf` or `thematic_etf` for an ETF; `sg_stock` for an SGX stock; `other` for the rest. If you are not sure that a USD security is a stock, not an ETF, call `search_contracts` for it.

   Run `uv run lsea check-snapshot R/holdings.json`. It catches copy errors. Fix the file until it prints OK.
3. **Stocks.** Run `uv run lsea us-stocks R/holdings.json`. It prints the US stocks with `ticker` and `cost`. Apply `--only` if given.
4. **Data.** For each ticker `T`, set `F=R/T`, run `mkdir -p F`, then:
   - `uv run lsea fundamentals T > F/fundamentals.json`
   - `uv run lsea quality T > F/quality.json`

   If `lsea fundamentals` fails, write its error message to `F/refused.txt`, delete the empty JSON files, and skip `T` in the next steps. The report shows the reason.
5. **Analysts.** In one message, start one `equity-analyst` agent per stock, so that they run in parallel. Prompt: `Stock folder: F. Ticker: T. Today: <YYYY-MM-DD>.` With `--rate`, add `Discount rate: <rate as a decimal> (set by the user).` Wait for all of them.
6. **Check and levels.** For each stock: run `uv run lsea validate inputs F/inputs.json`, and check that `F/analysis.json` exists. Then run `uv run lsea levels T --analysis F/analysis.json --cost <cost> > F/levels.json`.
7. **Red team.** In one message, start one `bear-analyst` agent per stock. Prompt: `Stock folder: F. Ticker: T. Today: <YYYY-MM-DD>.` Wait for all of them.
8. **Provenance.** For each stock, run `uv run lsea provenance F`. If it prints UNMATCHED lines, start the agent that owns the file once more (`equity-analyst` for `inputs.json`, `bear-analyst` for `bear.json`). Give it the folder and the UNMATCHED lines, and ask it to fix only those numbers. Run the check again. If it still fails, go on: the report shows the warning.
9. **Report.** Find the latest earlier run folder in `runs/` that has a `report.html`. Run `uv run lsea report R` (add `--previous <that folder>` when one exists). It writes `R/report.html`, updates `runs/journal.csv`, and prints a text summary.
10. **Answer.** Show the text summary as it is. Then give 2 to 4 sentences: each EXIT or ADD action and each fired review trigger, with its reason. Copy each number from the summary. Do not calculate new numbers.
11. **Publish on request.** The report is a local file. Publish it as a private claude.ai page only when the user asks (plan decision 2).

## Notes

- One stock: use `/stock-deep-dive T --cost <cost>` instead.
- Actions: EXIT (a thesis-exit trigger fired, the red team finds the thesis broken, or the price is at or above the value exit), TRADE MODE (cyclical or outside the method: a stop and a target), ADD (the price is in an add zone), HOLD. A fired review trigger (−20% from cost, −15% against SPY, or a close below the last trade stop) is a note on the action: the deep dive in the run is the review, and it is not a sell signal.
