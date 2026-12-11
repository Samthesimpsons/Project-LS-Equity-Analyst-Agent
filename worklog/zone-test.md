# Zone test: support zones against random levels

The support zones of `lsea.levels` bounce no more often than random levels at the same distance from the price. They also bounce no more often than the zones of shuffled price series. The test covers 35 US stocks from 2016-12-11 to the run date, 2026-12-11.

## Result

Command: `uv run python scripts/zone_test.py` (seed 1, run on 2026-12-11).

| Levels | Events | Bounce | Break | Neither |
|---|---|---|---|---|
| Real zones | 1,891 | 54.6% | 43.4% | 2.0% |
| Random levels, mean of 20 sets | 2,144 | 55.5% | 42.1% | 2.4% |
| Shuffled returns, mean of 5 series | 1,862 | 56.5% | 41.3% | 2.2% |

- The real bounce rate is 54.6%, with a standard error of 1.1%.
- The real rate is 0.8 points below the random rate. 17 of the 20 random sets bounce as often or more often.
- Seed 2 gives the same result: 0.7 points below random, and 17 of 20 random sets at or above the real rate.

| Levels | Events | Bounce | Break | Neither |
|---|---|---|---|---|
| Real zones, 3 or more touches | 1,016 | 53.8% | 43.1% | 3.1% |
| Random levels, 3 or more touches | 1,084 | 56.8% | 40.0% | 3.2% |
| Real zones, 2 touches | 875 | 55.5% | 43.7% | 0.8% |
| Random levels, 2 touches | 1,060 | 54.1% | 44.3% | 1.6% |

- A zone with 3 or more touches does not bounce more often than a zone with 2 touches.
- About 55% of all levels bounce, also random ones. Thus a comparison with 50% is not a valid test. Osler (2000) found the same for currencies: 56.2% for random levels.

## Method

The test follows the validation harness of `worklog/research/support-levels-for-stock-entries.md:197`.

- Stocks: AAPL, MSFT, GOOG, AMZN, META, NVDA, INTC, CSCO, ORCL, IBM, JPM, BAC, WFC, V, MA, JNJ, PFE, UNH, MRK, PG, KO, PEP, WMT, HD, NKE, XOM, CVX, CAT, BA, MMM, DIS, T, VZ, MCD, and GE. Daily bars come from Yahoo Finance.
- Zones: `lsea.levels._zones` every 5 bars, from the last 500 bars up to that day. Only intact zones below the close count. A pivot needs 5 bars after it, so no zone uses later prices.
- Event: a bar whose low enters a zone from above. The close of the bar before must be above the zone top. A stock has one open event at a time.
- Bounce: a close at or above the zone top + 1 × ATR within 20 bars, before a close below the zone bottom − 0.5 × ATR. That second close is a break.
- Random levels: each real zone moves to a random distance below the close. The distance comes from the pool of real zone distances of the same stock. The width and the touch count stay.
- Shuffled returns: the daily bars of the stock in random order. Each bar keeps its close-to-close return and its open, high, and low as a share of the close.

## Limits

- The stocks are large companies that exist today. Companies that failed or left the index are not in the test.
- The test measures how often price bounces. It does not measure a trading profit after costs.
- The test checks the zones alone. It does not check the value filter: in a review, an add zone must also be below the margin-of-safety price.
- The thresholds (20 bars, 1 × ATR up, 0.5 × ATR down) come from the research report. The test tried no other thresholds, so the result is not fitted.

## What it means for the workflow

- The margin-of-safety price, not the support zone, is the reason to add. A zone gives a place for each of up to 3 tranches below that price.
- The report and the agent rules say that a zone has no measured bounce edge.
