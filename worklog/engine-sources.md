# Sources of the engine values

This file gives the source of the fixed values and rules in the engine code. `[inferred]` marks a design choice or an estimate with no source. Each `[inferred]` value needs a test.

Short names in the code text:

- "report": `worklog/research/support-levels-for-stock-entries.md`.

## `lsea.contract`

- The method rules (`BusinessType`, `PRIMARY_METHODS`): `worklog/cheap-or-expensive/part-2-notes.md:88-108`.

## `lsea.data.edgar`

- The `TAGS` order: the live check of 9 tickers in `tests/test_data_live.py`.

## `lsea.data.fundamentals`

- `[inferred]`: `EPS_GROWTH_YEARS`, `NEW_LISTING_DAYS`, and `STALE_DAYS`.
- EPS without NRI leaves out the investment gains (`Concept.INVESTMENT_GAINS`). Source: the Mean P/E limit "Earnings can be distorted by non-recurring items (NRI)" in `worklog/cheap-or-expensive/part-2-notes.md:90`.
- `[inferred]`: `GAINS_TAX`, the US federal rate of 21%. Other non-recurring items stay in the EPS.
- `[inferred]`: `PARENT_SHARE_MIN`. Below half of the equity (an up-C company such as IBKR), debt and cash are the parent share.

## `lsea.valuation`

- Sources: `worklog/cheap-or-expensive/part-1-notes.md`, `worklog/cheap-or-expensive/part-2-notes.md`, and `worklog/stockoracle/stockoracle-notes.md`.
- `[inferred]`: `CYCLE_YEARS`, `MIN_CYCLE_YEARS`, `MIN_PE_YEARS`, the `normalized_pe` quartiles, the `mean_ps` formula, the debt and cash step of `dcf20` and `dni20`, the percent-point growth of `peg_value`, `RATE_STEPS`, and `GROWTH_STEPS`.

## `lsea.analysis`

- `[inferred]`: `MULTIPLE_EXPANSION`, `PEG_GROWTH_CAP` (the bull-growth cap of `.claude/skills/stock-deep-dive/references/rules.md` §3), and the bear and bull of `_relative_range`.
- `[inferred]`: `EXPECTATION_RATE` (the default rate of rules §4), `EXPECTATION_STAGE3` (the base stage 3 of rules §3), `SBC_FLOWS`, the expectation for every stock, and `upside_downside`.
- `[inferred]`: the mean P/E note `_peak_margin`, when the latest net margin is above the median.

## `lsea.quality`

- Sources: `worklog/stockoracle/stockoracle-notes.md` (`WINDOW` :149, gates :336-341, `STRONG_INTEREST_COVERAGE` :340, ROE High :270) and `worklog/cheap-or-expensive/part-2-notes.md` (business types :99-105, `CAPEX_YEARS` :101). ROIC as a quality measure: `worklog/cheap-or-expensive/part-1-notes.md:196` and `stockoracle-notes.md:150`.
- `[inferred]`: `TAX_RATE`, `ROIC_LEVELS`, `INCREMENTAL_YEARS`, the ROIC and incremental ROIC formulas, `MIN_YEARS`, the other `STRONG_*` and `*_LEVELS`, `*_UP_SHARE`, the flag levels, `CAPEX_JUMP`, `SWING_FALL`, `MAX_LOSS_YEARS`, `OCF_TO_NET_INCOME`, the `*_SIC` sets, and the interest coverage formula.

## `lsea.levels`

- The levels are heuristics. In the zone test (`worklog/zone-test.md`), support zones bounced no more often than random levels. Zone tolerances are multiples of ATR(14).
- Sources: the report (`ATR_DAYS` :177, `MINOR_PIVOT` and `MAJOR_PIVOT` :178-179, `LOOKBACK` :181, `MERGE_ATR` and `PAD_ATR` :182-183, `MIN_TOUCHES` and `SIGNIFICANT_TOUCHES` :184, `BREAK_ATR` :189, `STOP_ATR`, `STOP_PRICE`, and `MAX_RISK_ATR` :193). Khoo in the report: `TARGET_R` :42 and `SMA_DAYS` :18.
- `[inferred]`: `DECAY_DAYS`, `BREAK_CLOSES`, `MAX_WIDTH_ATR`, `VOLATILITY_STOP_ATR`, `YEAR_DAYS`, `HALF_YEAR_DAYS`, `MOS_MIN`, `MOS_MAX`, the range-based margin of safety (the gap from the base value to the bear value), `TRANCHE`, `MAX_ADD_ZONES`, `FALL_YEARS`, `REVIEW_DRAWDOWN`, `REVIEW_RELATIVE`, `INCOME_FALL_RULE`, Wilder smoothing, and `_downtrend`.

## `lsea.peers`

- Sources: `worklog/stock-analysis-notes.md` (EV :89-96, the peer count `MAX_PEERS` :70, `MIN_R2` :72, `FAST_GROWTH` :137-138).
- `[inferred]`: `MIN_POINTS`, the peer medians, and trailing values in place of the forward values of the notes.

## `lsea.regime` and `lsea.data.fred`

- Sources: `worklog/stock-analysis-notes.md` (the 4 quadrants :166-177, the stock types :189-197, the FRED series `DFF` and `WALCL` in Appendix B).
- `[inferred]`: the rate direction from the last policy move (`MOVE`, `HOLD_DAYS`), the balance sheet direction over 13 weeks (`BALANCE_DAYS`, `FLAT_BALANCE`), more than one quadrant for a flat direction, and `FRED_YEARS`.
- The notes call the rate "low or falling" and "high or rising". The code uses only the direction.

## `lsea.provenance`

- `[inferred]`: `SMALL_COUNT`.
