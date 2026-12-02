# Sources of the engine values

This file gives the source of the fixed values and rules in the engine code. `[inferred]` marks a design choice or an estimate with no source. Each `[inferred]` value needs a test.

Short names in the code text:

- "plan": `worklog/plans/portfolio-review-workflow-plan.md`.
- "report": `worklog/research/support-levels-for-stock-entries.md`.

## `lsea.contract`

- The method rules (`BusinessType`, `PRIMARY_METHODS`): `worklog/cheap-or-expensive/part-2-notes.md:88-108`.

## `lsea.data.edgar`

- The `TAGS` order: the P3 live check of 10 test tickers.

## `lsea.data.fundamentals`

- `[inferred]`: `EPS_GROWTH_YEARS`.

## `lsea.valuation`

- Sources: `worklog/cheap-or-expensive/part-1-notes.md`, `worklog/cheap-or-expensive/part-2-notes.md`, `worklog/stockoracle/stockoracle-notes.md`, and finding LS-2 of the plan.
- `[inferred]`: `CYCLE_YEARS`, `MIN_CYCLE_YEARS`, `MIN_PE_YEARS`, the `normalized_pe` quartiles, the `mean_ps` formula, the debt and cash step of `dcf20` and `dni20`, and the percent-point growth of `peg_value`.

## `lsea.analysis`

- `[inferred]`: `MULTIPLE_EXPANSION`, `PEG_GROWTH_CAP` (the bull-growth cap of `.claude/skills/stock-deep-dive/references/rules.md` §3), and the bear and bull of `_relative_range`.

## `lsea.quality`

- Sources: `worklog/stockoracle/stockoracle-notes.md` (`WINDOW` :149, gates :336-341, `STRONG_INTEREST_COVERAGE` :340, ROE High :270) and `worklog/cheap-or-expensive/part-2-notes.md` (business types :99-105, `CAPEX_YEARS` :101).
- `[inferred]`: `MIN_YEARS`, the other `STRONG_*` and `*_LEVELS`, `*_UP_SHARE`, the flag levels, `CAPEX_JUMP`, `SWING_FALL`, `MAX_LOSS_YEARS`, `OCF_TO_NET_INCOME`, the `*_SIC` sets, and the interest coverage formula.

## `lsea.levels`

- The levels are heuristics with no backtest yet (plan LS-7). Zone tolerances are multiples of ATR(14).
- `[inferred]`: `DECAY_DAYS`, `BREAK_CLOSES`, `MAX_WIDTH_ATR`, `VOLATILITY_STOP_ATR`, `YEAR_DAYS`, `HALF_YEAR_DAYS`, `MOS_WIDE`, `MOS_OTHER`, `TRANCHE`, `MAX_ADD_ZONES`, `REVIEW_RELATIVE`, `INCOME_FALL_RULE`, Wilder smoothing, and `_downtrend`.

## `lsea.provenance`

- `[inferred]`: `SMALL_COUNT`.
