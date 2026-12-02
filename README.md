# LS Equity Analyst Agent

A Claude Code workflow for long-only stock analysis. It reads the US stocks in an IBKR account and adds the stocks that you name. For each stock, it gives an intrinsic value (IV) range, when to exit, and where to add. The output is one HTML report.

The workflow never trades. It is decision support, not advice.

## Setup

1. Install the dependencies: `uv sync`.
2. Put your SEC contact in `.env`: `SEC_USER_AGENT=Your Name you@example.com`. SEC EDGAR requires it, and the engine stops without it.
3. Install the git hooks: `uv run lefthook install`. Before each commit, a check blocks `runs/`, `.env`, holdings files, and IBKR account IDs. Before each push from `main`, `poe check` must pass.
4. Sign in to IBKR when Claude Code asks. `.mcp.json` requests only the `mcp.read` scope.

## Run

```
/portfolio-review [TICKERS OR COMPANY NAMES] [--rate PERCENT] [--only TICKER,TICKER]
/stock-deep-dive TICKER [--cost PRICE] [--rate PERCENT]
```

- `/portfolio-review` analyzes your US stock holdings and the stocks that you add, for example `/portfolio-review INTU, Coca-Cola`. Without names, it asks you.
- `--rate` replaces the default discount rate (8%).
- `--only` limits the run to some holdings.
- `/stock-deep-dive` analyzes one stock.

## Daily refresh

`uv run lsea refresh` updates the latest run with new data. It uses no agent, no IBKR access, and no Claude tokens.

- It makes `runs/data/refresh/<today>/` from the latest run folder that has `holdings.json` and a report.
- It copies the holdings snapshot, and for each stock the newest agent files (`inputs.json`, `bear.json`). These can come from a later `/stock-deep-dive`.
- It downloads new prices and SEC data, computes the engine files, and writes the report (`runs/report/refresh/<date>.html`) and the journal (`runs/journal/refresh/<date>.csv`).
- The report header shows the date of the analyst view. The agent text keeps the numbers of that day.
- If a run of today exists, it does nothing.

On WSL, a Windows Task Scheduler task runs the refresh from Tuesday to Saturday at 07:00, after each US close:

```
bash scripts/refresh_task.sh install   # register the task
bash scripts/refresh_task.sh status    # last run and next run
bash scripts/refresh_task.sh remove    # delete the task
```

The output goes to `runs/log/refresh/<date>.log`. The task wakes the PC from sleep, and it runs a missed refresh when the PC is on again. After you buy or sell, run `/portfolio-review`: the refresh does not read IBKR.

## Roles

| Part | Job |
|---|---|
| `lsea` engine (`src/lsea/`) | Gets the data and computes every number: values, levels, triggers, and actions. |
| `equity-analyst` agent | Researches the business. Chooses the business type, method, growth scenarios, discount rate, and moat. Writes the thesis and kill criteria. |
| `bear-analyst` agent | Red team. Finds the strongest case against the stock and gives a verdict. |
| Skills (`.claude/skills/`) | Run the steps in order and check each output. |

The agents write judgment only. The rules for the agents are in `.claude/skills/stock-deep-dive/references/rules.md`.

Data sources: IBKR positions (read-only), SEC EDGAR annual 10-K data and SIC codes, and Yahoo Finance daily prices. During US market hours, the engine uses the last close: it leaves out the bar of the open session. The engine caches SEC data for 7 days and prices for 1 day in `.cache/`.

## Steps of `/portfolio-review`

1. Read the IBKR positions into `holdings.json`. `lsea check-snapshot` checks them against the broker totals.
2. Select the US stocks and their cost (`lsea us-stocks`).
3. Ask for added stocks. `lsea resolve` finds the ticker for each name. If a name has more than one match, you choose.
4. Get the data for each stock (`lsea fundamentals`, `lsea quality`).
5. Start one `equity-analyst` agent per stock, in parallel. Each agent runs `lsea analyze`.
6. Compute the levels for each stock (`lsea levels`).
7. Start one `bear-analyst` agent per stock, in parallel.
8. Check that each number in the agent text comes from an engine file or a cited source (`lsea provenance`). A failure gets one fix round.
9. Write the report and compare it with the last run (`lsea report --previous`).

Each stock uses 2 agents. A run with 5 stocks takes about 15 minutes.

## Outputs

Each kind of output has one folder. A full run (`/portfolio-review` or `/stock-deep-dive`) writes `<date>`, and a daily refresh writes `refresh/<date>`:

```
runs/
├── report/<date>.html            the report
├── report/refresh/<date>.html
├── data/<date>/                  the data: holdings.json (IBKR snapshot) and one <TICKER>/ folder per stock
├── data/refresh/<date>/
├── journal/<date>.csv            one row per stock, for a later test of the levels
├── journal/refresh/<date>.csv
└── log/refresh/<date>.log        the output of the daily refresh task
```

The refresh and the "what changed" section read the data folders. Keep at least the newest one.

| File in `<TICKER>/` | Written by | Content |
|---|---|---|
| `fundamentals.json` | engine | Price, shares, debt, cash, cash flows, EPS and its 5-year growth, 10 years of P/E, P/S, P/B, and net margin, sources, data flags |
| `quality.json` | engine | Debt checks, quality ranks, earnings-quality flags, suggested business type (with a fallback type when CapEx does not level off) |
| `inputs.json` | analyst | Business type, method, growth scenarios, discount rate, moat, thesis, catalysts, kill criteria, sources |
| `analysis.json` | engine | IV range (bear, base, bull), price ÷ IV, implied growth, sensitivity grid, cross-checks (mean multiples, normalized P/E, PEG), engine notes |
| `levels.json` | engine | Support zones, trend, add zones, value exit, thesis-exit and review triggers, stop and target of a stop-managed stock |
| `bear.json` | red team | Verdict, summary, and points with severity and sources |
| `refused.txt` | skill | The reason that the engine cannot analyze the stock |

The report is one offline file with no external resources. It contains:

- A grid of stock tiles, holdings first, then added stocks. Each tile has a value ruler. The ruler shows the price, the IV range, the base value, the add zones, and the trade levels.
- A toolbar that filters the tiles by action, role, and text, and sorts them by action, ticker, or price ÷ IV.
- A detail view per stock, with tabs: Value, Exit, Add, Thesis, Red team, and Data. The arrow keys go to the next or previous stock. Esc closes the view.
- The changes since the last run, and the method notes.

Without JavaScript, the report shows all the details in one column. The claude.ai page is published only on request.

`poe dev-html` serves a report preview on 127.0.0.1:

- Without options, it shows a mock run from `scripts/mock_run.py`. The made-up stocks show each action and each card state.
- `--run runs/data/<date>` shows a real run folder.
- Each page load renders the report in a new process from the current code.
- The open page reloads when a file in `src/lsea/`, `scripts/`, or `tests/fixtures/` changes.
- `--port N` sets the first port to try (default 8000). A busy port moves to the next one.

The preview never writes a report or the journal.

## Actions

The engine gives each stock one action. The first rule that matches wins:

1. **NOT ANALYZED**: the data failed, or a file is missing. "Rerun needed" means that a file from the run breaks a rule that changed after the run.
2. **EXIT**: a thesis-exit trigger fired, the red team finds the thesis broken, or the price is at or above the bull value. A stock that you do not hold gets WAIT.
3. **STOP-MANAGED**: no method fits (`outside_method`), so the stock has no value. The card gives a stop and a target. It never gets ADD. "No new entry" means that no support lies below the price, or the risk is above 2 × ATR.
4. **ADD**: the price is in an add zone. Add zones are support zones below base value × (1 − margin of safety). The margin is 15% for a wide moat and 30% for other moats. A cyclical stock always uses 30%.
5. **HOLD** or **WAIT**: no rule above matches.

The final IV is the base value. A cyclical stock uses normalized P/E: the median net margin of 10 years × the latest sales per share × the median P/E of 10 years. With more than 2 loss years in 10, it uses mean P/B.

Thesis-exit triggers:
- Revenue and operating cash flow fall 2 years in a row. Banks and insurers use net income.
- Debt/EBITDA is above 3.
- The moat is lower than in the last run.

A review trigger adds a note, not a sell signal. The review triggers are −20% from cost, −15% against SPY, and a close below the last trade stop.

## Safety

- IBKR access is read-only. Three layers make sure of it, and none depends on Claude's judgment:
  1. The project `ibkr` server (`.mcp.json`) signs in with the scope `mcp.read`, which gives only read tools.
  2. The hook `.claude/hooks/ibkr_read_only.py` runs before each MCP tool call. It allows only a fixed list of read tools of the project `ibkr` server. It blocks every other IBKR tool, also tools that IBKR adds later. If the hook cannot run, the call is blocked.
  3. `.claude/settings.json` denies every tool of the claude.ai IBKR connector, which has order tools, and the IBKR order and account-change tools. Deny rules block in every permission mode.
- The IBKR sign-in has no refresh token. When it expires, run `/mcp` and sign in to `ibkr` again.
- `runs/`, `.env`, and `.cache/` stay out of git.
- The workflow never prints or writes the IBKR account ID.

## Development

```
uv run poe check           # lint, format check, type check, and offline tests (the pre-push hook)
uv run poe format          # fix the lint errors that ruff can fix, then format the code
uv run pytest              # offline tests
uv run pytest -m live -s   # tests that download from SEC EDGAR and Yahoo Finance
uv run lsea --help         # engine commands
uv run lsea refresh        # daily refresh of the latest run, no agent
poe dev-html               # report preview with mock data on 127.0.0.1
```

| Path | Content |
|---|---|
| `src/lsea/valuation.py` | Valuation methods: DFCF-20, DCF-20, DNI-20, mean P/E, P/S, P/B, normalized P/E, and PEG. |
| `src/lsea/data/` | SEC EDGAR, Yahoo Finance, and the cache |
| `src/lsea/quality.py` | Debt checks, ranks, earnings flags, business-type suggestion |
| `src/lsea/levels.py` | Support zones, add zones, exits, triggers, stop-managed plans |
| `src/lsea/report.py` | Report, actions, and journal |
| `src/lsea/provenance.py` | Number-source check for the agent text |
| `src/lsea/pipeline.py` | Engine steps that the CLI and the daily refresh share |
| `scripts/refresh_task.sh` | Windows Task Scheduler task for the daily refresh |
| `worklog/plans/portfolio-review-workflow-plan.md` | Plan, decisions, and phase results |
| `worklog/engine-sources.md` | Source of each engine value, or `[inferred]` |
| `worklog/` (other folders) | Context for the coding agents: method notes, research, and source transcripts |
