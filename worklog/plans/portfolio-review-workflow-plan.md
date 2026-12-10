# Portfolio Review Workflow — Plan and Review

> **Status.** P0–P11 are done (2026-11-29); P5b and P12 are dropped. Decision 16 replaces the P10 screen: the user adds stocks by ticker or company name. The L/S review fixes of 2026-11-29 are in the P10 notes. The P11 check needs a second real run. The phase notes in Part 4 give the results and the open points.
> **Scope change (2026-11-29, decision 14).** The workflow is a stock analysis, not a portfolio manager. The IBKR holdings give the list of US stocks to analyze and their cost basis. Each stock gets an intrinsic value range, an exit rule (the value exit at the bull value, and thesis-exit triggers), and add levels from support zones. Position sizing, caps, exposures, funding, ETF cards, Singapore stocks, and the regime overlay are out of scope.
> Part 1 is plan v1. Parts 2 and 3 review v1 as a portfolio manager (PM) and as a long/short (L/S) equity analyst. Part 4 is plan v2, with the review findings in it. Part 5 lists the decisions that only the user can make.

**Conventions**
- `[verified]` = checked on the real artifact on 2026-11-28.
- `[inferred]` = a design choice or an estimate. It needs a test.
- `[source]` = a rule from the notes in `worklog/`.

---

## 0. Goal and definition of done

**Goal.** One command, `/portfolio-review`, does these steps:
1. It reads the stock positions from the user's IBKR account through an MCP server, in read-only mode, and selects the US stocks.
2. It analyzes each US stock: quality, intrinsic value range, add levels from support zones, the value exit, and thesis-exit triggers.
3. It also analyzes the stocks that the user adds by ticker or company name (decision 16; this replaces the screen).
4. It writes a detailed webpage report.

**Definition of done.** Each item is a check that can fail.

| # | Check | How to check |
|---|---|---|
| D1 | The report lists every US stock position in the IBKR snapshot. | Count of `us_stock` positions in `holdings.json` = count of stock cards in the report. |
| D2 | Each holding has an intrinsic value range (bear, base, bull), the method, and the reason for the method. | Schema validation of each `analysis/<ticker>.json`. |
| D3 | Each holding has at least one add zone, or a stated reason for "no add". It also has the value exit and thesis-exit triggers, or in trade mode a stop and a target. | Schema validation. |
| D4 | Every number in the report comes from the code layer, with a source and a date. | Provenance script: each number in the narrative must match a value in the engine JSON. |
| D5 | The valuation code reproduces the StockOracle DFCF-20 values for Mastercard: 719.28, 559.91, 607.17. | Unit test. The formula is `[verified]`: a recompute from the inputs in `worklog/cheap-or-expensive/part-2-notes.md:158-171` matches all three values to the cent. |
| D6 | The support detector finds known zones in synthetic price series. It uses only data that existed on each date. | Unit tests, including a point-in-time test. |
| D7 | No holdings data, account ID, or report enters git. | `git check-ignore runs/` passes. A pre-commit check rejects account-ID patterns. |
| D8 | No agent can place, draft, change, or cancel an order. | Agent tool lists contain only read tools. Any order-drafting tool is in `permissions.deny`, and a test call is blocked. |
| D9 | The HTML report opens offline as one file, and it renders correctly. | Playwright screenshot of the report. |
| D10 | Two runs on the same snapshot and the same data cache give the same numbers. | Diff of the two `analysis/*.json` sets. |

---

## 1. Facts found before planning

| Fact | Evidence | Effect on the plan |
|---|---|---|
| The GitHub repository was **public** on 2026-11-28. The user then made it private. | GitHub API returned HTTP 200 without login `[verified]`. | Keep all privacy guards. Visibility can change again, and git history keeps data even after a delete. Holdings, account data, and reports never enter git. |
| Claude Code has **no IBKR MCP server** configured. The user's IBKR connector works in Claude Chat only. | `claude mcp list` shows only the claude.ai Claude Docs connector `[verified]`. | Phase P0 connects the official connector to Claude Code. |
| IBKR has an **official** connector (remote MCP, sign-in required). Its tools: `get_account_balances`, `get_account_positions`, `get_account_summary`, `get_order_instructions`, `get_orders`, `get_portfolio_allocation`, `get_price_history`, `get_price_snapshot`, `get_trades`, `search_contracts`. It has no fundamentals and no news. | [Claude connector page](https://claude.com/connectors/interactive-brokers), read 2026-11-28. Both `https://api.ibkr.com/v1/api/mcp` and `.../mcp-public` answer HTTP 401 with OAuth metadata `[verified]`. Advertised scopes: `mcp.read`, `mcp.write`, `mcp.orders.stage`, `mcp.orders.submit`. The workflow uses `mcp-public`, which IBKR names for other MCP clients (search result; the IBKR page blocked the fetch). | No third-party server is needed. Fundamentals still come from SEC EDGAR. |
| The connector page says: "Claude never submits orders directly to the market." Claude can only draft trade instructions that the user approves in IBKR. | [Claude connector page](https://claude.com/connectors/interactive-brokers). | The broker blocks direct orders. The workflow still allows only the read tools. |
| MCP results pass through the model context. Python code cannot call an MCP tool. | Claude Code design `[inferred]`. | Bulk data (prices for 500 screen stocks, 10 years of fundamentals) comes from Python and free APIs. The IBKR connector supplies positions, cost basis, cash, and a price check. |
| The live IBKR server has 47 tools. With the `mcp.read` sign-in, no order tool appears. 11 tools change the account (create, delete, edit, update, and set for alerts, watchlists, and screeners; customer feedback). | `/mcp` sign-in and tool list, 2026-11-28 `[verified]`. Release notes v1.2.1 (2026-10-27) add "Autonomous Trading". | The 11 account-changing tools are denied. Test: the session removed all 11, and a wildcard rule blocked a test tool `[verified]`. Settings reload after a few seconds. |
| Useful IBKR read tools beyond positions: `get_earnings_insight`, `search_earnings_insights`, `preview_screener`, `get_screener_templates`, `get_pa_performance_all_periods`, `get_price_history`, `get_price_snapshot`. | Live tool list `[verified]`. | Earnings dates for PM-9. The IBKR screener can feed `/idea-screen`. |
| The real account holds ETFs for more than half of its value. It also holds a non-US bank and uses margin. Positions are in two currencies. | `get_account_positions`, `get_account_summary`, 2026-11-28 `[verified]`. No details here, because holdings stay out of git. | The plan needs an ETF path (decision 7). Singapore stocks get no analysis (decision 8). The action list shows how each add is funded. Weights use one currency, from the IBKR values. |
| No market-data API keys are in the environment. `uv` and Node are installed. | `env`, `uv --version`, `which node` `[verified]`. | The user chose free sources only (Part 5). |
| The method notes already exist in `worklog/`. | 5 documents (list below). | The agents read a short rule file distilled from these notes. Numeric rules go into code and config. |

Knowledge base:
- `worklog/stock-analysis-notes.md`: P/E, EV/EBITDA, Fed liquidity regimes, macro indicators, holding and exit rules.
- `worklog/stockoracle/stockoracle-notes.md`: quality ranks, debt gates, valuation methods, screener presets.
- `worklog/cheap-or-expensive/part-1-notes.md` and `part-2-notes.md`: margin of safety, valuation range, method selection, DFCF-20.
- `worklog/research/support-levels-for-stock-entries.md`: support zones, entry triggers, evidence, detector parameters.

---

## 2. Design principles

1. **Code computes. Agents judge.** Tested Python code calculates every number. Agents select the business type, the valuation method, the growth scenarios, and the moat score. Agents also write the thesis and the narrative. An agent never types a number that the code did not produce.
2. **Read-only broker access, with three layers.** Layer 1: the OAuth sign-in requests only the `mcp.read` scope (`.mcp.json`). The IBKR server also offers `mcp.write`, `mcp.orders.stage`, and `mcp.orders.submit`; the workflow never requests them. Layer 2: the agents list only the read tools. Layer 3: `.claude/settings.json` denies every IBKR tool whose name contains order, submit, stage, place, cancel, or modify.
3. **Private data stays out of git.** All run output goes to `runs/`, which `.gitignore` excludes.
4. **One contract per stock.** Holdings and screen candidates use the same `StockAnalysis` JSON schema.
5. **Each run is a dated snapshot.** You can compare two runs, and you can score old recommendations later.

---

## 3. Plan v1

### 3.1 Orchestration: three options

| Option | How it works | Advantages | Disadvantages |
|---|---|---|---|
| A. Skill first | The `/portfolio-review` skill runs in the main session. It calls the MCP server, runs the Python commands, and starts one subagent for each stock. | Easy to debug. It uses only proven features. | The main context grows with the number of holdings. |
| B. Saved workflow | `.claude/workflows/portfolio-review.js` runs with the Workflow tool. It fans out agents with fixed output schemas. | Repeatable fan-out, schema checks, and resume after a failure. | MCP access inside workflow agents is not verified. Each run needs your explicit request. |
| C. Python pipeline | A Python script calls the IBKR API directly and calls `claude -p` for the narrative. | It can run on a schedule (cron). | It does not use the MCP server. It needs a second broker integration. |

**Recommendation:** start with option A. Move the per-stock fan-out to option B when the contract is stable (phase P12). The main session takes the holdings snapshot before the fan-out, so the workflow agents do not need MCP access.

### 3.2 Repository layout

```text
.claude/
  settings.json                 # permissions: deny all IBKR order tools
.mcp.json                       # IBKR official MCP server, OAuth scope mcp.read only. No secrets.
lefthook.yml                    # git hooks: scripts/check_private_data.sh before each commit, poe check before a push
  skills/
    portfolio-review/SKILL.md   # /portfolio-review  (entry point)
    portfolio-review/references/rules.md   # short rule file distilled from worklog/
    stock-deep-dive/SKILL.md    # /stock-deep-dive TICKER
    idea-screen/SKILL.md        # /idea-screen [universe] [preset]
  agents/
    equity-analyst.md           # one ticker: business type, method, scenarios, moat, thesis
    bear-analyst.md             # red team: bear case, accounting flags
    pm-reviewer.md              # portfolio view: sizing, conflicts, action list
src/lsea/                       # Python package (uv)
  broker.py  data/  quality.py  valuation.py  levels.py  portfolio.py  report/  journal.py
config/rules.toml               # all thresholds (debt gates, margin of safety, caps). No personal data.
tests/                          # golden tests, synthetic support tests, schema tests
runs/                           # GITIGNORED: report/, data/, journal/; each with <date> (decision 19)
```

### 3.3 Components

| Component | Job | Main input | Output |
|---|---|---|---|
| `broker` | Parse the MCP output into a typed `Holding` model at the boundary. | MCP positions and account summary | `holdings.json` |
| `data.prices` | Get split-adjusted daily and weekly bars from yfinance (free). Keep a cache. Compare the last close with the IBKR `get_price_snapshot` value for each holding. | Ticker list | Price cache |
| `data.fundamentals` | Get 10 years of annual data plus TTM from SEC EDGAR `companyfacts`. Items: revenue, operating income, net income, OCF, CapEx, SBC, debt, cash, shares, equity, interest, D&A. Use yfinance for non-US stocks and flag the lower data quality. | Ticker → CIK | Fundamentals cache with provenance |
| `quality` | Calculate the ranks: predictability, profitability, growth, financial strength. Apply the gates: current ratio > 1, debt servicing < 30%, interest coverage ≥ 3, Debt/EBITDA ≤ 3 `[source]`. Calculate moat proxies: ROIC persistence and gross-margin stability. | Fundamentals | Ranks and gate results |
| `valuation` | Calculate 9 methods: DCF-20, DFCF-20, DNI-20, DFCF-Terminal, mean P/E without NRI, mean P/S, mean P/B, PEG, PSG. Apply the method-selection table `[source: Part 2]`. Calculate bear/base/bull scenarios and the normalized-CapEx option. | Fundamentals, scenarios from the agent | Value table and range |
| `levels` | Build support zones with the detector parameters in the support report `[source]`. Derive add zones, trim levels, and exit triggers (§3.4). | Prices, value range | Levels table |
| `portfolio` | Calculate weights, sector exposure, concentration, and cash. | Holdings and analyses | Portfolio view |
| `report` | Render one self-contained HTML file. Each holding gets a price chart with support zones and the value band. | All JSON | `report.html` |
| `journal` | Add one row per recommendation for each run. | Analyses | `runs/journal/<date>.csv` |

### 3.4 Level rules v1

| Level | Rule | Source |
|---|---|---|
| Add zone | A scored support zone whose top is at or below base value × (1 − margin of safety). Margin of safety: 15% for wide-moat compounders, 30% for other stocks `[inferred]`. | Part 1 (margin of safety); support report, pipeline table (lines 174–191) |
| Add trigger | A reclaim of the zone or a bounce candle in the zone. No oscillator for investments. | Khoo section of the support report (lines 73–81) |
| Tranches | One tranche per zone, at 1/3 of the target size, with a maximum of 3 tranches `[inferred]`. | Khoo: "never go all in at once" |
| Trim | Trim 25–33% when the price is at or above the bull value. A compounder can hold above the base value. | Part 1, lesson 2 and 11:44 |
| Thesis exit | A fundamental break: revenue and OCF fall for 2 years in a row, Debt/EBITDA rises above 3, the moat rank falls, or the value falls on each run (a value trap). | StockOracle notes §4; Part 1, point 4 |
| Trade mode | For stocks that you cannot value ("trade only"): the stop goes below the zone minus a buffer, and the target is at least 2R. | Khoo section of the support report (lines 54–71) |
| Regime | Reduce speculative growth stocks in a tightening quadrant. | `worklog/stock-analysis-notes.md` §4.3 |

### 3.5 Screen v1

Replaced by decision 16 (2026-11-29): the user adds stocks by ticker or company name. The code was removed; this section stays as the record.

- Universe: S&P 500 plus a user watchlist.
- Hard filters: ROE ≥ 12%, Piotroski F-Score ≥ 5, average volume ≥ 0.1 million, all debt gates passed, and price below base value `[source: StockOracle "High Quality Compounders" preset]`. The debt-gate filter is dropped (decision 15).
- The code ranks the result. The top 5 get a full deep dive. The limit controls the cost of each run.

### 3.6 Report v1

The report has these sections: action summary, portfolio dashboard, one card for each holding, added stocks (decision 16), method and assumptions, and a disclaimer. The output is `runs/report/<date>.html`. When you ask on a run, the workflow publishes it as a private claude.ai page.

---

## 4. Plan v1 phases (before review)

P0 setup → P1 one stock by hand → P2 valuation → P3 data → P4 quality → P5 levels → P6 agents → P7 report → P8 end-to-end run → P9 screen.

---

## Part 2 — Review as a portfolio manager

| ID | Severity | Finding | Change |
|---|---|---|---|
| PM-1 | High | v1 gives levels, but it gives no decision. A PM needs a ranked action list. | Add an action table: action, ticker, shares, limit price, cash needed, reason, and the fact that would cancel the action. |
| PM-2 | High | v1 has no position sizing and no risk budget. It says where to add, but not how much. | Add target weights by conviction tier. Add caps: single name, sector, top-5 weight, and cash by regime. Scale size by volatility (ATR %) and liquidity. All numbers go in `config/rules.toml`. |
| PM-3 | High | Investments have no price stop (Khoo's rule). A thesis can fail slowly while the price falls. | Add mandatory review triggers: −20% from cost, or −15% against the sector ETF. A review trigger forces a new deep dive. It does not force a sale. |
| PM-4 | High | The repository is public. One wrong commit publishes the portfolio. | Keep `runs/` in `.gitignore`. Add a pre-commit check for account IDs and holdings files. Write no account data to logs. |
| PM-5 | Medium | v1 has no view of concentration or correlation. The holdings can be one hidden bet, for example mega-cap technology. | Add a correlation matrix, correlation clusters, portfolio beta, and sector and factor tilts. |
| PM-6 | Medium | v1 analyzes each stock alone. It does not compare a holding with the best new idea. | Add a swap analysis: the expected return of each holding against the best screen candidate, with a "sell X to fund Y" suggestion. |
| PM-7 | Medium | v1 has no record of past calls. The support evidence is weak, so the process must prove itself. | Add the journal from phase 1. Score each call after 3, 6, and 12 months against the S&P 500 and against a random-level baseline. |
| PM-8 | Medium | Currency and tax change the real return. | **Dropped** by user decision on 2026-11-28. |
| PM-9 | Low | Earnings dates change the risk of an add. | Flag holdings with earnings in the next 10 trading days. |
| PM-10 | Low | Cost and frequency are not defined. | Run the review each week and the screen each month. Cache the data. Record the token cost of each run. Show "what changed since the last run" at the top of the report. |

## Part 3 — Review as an L/S equity analyst

| ID | Severity | Finding | Change |
|---|---|---|---|
| LS-1 | High | v1 is long-only. It has no short book, no hedges, and no net or gross exposure. | v1: add an "avoid / short candidate" list from the bottom of the screen: overvalued, falling quality, negative momentum. Add a net, gross, and beta dashboard and a simple index or sector hedge suggestion. A real short book needs borrow-cost and short-interest data, so it comes later. |
| LS-2 | High | One absolute DCF is fragile. The MA example uses a 5.79% discount rate and no terminal value. A 1-point change in the rate moves the value a lot. | Add a reverse DCF (the growth that the price implies) and a sensitivity grid (discount rate ±1 point × growth ±3 points). Add relative value against the stock's own 10-year multiples and against peers. Report the spread between methods as a confidence measure. |
| LS-3 | High | v1 has no variant view and no catalysts. A position needs a reason why the market is wrong, and a date. | The analyst agent must write: what the price implies (reverse DCF), our view, the catalyst with its date, and the kill criteria. |
| LS-4 | High | v1 has no consensus estimates and no revision data. Estimate revisions drive many 3–12 month moves. Free sources are weak. | User decision (Part 5): a paid estimates API, IBKR fundamentals if the MCP server exposes them, or guidance changes that the agent extracts from earnings releases. |
| LS-5 | Medium | v1 does not test the quality of earnings. | Add SBC-adjusted free cash flow, accruals ratio, share dilution, working-capital swings, and non-recurring items. Add the Piotroski F-Score and the Beneish M-Score as flags. |
| LS-6 | Medium | Buying at support after a drop works against the momentum evidence: stocks near the 52-week high earn more (support report, lines 223–225). | Add trend context: relative strength against the S&P 500 over 6 and 12 months, and the distance from the 52-week high. An add zone in a clear downtrend needs a demand sign first. |
| LS-7 | Medium | The support detector and the level rules have no validation. | Run a point-in-time backtest against random levels before the report shows a confidence label for any zone. |
| LS-8 | Medium | Some sectors need their own valuation: banks, insurers, REITs, energy, and biotech. | Use the sector rules from Part 2 (P/B for banks, DNI for insurers). Mark biotech and other stocks outside the method as "outside competence". Do not force a DCF. |
| LS-9 | Medium | LLM output can contain invented numbers or old news. | Use the provenance check (D4). Require dated citations. The bear analyst challenges each thesis, which reduces confirmation bias. |
| LS-10 | Low | v1 has no positioning data (short interest, ownership, options). | Add it later, if a data source is available. |

---

## Part 4 — Plan v2 (after the review)

### Changes from v1

- **Into scope now:** PM-1, PM-2, PM-3, PM-4, PM-7, PM-9, PM-10; LS-2, LS-3, LS-5, LS-6, LS-8, LS-9.
- **Decided:** LS-4 uses free sources only, so v1 has no consensus estimates. The analyst agent extracts guidance changes from earnings releases instead. PM-8 is dropped.
- **Dropped:** LS-1. The user decided on 2026-11-28 that the portfolio is long-only, always. No short book, no avoid list, no hedges. Trim and exit levels for holdings stay, because they are long-only decisions.
- **Later:** PM-5 correlation clusters, PM-6 swap analysis, LS-7 backtest, LS-10 positioning data, the regime overlay (FRED data).

### Phases v2

Each phase ends with a check. The riskiest unknowns come first.

| Phase | Unit | Check | Rigor |
|---|---|---|---|
| P0 | Setup and safety: add a project `.mcp.json` with server `ibkr` and the official connector URL (no secrets, safe to commit). You sign in once with `/mcp`. List the real tool names. Give the agents only the read tools, and deny any order-drafting tool in `.claude/settings.json`. Add `.gitignore`, the `uv` project, and the pre-commit check. | `mcp__ibkr__get_account_positions` returns your positions. An order-drafting call is blocked. `git check-ignore runs/` passes. | High (one-way risks) |
| P1 | Contract and one stock by hand: define the `StockAnalysis` schema. Do MA from start to end by hand. | The schema validates. The MA result is near the StockOracle values in the notes (sanity band, not exact). | Medium |
| P2 | Valuation engine: 9 methods, scenarios, normalized CapEx, reverse DCF, sensitivity grid. | Golden test D5 passes. | High |
| P3 | Data layer: EDGAR, prices, cache, provenance, data-quality flags. | 10 test tickers, including an ADR, a bank, and a cyclical, load without a manual fix. | Medium |
| P4 | Quality, gates, earnings-quality flags, and the method-selection table. | Known cases from the notes: ORCL fails the Debt/EBITDA gate; MU is cyclical. | Medium |
| P5 | Levels engine: zones, add, trim, exit, and review triggers. | Synthetic tests and the point-in-time test (D6). | Medium |
| P5b | Dropped (decision 14): ETFs are outside the stock-analysis scope. | — | — |
| P6 | Agents and `/stock-deep-dive`: equity analyst, bear analyst, provenance script. | Deep dives on MA, MU, META, and JPM pass D2–D4. | Medium |
| P7 | `/portfolio-review`: read the IBKR positions (read-only), select the US stocks, and run `/stock-deep-dive` for each one with its cost basis. Replaces the portfolio layer and the PM reviewer (decision 14). | Each US stock in a real snapshot gets a stock folder that passes D2–D4. | Medium |
| P8 | HTML report and journal: a summary table (price, IV range, price ÷ IV, value exit, add zones, thesis-exit status, red-team verdict) and one card per stock. A private claude.ai page on request. | Playwright screenshot (D9). One journal row per stock per run. | Low |
| P9 | `/portfolio-review` from start to end on the real account. | D1–D10 all pass. | High |
| P10 | `/idea-screen` (after P9, decision 14). Replaced by decision 16: `/portfolio-review` asks for added stocks. | Run time and cost recorded. The top 5 have full deep dives. | Low |
| P11 | "What changed" diff against the last run, including a close below the last trade-mode stop (decision 12). | Two runs a week apart show the correct changes. | Low |
| P12 | Dropped (decision 14): the regime overlay. A saved workflow only if the skill fan-out is too slow. | — | — |

Effort: about 4–6 working sessions for P0–P9 `[inferred: a guess]`.

**P0 status (2026-11-28): done.** `.mcp.json` and sign-in work, and positions load. The deny rules block the 11 account-changing tools `[verified]`. `.gitignore` re-includes `.claude/`, because the global gitignore excludes it. The pre-commit check passes 8 of 8 test cases. The `uv` project smoke test passes.

**Order change.** P2 runs before P1. The `StockAnalysis` contract (P1) depends on decision 7 (ETFs). The valuation engine (P2) does not.

**P2 status (2026-11-29): done.** `src/lsea/valuation.py`. Golden test D5 passes; an independent copy of the formula gives the same values.

**P1 status (2026-11-29): done.** `src/lsea/contract.py`, `src/lsea/analysis.py`, `lsea analyze`, `lsea check-snapshot`. Each field has one owner: the analyst inputs hold no computed number, and unknown fields fail validation. The Mastercard fixture reproduces the 3 screen values and the 3 screen discounts. The snapshot check compares each position value with quantity x price, and the sum with the IBKR gross position value. A real snapshot (in `runs/`, ignored by git) passes; a one-digit copy error and a wrong FX rate both fail. 8 of 8 deliberate code breaks fail the tests. FX source: IBKR contract 37928772 (USD.SGD, IDEALPRO) through `get_price_snapshot`.

**P3 status (2026-11-29): done.** `src/lsea/data/` and `lsea fundamentals TICKER`. SEC EDGAR companyfacts (us-gaap and ifrs-full tag lists) and Yahoo closes, with a 7-day and a 1-day cache in `.cache/`. 9 live tickers load without a manual fix (AAPL, MSFT, GOOG, NVDA, MA, META, JPM, MU, PGR); TSM gives a clear refusal (decision 9). The User-Agent is in no project file and no cache file. Known gaps, all flagged in the output: FY values, not TTM (MA debt is 23% below the StockOracle Q2 2026 value for this reason); GAAP EPS includes non-recurring items; banks and insurers lack operating income, current assets, and current liabilities; some companies use their own tags, which companyfacts leaves out (for example NVDA CapEx FY2017-FY2021); a missing latest debt or cash value becomes 0 with a flag.

**P4 status (2026-11-29): done.** `src/lsea/quality.py` and `lsea quality TICKER`: 4 debt gates (pass, fail, or unknown; a missing input is never a pass), 4 ranks on the High / Medium / Low scale of the notes, 4 earnings-quality flags (SBC share of FCF, accruals, dilution on the split basis, FCF conversion), and a business-type suggestion with reasons (SIC code from SEC submissions for banks and financial firms). Live cases pass: ORCL fails Debt/EBITDA (4.59; notes 4.32 TTM), MU is cyclical, MA is consistent_fcf, JPM is bank, PGR is financial. 19 of 19 deliberate breaks fail the tests. The suggestion is advice; the analyst agent decides. Open points: (1) the consistent-growth rule needs a rise in 85% of years, so AAPL (6 of 9) gets outside_method; (2) GAAP net income swings from one-off charges can make a stable company look cyclical (ORCL; fixed 2026-11-29, see the P10 notes); (3) the notes conflict on credit card companies (DNI or DFCF) and banks (DNI or P/B): the code follows the SIC code and P/B; (4) not built yet: Piotroski, Beneish, moat proxies (LS-5, §3.3).

**P5 status (2026-11-29): done.** `src/lsea/levels.py` and `lsea levels TICKER [--cost] [--analysis]`. Daily OHLCV bars (split-adjusted, not dividend-adjusted). Support zones from the report parameters (point-in-time; a break below zone minus 0.5 x ATR marks a zone broken), trend context (52-week high, 6/12-month return against SPY, 50/150/200-day SMAs, clear downtrend), add zones below base value x (1 - MoS) in up to 3 tranches of 1/3, trim at the bull value, thesis-exit triggers from SEC data, review triggers at -20% from cost and -15% against SPY, and trade mode for stocks with no value. 212 offline tests pass; 13 of 13 deliberate breaks fail the tests. Fix after review: the pivot-only downtrend test missed a fall with no bounce (NVDA, -38% from its high, below all SMAs, flag False). A close below the last major pivot low and below all three SMAs now also counts (`[inferred]`; it only adds a "demand sign first" mark to add zones). Differences from the research report: the zone score uses touches and recency only; weekly bars, the reclaim trigger, and volume or AVWAP terms are not built; the review benchmark is SPY, not a sector ETF; during market hours, the last bar can be a partial bar.

**P6 status (2026-11-29): done.** `src/lsea/provenance.py`, `lsea validate {inputs,bear} PATH`, `lsea provenance FOLDER`, the `equity-analyst` and `bear-analyst` agents, and the `/stock-deep-dive` skill with `references/rules.md`. `BearCase` holds a verdict (`thesis_holds`, `thesis_at_risk`, `thesis_broken`), a summary, and at least 3 points with severity. Methods that do not discount now take a null discount rate. 238 offline tests pass; 14 of 14 deliberate breaks of the provenance and contract code fail the tests.

Evaluation: 5 analyst runs and 5 bear runs, which include a META rerun after a rule fix. All 4 stocks pass D2–D4 (check script in the session scratchpad; run folders in `runs/2026-11-29/`, which git ignores).

| Stock | Type and method | Bear / base / bull | Price | Levels | Bear verdict |
|---|---|---|---|---|---|
| MA | consistent_fcf, DFCF-20, 7% | 297.97 / 449.36 / 580.90 | 666.96 | No add zone (all zones above the MoS price); trim reached | thesis_at_risk |
| MU | cyclical, mean P/S (mean P/E blocked by the FY2023 loss) | 243.60 / 539.73 / 958.16 | 646.95 | 1 add zone; clear downtrend | thesis_at_risk |
| META | outside_method: CapEx guidance shows no level-off | none | 628.96 | Trade mode; risk 2.54 x ATR, so the report skips the trade | thesis_at_risk |
| JPM | bank, mean P/B | 177.53 / 234.37 / 322.22 | 322.96 | No add zone; trim reached | thesis_holds |

Each agent reported instruction issues. The fixes are in `rules.md` and the agent files: verbal-guidance ranges, fade and stage-3 rates, no scenario tuning after `lsea analyze`, a three-branch test for temporary CapEx, the bank moat, the relative-method and `outside_method` text, observable kill criteria, a baseline for `moat_downgrade`, ISO dates, and 8-Ks after the latest 10-Q. The first META run used `temporary_capex`; its bear showed that the CapEx rule had two overlapping branches. After the fix, the rerun gave `outside_method`.

Known limits:
- Provenance proves that a number has a source. It does not prove that the number is used correctly, or that a source claim matches its page. A number can match an unrelated engine value by chance. Plain integers up to 12 are not checked.
- Claude Code loads new agent types only at session start. The evaluation ran general-purpose agents that followed the agent files.
- Many news sites return HTTP 403 to WebFetch. The agents then used secondary sources and said so.

After the user decisions (2026-11-29):
- Data: debt includes finance lease liabilities, cash includes noncurrent marketable debt securities, and book value leaves out preferred stock, each with a flag. MU debt is now 5,179, which matches the 10-K; MU cash rises by 30,019. JPM book value per share is now 123.10.
- Levels: cyclicals get trade mode (decision 11). Trade mode keeps the thesis-exit triggers, and a stop break means review (decision 12).
- `lsea analyze --discount-rate` and `/stock-deep-dive T --rate` let the user set the rate (decision 10).
- 245 offline tests pass; 10 more deliberate breaks fail the tests.
- On copies of the evaluation folders, MU moves to trade mode, and the JPM base moves from 234.37 to 240.30. Provenance then flags one stale bear number in each, as it should. A new deep dive writes new text.

Open points:
- JPM book value per share uses diluted average shares, so it is about 3% below the company figure (126.99, year-end shares). The P/B history uses the same basis.
- Fixed 2026-11-29: the Debt/EBITDA gate and the thesis exit now add finance leases (MSFT 0.56 with 66,594 of leases; ORCL 4.86).
- MA has only a generic `Investments` tag (332) for short-term investments. The engine leaves it out, with a flag.
- In a sharp fall, the nearest intact zone can be far below the price (MU: stop 187.86 at a close of 646.95). The report then skips the trade.
- Fixed 2026-11-29: for `bank` and `financial`, net income replaces OCF in the revenue exit (`revenue_and_net_income_fall`).
- Partly fixed 2026-11-29: no field for pending share issues (META plans equity sales). The dilution flag uses history only. `rules.md` §6 now makes the analyst search for ATM programs, forward sales, and convertible issues and add a kill criterion with a number.
- The `moat_downgrade` baseline is the analyst's moat until P11 gives a run-to-run diff.

Correction (2026-11-29): the provenance check had a bug. `analysis.json` embeds the analyst inputs, so each number in the analyst text counted as an engine number. Since `c462367`, the check skips the text under the `inputs` key. After the fix, the JPM evaluation folder shows 1 unmatched number ("9%" in `method_reason`). The cause is a hand edit: the discount rate was set to null after the contract change, but the text still names the rate.

**P8 status (2026-11-29): done.** `src/lsea/report.py` and `lsea report RUN [--previous OLD]`. One offline HTML file with no external resources: a summary table, one card per stock (intrinsic value, when to exit, where to add, thesis, red team, quality, sources with the provenance status), a "New ideas" section, and the method notes. One action per stock, in this order: NOT ANALYZED, EXIT (a fired thesis-exit trigger, a broken thesis, or the value exit reached), TRADE MODE, ADD, HOLD. A fired review trigger is a note on the action, because the deep dive in the run is the review (changed after the P9 run). A new idea is never an exit: it gets WAIT. `runs/journal.csv` gets one row per stock per run; a second report of the same run replaces its rows. The command also prints a plain-text summary, which the skills show as it is. D9: Playwright screenshots at 1280 px and 390 px show 4 cards, 0 external resources, and no horizontal scroll at 390 px (wide tables scroll inside their card).

**P7 status (2026-11-29): done.** `.claude/skills/portfolio-review/SKILL.md`: IBKR snapshot (read tools only) → `lsea check-snapshot` → `lsea us-stocks` → data → one `equity-analyst` agent per stock in parallel → validation and levels with the cost basis → one `bear-analyst` agent per stock in parallel → provenance (one fix round) → `lsea report`. The answer copies the text summary of `lsea report`. The P9 run checks it.

**P9 status (2026-11-29): done, with 2 stated gaps.** The real account had 11 positions; 5 are US stocks. The evaluation folders moved to `runs/eval-2026-11-29/` first.

| Stock | Type and method | Bear / base / bull | Price | Action | Red team |
|---|---|---|---|---|---|
| AAPL | consistent_earnings, mean P/E | 221.09 / 291.38 / 341.07 | 358.54 | EXIT: the value exit 341.07 is reached | thesis_at_risk |
| GOOG | outside_method: CapEx rises for 2 years | none | 272.44 | TRADE MODE: stop 265.88, target 285.56; review note (relative return) | thesis_at_risk |
| IBKR | consistent_earnings, mean P/E (DNI-20 refused: the net income includes non-controlling interests, the share count is Class A only) | 32.40 / 50.13 / 64.31 | 78.23 | EXIT: the value exit 64.31 is reached | thesis_at_risk |
| MSFT | outside_method: CapEx rises in FY2027 | none | 492.85 | TRADE MODE: stop 461.25, target 556.06 | thesis_at_risk |
| NVDA | cyclical, mean P/S | 166.73 / 200.55 / 238.79 | 150.49 | TRADE MODE: no stop (no intact zone below the close); review note (relative return) | thesis_at_risk |

Checks (the NVDA gap is fixed: see the trade-mode stop note under P10): D1 (5 of 5 cards), D4 (0 unmatched numbers in 10 agent files), D7, D8, D9 (Playwright at 1280 px and 390 px), and D10 (the engine gives identical `analysis.json` and `levels.json` files on a second run) pass. D5 and D6 are unit tests and pass. Gaps: D2 has no value range for GOOG and MSFT, because no method fits (the reason is in the card). D3 has no stop and no target for NVDA, because no support zone lies below the close.

Cost: 10 agents, 1,056,258 subagent tokens (analysts 466,947; red team 589,311). Wall time: about 6 minutes for the analysts and about 9 minutes for the red team, each set in parallel.

Change after the run: a fired review trigger was an action of its own ("REVIEW: run a new deep dive"). Each card in a run is a fresh deep dive, so that text was circular, and it hid the trade levels of GOOG and NVDA. The trigger is now a note on the action.

**P10 status (2026-11-29): done, with a thin result.** `src/lsea/screen.py`, `lsea screen RUN [--watchlist FILE] [--top N]`, and the `/idea-screen` skill. The universe is the S&P 500 list of the `datasets/s-and-p-500-companies` CSV (503 tickers), plus an optional watchlist. The filters follow §3.5. The data loaders are the same as in a deep dive. The screen value is `[inferred]`: the method of the suggested business type, and for discounted methods the 10-year OCF growth (capped at 15%) for years 1–5, 0.75 times that for years 6–10, 4% after, at 8%. Cyclicals and `outside_method` stocks get no screen value. The Piotroski F-Score uses 9 tests; a missing input gives no point. 13 of 13 deliberate breaks fail the tests. Company facts and price bars are now gzip cache files: 226 MB for all 503 companies.

The first full run found 2 bugs in P3 and P4 code: a company with fewer than 10 fiscal years crashed `lsea fundamentals` (ABNB), and a diluted share count of 0 crashed the dilution flag (CEG). Both have regression tests. A diagnostic pass over all 503 stocks then found no other crash.

Result: 503 screened, 2 passed. A stock can fail more than one rule.

| Rule | Stocks that fail it |
|---|---|
| No screen value (251 cyclical, 138 `outside_method`, 4 other) | 393 |
| Debt gates (153 of them on unknown gates only) | 387 |
| ROE | 209 |
| Piotroski | 87 |
| Price not below the screen value | 61 |
| No data | 14 |
| Average volume | 1 |

Deep dives of the 2 ideas:
- INTU: `consistent_fcf`, DFCF-20 at 8%: 400.59 / 526.38 / 994.57. Price 271.94; add zone 249.26–265.90. Action WAIT. Red team: thesis_at_risk (the FY2026 FCF includes a one-time tax benefit and Mailchimp, which Intuit is selling).
- META: the screen used `temporary_capex`; the analyst chose `outside_method` (CapEx does not level off). Trade mode: stop 564.34, target 758.19. Red team: thesis_broken (a kill criterion is met: Family of Apps operating income fell in 2 quarters in a row). Action WAIT.

Cost: the screen takes 45 s with a warm cache. A cold cache takes about 2 s per stock (measured on 5 stocks), so about 17 minutes for 503 `[inferred]`. The 2 deep dives used 4 agents, 467,669 subagent tokens, and about 17 minutes.

Open points (decisions for the user):
- The business-type suggestion calls 251 of 503 stocks cyclical. Often a one-off GAAP swing in net income causes this (P4 open point 2). Cyclicals get no screen value (decision 11).
- Resolved by decision 15: an unknown debt gate failed the screen. 12 stocks failed only on unknown gates, most of them insurers.
- 14 stocks have no data: no FY2025 diluted share count (for example ARES, BKR, BRK-B, ERIE), or no annual facts (HONA, with the unclear message "max() iterable argument is empty"). Fixed 2026-11-29: both refusals now give the cause. The share-class cases report EPS and shares per class only, which companyfacts leaves out; a fallback would be wrong (BRK-A and BRK-B differ by a factor of 1,500). XOM now maps to a new holding company (CIK 2115436) with only 10-Q facts, so XOM is refused until it files a 10-K.

Fix of the business-type suggestion (2026-11-29). The swing test now uses OCF only, because net income holds one-off items. A list of cyclical SIC ranges (mining, oil and gas, chemicals, metals, farm and construction machinery, semiconductors, autos, shipping, airlines) makes a stock cyclical without a swing, because a 10-year window can hold only the up-cycle. New rules suggest `consistent_ocf` (OCF grows consistently, and OCF is 0.8 to 1.5 times net income over 5 years) and `consistent_earnings` (net income above 0 in each of the last 5 years, with no fall of more than 50%). On the 503 S&P 500 stocks: cyclical 256 → 157, `outside_method` 140 → 75, `consistent_earnings` 0 → 158, `consistent_ocf` 0 → 6. KO, PG, LLY, and CSCO move to `consistent_earnings`; CAT, DE, STLD, NVDA, and TXN are cyclical. Known false positive: LIN (industrial gases, SIC 2810).

Value cross-checks (2026-11-29). `fundamentals.json` has `eps_growth`: the yearly growth of diluted EPS over the last 5 fiscal years. `analysis.json` → `secondary` adds a PEG value (fair PEG 1, `part-2-notes.md:91`) with that growth, capped at 25% `[inferred]`. `analysis.json` → `notes` flags a mean multiple whose last-5-year mean is 1.3 times or more the mean of the 5 years before `[inferred]`; the card shows it as an engine note. Real data: AAPL mean P/E 32.4 against 22.9 (1.42 times); AAPL PEG value 88.60 at 9.9% EPS growth; NVDA EPS growth 95.2% a year, so its PEG value uses the cap.

Trade-mode stop (2026-11-29). With no intact zone below the close, the stop is now 2 × ATR below the close `[inferred]`: the widest stop that the research report allows (line 193). The action says "no new entry" when no support lies below the price or when the risk is above 2 × ATR. Before, the trade note said that the report skips such a trade, but no code did it. Real data: NVDA gets a stop of 124.69 (close 150.49); META shows "no new entry" (risk 2.54 × ATR).

Decision 16 (2026-11-29) replaces the screen. `/portfolio-review` asks which other stocks to include. The user types tickers or company names. `lsea resolve` finds each ticker in the SEC ticker list: an exact ticker, an exact company name, the start of a name, or all its words. Two share classes (GOOGL, GOOG) give "ambiguous", and the skill asks the user to choose. A name search leaves out preferred stock series (ALL-PH). The report shows each stock folder that is not a holding in an "Added stocks" section. `screen.py`, its tests, the `/idea-screen` skill, and the gross profit concept are removed. The gzip cache and the 2 crash fixes stay.

Decision 15 (2026-11-29): the screen no longer filters on the debt gates. Rerun with the same data: 503 screened, 24 passed. The top 5 that are not held: ALL, INTU, GDDY, ADBE, HIG. META falls to rank 18. Deep dives of ALL, GDDY, ADBE, and HIG are not run yet.

**P11 status (2026-11-29): done, check open.** `lsea report RUN --previous OLD` adds "What changed since the last run": the action, the base value (a change of 0.5% or more), the business type and method, the moat, the red-team verdict, the add zones, and new or removed stocks. A lower moat than in the last run fires `moat_downgrade` (EXIT). For a held stock, a close below the last trade-mode stop adds a review note, not a sell (decision 12). 6 of 6 deliberate breaks fail the tests. The plan check (two runs a week apart) needs a second real run. Update 2026-12-09 (decision 20): the "What changed" list is removed. The moat-downgrade exit and the stop check stay.
---

## Part 5 — Decisions for the user

| # | Decision | Status (2026-11-28) |
|---|---|---|
| 1 | IBKR access | **Decided:** the official IBKR connector. It works in Claude Chat now. P0 connects it to Claude Code. |
| 2 | Report location | **Decided:** a private claude.ai page, published on request. The code first writes `runs/<date>/report.html` (git ignores it), because a publish needs a local file. Update 2026-12-03: each kind of output has one folder in `runs/`: `report/`, `data/`, `journal/`, and `log/`. A full run writes `<date>`, and a daily refresh writes `refresh/<date>`. Update 2026-12-09: decision 19 deletes the daily refresh and its `refresh/` folders. Update 2026-12-10: decision 21 replaces the claude.ai page with a private Vercel site. |
| 3 | Data budget | **Decided:** free sources only: IBKR connector, SEC EDGAR, yfinance. |
| 4 | Short side | **Decided:** none. The portfolio is long-only, always. |
| 5 | SEC User-Agent | **Decided:** the user supplied a name and an email. They are in `.env`, which git ignores. |
| 6 | Currency and tax | **Decided:** out of scope. |
| 7 | ETFs (more than half of the account) | **Replaced by decision 14 (2026-11-29):** ETFs are out of scope. Earlier decision: index ETFs get a "core" card: look-through overlap with the single stocks, index valuation against its own history, and price levels. Thematic and country ETFs get price levels and trend only, marked "outside the method". No DCF for any ETF. |
| 8 | Singapore stocks | **Replaced by decision 14 (2026-11-29):** Singapore stocks are out of scope. Earlier decision: no analysis card. They count in the portfolio totals (weights, P&L, margin) only. No non-EDGAR fundamentals path is needed. |
| 9 | ADRs and other 20-F filers | **Decided (by the workflow, 2026-11-29):** v1 analyzes only 10-K filers that report in the price currency. For an ADR, the price (USD per ADR) and the per-share values (local currency per ordinary share) have different bases, and no free source gives the ADR ratio. No holding is an ADR, and the S&P 500 universe files 10-K. |
| 10 | Discount rate default | **Decided (2026-11-29):** the defaults in `rules.md` §4 (8%; 7% for a wide moat with High predictability and High financial strength; 9–10% for weak or cyclical companies), and the user can set another rate: `/stock-deep-dive T --rate 6` for a new deep dive, or `lsea analyze ... --discount-rate 0.06` for new values from an existing one. |
| 11 | Cyclical companies | **Replaced by decision 17.** Was: trade mode, as the notes say ("trade only", `part-1-notes.md:230`): a stop and a target, no value-based add zones. The value range stays in the analysis for context. |
| 12 | Stop of a held trade-mode stock | **Decided (2026-11-29):** a close below the stop forces a new deep dive. It is not a sell signal. Trade mode keeps the SEC-based thesis-exit triggers. The engine sets the stop below the current close, so P11 compares the close with the stop of the last run. |
| 13 | Exit rule | **Decided (2026-11-29):** sell the whole position at or above the bull value (`levels.json` → `value_exit`), when the price is way above the IV (`part-1-notes.md:121, 209`; `part-2-notes.md:63`). Do not sell only because the price reaches the base value (`part-1-notes.md:233`). A thesis-exit trigger is an exit at any price. This replaces the trim of 25–33% at the bull value. |
| 14 | Scope | **Decided (2026-11-29):** a stock analysis, not a portfolio manager. The holdings give the US stocks to analyze. Dropped: position sizing, caps, exposures, funding from margin, the PM reviewer, ETF cards (P5b), Singapore stocks, and the regime overlay (P12). `/idea-screen` stays, after the holdings review and the report. |
| 15 | Debt gates in the screen | **Decided (2026-11-29):** drop the debt-gate filter from the screen. An unknown gate (for example no interest expense, or an insurer without current assets) failed the screen, and the notes say the gates are for industrial companies. The deep dive still shows the gates, and Debt/EBITDA above 3 stays a thesis-exit trigger. |
| 16 | New stocks | **Decided (2026-11-29):** no screen. `/portfolio-review` analyzes the US stock holdings, then asks which other stocks to include. The user gives a list of tickers or company names. This replaces `/idea-screen` (P10) and decision 15. |
| 17 | Cyclicals, the CapEx phase, and trade mode | **Decided (2026-11-29), as an L/S equity analyst:** (1) A cyclical company gets a value: normalized P/E (the median net margin of 10 years × the latest sales per share × the median positive P/E of 10 years), or mean P/B with more than 2 loss years in 10. Mean P/E and mean P/S on current numbers overstate the value at the peak, so a cyclical cannot use them. A cyclical gets investment levels with a 30% margin of safety for any moat. This replaces decision 11. (2) When CapEx does not level off, `temporary_capex` does not fit. The analyst uses `quality.json` → `suggestion.fallback`, usually `consistent_earnings` (mean P/E), with a kill criterion on the return of the new CapEx. Before, GOOG and MSFT went to `outside_method`. (3) Trade mode becomes STOP-MANAGED, for `outside_method` only. It never gets ADD. A file from an earlier run that breaks the new rules shows "Rerun needed" in the report. |
| 18 | New listings | **Decided (2026-12-04):** a company without 10-K facts and with closes for at most 2 years is a new listing. No method fits without 10-K history, so it is `outside_method`: a stop and a target (decision 12). The engine gives cash, debt, and diluted shares from the latest 10-Q. The debt includes finance leases, as for a 10-K company (2026-12-10: SPCX debt 37,861 + leases 983). It refuses a new listing with fewer than 14 daily bars, because the stop uses a 14-day ATR. A longer price history means a holding-company change (XOM, 2026-11-29). Its annual history is under the old CIK, and v1 refuses it. A trailing-12-month view is not possible before the first 10-K. The 10-Qs do not give the fourth quarter of the year before the listing, and the S-1 has no XBRL facts. |
| 19 | One date per report | **Decided (2026-12-09):** every report is a full review: IBKR holdings, both agents, and new prices on one day. The report header shows one date: the review date. The card does not show the date of its close, the cost, or the gain: the user does not need them (2026-12-10). The daily refresh is deleted (`lsea refresh`, its Windows task, and `refresh/` folders), because it mixed new prices with old research and old holdings. Cost: about $26–33 for each 7-stock report. |
| 20 | No "What changed" list | **Decided (2026-12-09):** the report and the text summary do not list the changes since the last run. The user does not need the comparison. Two action rules still read the last review (`--previous`): the moat-downgrade exit (EXIT) and, for a held stock, the stop check (a close below the last trade-mode stop, decision 12). Without them, a stop never fires from one review to the next. |
| 21 | Report site | **Decided (2026-12-10):** the user opens the reports on a PC and a phone, behind a login, and compares reviews by changing the date in the same layout. `lsea site` writes `runs/site/`: one page per finished review (holdings.json and a report), made again with the current code, and `index.html`, which opens the newest. Each page header has a menu of the review dates. `poe publish` uploads only `runs/site/` from the PC to the Vercel project `lsea-reports` (Vercel CLI). Vercel Authentication protects all deployments, which is free on the Hobby plan. The project has no Git connection, because `runs/` never goes to git. A static site and not Next.js: the pages are static files on the Vercel CDN, so Next.js would add a second toolchain and a rewrite of the report UI, with no gain in speed. The user agreed to put the holdings, the costs, and the analysis on Vercel. |
| 22 | Plain report text | **Decided (2026-12-10):** the agent text uses ASD-STE100 and bullets, because long paragraphs were hard to read (2026-12-03 review: 411 words of `method_reason` and 158 words per red-team point on average). `method_reason`, `variant_view`, and the red-team `summary` are lists. A red-team point is a claim of one sentence and an `evidence` list. `lsea validate` checks the rules that code can check: at most 20 words in a sentence (the user's limit; ASD-STE100 sets 20 for instructions and 25 for descriptions), 2 sentences in a bullet, the bullet counts, and a list of idioms. The agents read the other rules in rules §8. The check is not in the models, so the files of older runs still load: their sentences become the bullets. |

## Risks

- **The broker connector has account access.** Use only the official IBKR connector, and give the agents only its read tools.
- **Free data can fail or change** (yfinance is unofficial). Cache the data, flag gaps, and show the data date in the report.
- **Two valuation methods are not validated** (P2, 2026-11-29). DFCF-Terminal and PSG are `[inferred]`, because the notes do not give their formulas. DFCF-Terminal does not match the StockOracle screens: the screens show it below DFCF-20 for META and MU, but this formula always gives a value at or above DFCF-20. PSG with fair PSG = 1 gives about 5 times the screen value for Mastercard (estimate from approximate inputs). Neither method is a primary method in the Part 2 selection rules. The report shows them only as secondary values until P3 data validates them. Update 2026-12-01: the engine never computed them, so the code was removed.
- **The valuation output depends on the assumptions.** The report shows the range, the sensitivity, and the reverse DCF, not one "true" value.
- **The entry rules lack evidence** (support report, evidence section). The report labels levels as heuristics until the journal and the backtest support them.
- **This is decision support, not advice.** The workflow never trades.
