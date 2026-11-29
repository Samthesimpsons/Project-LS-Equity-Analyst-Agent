---
name: idea-screen
description: Screen the S&P 500 and an optional watchlist for new long ideas with the "High Quality Compounders" filters (ROE, Piotroski, volume, debt gates, price below a screen value), then run a full deep dive with the analyst and red-team agents on the top candidates and add them to the run report as new ideas. Use for "/idea-screen", "find new ideas", or "screen for stocks to buy".
argument-hint: "[--top N] [--rate PERCENT]"
---

# Idea screen

Arguments: `$ARGUMENTS`. `--top` sets the number of deep dives (default 5). `--rate` replaces the default discount rate in the deep dives (see `/stock-deep-dive`).

Long-only. The screen finds candidates; the deep dive decides. The `lsea` engine computes every number; the agents write judgment only.

## Steps

1. **Run folder.** Set `R=runs/$(date +%F)` and run `mkdir -p R`. Note the start time. If `R/holdings.json` exists (from `/portfolio-review`), the screen skips the held US stocks for the deep dives.
2. **Screen.** Run `uv run lsea screen R --top <N>`. Add `--watchlist runs/watchlist.txt` when that file exists. It takes about 15 minutes the first time and less with a warm cache (7 days for SEC data, 1 day for prices). It writes `R/screen.json` and prints the passed stocks, the count per failed rule, and the deep-dive list.
   - If the deep-dive list is empty, stop. Show the output and the count per failed rule.
3. **Data.** For each ticker `T` in the deep-dive list, set `F=R/T`, run `mkdir -p F`, then:
   - `uv run lsea fundamentals T > F/fundamentals.json`
   - `uv run lsea quality T > F/quality.json`
4. **Analysts.** In one message, start one `equity-analyst` agent per stock, so that they run in parallel. Prompt: `Stock folder: F. Ticker: T. Today: <YYYY-MM-DD>.` With `--rate`, add `Discount rate: <rate as a decimal> (set by the user).` Wait for all of them.
5. **Check and levels.** For each stock: run `uv run lsea validate inputs F/inputs.json`, and check that `F/analysis.json` exists. Then run `uv run lsea levels T --analysis F/analysis.json > F/levels.json` (no cost: the stock is not held).
6. **Red team.** In one message, start one `bear-analyst` agent per stock. Prompt: `Stock folder: F. Ticker: T. Today: <YYYY-MM-DD>.` Wait for all of them.
7. **Provenance.** For each stock, run `uv run lsea provenance F`. If it prints UNMATCHED lines, start the agent that owns the file once more with the folder and the UNMATCHED lines, and ask it to fix only those numbers. Run the check again. If it still fails, go on: the report shows the warning.
8. **Report.** Run `uv run lsea report R` (add `--previous <the latest earlier run folder with a report.html>` when one exists). The report shows the ideas in a "New ideas" section, after the holdings.
9. **Answer.**
   - The screen: the number screened and passed, the count per failed rule, and the run time of `lsea screen`.
   - The text summary of `lsea report` as it is. For each idea, 1 sentence: its action and the reason. Copy each number from the output. Do not calculate new numbers.
   - The cost: the total run time from step 1, and the sum of the agent token counts from the agent results.
10. **Publish on request.** Publish the report as a private claude.ai page only when the user asks (plan decision 2).

## Notes

- The screen value ranks the candidates. It is not an intrinsic value: the code picks the method and the growth without an analyst (`src/lsea/screen.py`, `[inferred]`). The deep dive gives the intrinsic value range.
- A stock with an unknown debt gate fails the screen: a missing input is never a pass. Companies that report no interest expense (for example AAPL) fail for this reason.
- Cyclicals and `outside_method` stocks have no screen value, so they never pass (plan decision 11).
