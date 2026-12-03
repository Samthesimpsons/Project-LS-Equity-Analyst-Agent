# LS Equity Analyst Agent

A Claude Code workflow for long-only stock analysis. It reads the US stocks in an IBKR account and adds the stocks that you name. For each stock, it gives an intrinsic value (IV) range, when to exit, and where to add. The output is one HTML report.

The workflow never trades. It is decision support, not advice.

## Setup

You need **[uv](https://docs.astral.sh/uv/getting-started/installation/)**.

```sh
uv sync                    # create .venv/ if necessary, then install all dependencies and dev tools (poe, ruff, ty, lefthook)
uv run poe setup           # install the lefthook git hooks (the private-data check before each commit, poe check before each push) and the browser of the report UI tests
source .venv/bin/activate
```

Then:

1. Put your SEC contact in `.env`: `SEC_USER_AGENT=Your Name you@example.com`. SEC EDGAR requires it, and the engine stops without it.
2. Sign in to IBKR when Claude Code asks. `.mcp.json` requests only the `mcp.read` scope.

The pre-commit hook blocks `runs/`, `.env`, holdings files, and IBKR account IDs. The pre-push hook runs `poe check` (lint, format check, type check, and tests) before each push from `main`. It fails below 100% line and branch coverage. The tests include the report UI in a headless browser.

### Commands

Each pipeline step is an `lsea` command. The skills and the daily refresh run them. You can also run each step by hand:

```sh
uv run lsea --help            # all steps
uv run lsea report --help     # the arguments of one step
```

The development tasks (`setup`, `check`, `format`, `dev-html`) are [poe](https://poethepoet.natn.io) tasks: `uv run poe --help`.

## How it works

```
/portfolio-review [TICKERS OR COMPANY NAMES] [--rate PERCENT] [--only TICKER,TICKER]
/stock-deep-dive TICKER [--cost PRICE] [--rate PERCENT]
```

`/portfolio-review` analyzes your US stock holdings and the stocks that you name, for example `/portfolio-review INTU, Coca-Cola`. Without names, it asks you. `/stock-deep-dive` analyzes one stock. `--rate` replaces the default discount rate (8%), and `--only` limits the run to some holdings.

```mermaid
flowchart LR
    subgraph inputs [Inputs]
        direction TB
        ibkr[("IBKR positions<br/>read-only")] --> snap["holdings.json<br/>check-snapshot · us-stocks"]
        names(["Stocks that you name"]) --> resolve["resolve"]
    end
    subgraph stock [Per stock, in parallel]
        direction TB
        data["fundamentals · quality<br/>SEC EDGAR · Yahoo Finance"] --> analyst["equity-analyst<br/>method · growth · moat · thesis"]
        analyst --> levels["analyze · levels<br/>IV range · add zones · exits"]
        levels --> bear["bear-analyst<br/>red-team verdict"]
        bear --> prov["provenance<br/>each number has a source"]
    end
    inputs --> stock --> report["report · journal"]

    classDef engine fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef agent fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef source fill:#f3f4f6,stroke:#6b7280,color:#111827
    class snap,resolve,data,levels,prov,report engine
    class analyst,bear agent
    class ibkr,names source
    style inputs fill:none,stroke:#9ca3af,stroke-dasharray:4 3
    style stock fill:none,stroke:#9ca3af,stroke-dasharray:4 3
```

- **Blue** steps are the `lsea` engine. It computes every number.
- **Amber** steps are agents. They write judgment only, with the rules in `.claude/skills/stock-deep-dive/references/rules.md`.
- Each stock uses 2 agents, and the agents of all stocks run in parallel. A run with 5 stocks takes about 15 minutes.
- Data: IBKR positions (read-only), SEC EDGAR 10-K data and SIC codes, and Yahoo Finance daily prices. During US market hours, the engine uses the last close.

### Daily refresh

```mermaid
flowchart LR
    latest[("latest data folder")] -->|"holdings + newest agent files"| new["data/refresh/DATE<br/>engine files again"]
    web[("SEC EDGAR · Yahoo Finance")] -->|"new data"| new
    new --> out["report · journal"]

    classDef engine fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef source fill:#f3f4f6,stroke:#6b7280,color:#111827
    class new,out engine
    class latest,web source
```

`uv run lsea refresh` makes a new run from the latest run, with new data. It uses no agent, no IBKR access, and no Claude tokens. The agent text keeps the numbers of its own day, and the report header shows that date. When the latest run already has the newest US close, the refresh does nothing.

A Windows Task Scheduler task runs the refresh from Tuesday to Saturday at 07:00, after each US close. It wakes the PC, and it runs a missed refresh later. After you buy or sell, run `/portfolio-review`: the refresh does not read IBKR.

```
bash scripts/refresh_task.sh install   # register the task (also: status, remove)
```

### Outputs

```
runs/                              a full run writes <date>, a daily refresh writes refresh/<date>
├── report/[refresh/]<date>.html   the report: one offline HTML file
├── data/[refresh/]<date>/         holdings.json (IBKR snapshot) and one folder per stock
│   └── <TICKER>/                  fundamentals, quality, analysis, levels (engine); inputs (analyst); bear (red team)
├── journal/[refresh/]<date>.csv   one row per stock, for a later test of the levels
└── log/refresh/<date>.log         the output of the daily refresh task
```

The report has one tile per stock with a value ruler, and a detail view with the tabs Value, Exit, Add, Thesis, Red team, and Data. The refresh and the "what changed" section read the data folders, so keep at least the newest one.

### Actions

```mermaid
flowchart TD
    stock(["Each stock"]) --> q1{"Data failed or<br/>a file is missing?"}
    q1 -->|yes| na["NOT ANALYZED"]
    q1 -->|no| q2{"Thesis-exit trigger,<br/>thesis broken, or<br/>price ≥ bull value?"}
    q2 -->|yes| exit["EXIT<br/>WAIT if not held"]
    q2 -->|no| q3{"No method fits?"}
    q3 -->|yes| sm["STOP-MANAGED<br/>stop and target, never ADD"]
    q3 -->|no| q4{"Price in an<br/>add zone?"}
    q4 -->|yes| add["ADD"]
    q4 -->|no| hold["HOLD<br/>WAIT if not held"]

    classDef red fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    classDef green fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef amber fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef grey fill:#f3f4f6,stroke:#6b7280,color:#111827
    class exit red
    class add green
    class sm amber
    class na,hold grey
```

- The IV is the base value. An add zone is a support zone below base value × (1 − margin of safety). The margin is 15% for a wide moat, and 30% for other moats and for each cyclical stock.
- Thesis-exit triggers: revenue and operating cash flow fall 2 years in a row (net income for banks and insurers), Debt/EBITDA is above 3, or the moat is lower than in the last run.
- Review triggers add a note, not a sell signal: −20% from cost, −15% against SPY, or a close below the last trade stop.

## Safety Guardrails

- IBKR access is read-only. Three layers make sure of it, and none depends on Claude's judgment:
  1. The project `ibkr` server (`.mcp.json`) signs in with the scope `mcp.read`, which gives only read tools.
  2. The hook `.claude/hooks/ibkr_read_only.py` runs before each MCP tool call. It allows only a fixed list of read tools of the project `ibkr` server. It blocks every other IBKR tool, also tools that IBKR adds later. If the hook cannot run, the call is blocked.
  3. `.claude/settings.json` denies every tool of the claude.ai IBKR connector, which has order tools, and the IBKR order and account-change tools. Deny rules block in every permission mode.
- The IBKR sign-in has no refresh token. When it expires, run `/mcp` and sign in to `ibkr` again.
- `runs/`, `.env`, and `.cache/` stay out of git.
- The workflow never prints or writes the IBKR account ID.
