# LS Equity Analyst Agent

A Claude Code workflow for long-only stock analysis. It reads the US stocks in an IBKR account and adds the stocks that you name. For each stock, it gives an intrinsic value (IV) range, when to exit, and where to add. The output is one HTML report.

The workflow never trades. It is decision support, not advice.

## Setup

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Claude Code.

1. Install the dependencies, the git hooks, and the browser for the UI tests:

   ```sh
   uv sync
   uv run poe setup
   ```

2. Add your SEC contact to `.env`. SEC EDGAR requires it.

   ```
   SEC_USER_AGENT=Your Name you@example.com
   ```

3. Sign in to IBKR when Claude Code asks. The access is read-only. When the sign-in expires, run `/mcp` and sign in to `ibkr` again.

The git hooks run on each commit and push:

- Before a commit, a check blocks `runs/`, `.env`, holdings files, and IBKR account IDs.
- Before a push from `main`, `poe check` runs the lint, format, type, and test checks. It fails below 100% line and branch coverage.

### Commands

Each pipeline step is an `lsea` command. The skills run the steps. You can also run a step yourself:

```sh
uv run lsea --help            # all steps
uv run lsea report --help     # the options of one step
```

`uv run poe --help` lists the development tasks: `setup`, `check`, `format`, `dev-html`, and `publish`.

## How it works

```
/portfolio-review [TICKERS OR COMPANY NAMES] [--rate PERCENT] [--only TICKER,TICKER]
/stock-deep-dive TICKER [--cost PRICE] [--rate PERCENT]
/workflow-review [RUN DATE] [--previous RUN DATE]
```

- `/portfolio-review` analyzes your US stock holdings and the stocks that you name, for example `/portfolio-review INTU, Coca-Cola`. Without names, it asks you.
- `/stock-deep-dive` analyzes one stock. It shows the result in the chat and writes no report.
- `/workflow-review` is a manager review of a finished run. It checks the analyst and red-team work against the rules and the last run. It writes `runs/reviews/<date>.md` and keeps the change backlog in `runs/reviews/backlog.md`.
- `--only` limits the review to the holdings that you list.
- `--rate` sets the discount rate. Without it, the analyst uses 8%: 7% for a strong, steady company, and 9–10% for a weak or cyclical one.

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
        analyst --> levels["peers · analyze · levels<br/>IV range · add zones · exits"]
        levels --> bear["bear-analyst<br/>red-team verdict"]
        bear --> prov["provenance<br/>each number has a source"]
    end
    inputs --> stock --> report["report"] --> site["publish<br/>private site"]

    classDef engine fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef agent fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef source fill:#f3f4f6,stroke:#6b7280,color:#111827
    class snap,resolve,data,levels,prov,report,site engine
    class analyst,bear agent
    class ibkr,names source
    style inputs fill:none,stroke:#9ca3af,stroke-dasharray:4 3
    style stock fill:none,stroke:#9ca3af,stroke-dasharray:4 3
```

- **Blue** steps are the `lsea` engine. The engine calculates every number.
- **Amber** steps are Claude agents. They write only judgment, with the rules in `.claude/skills/stock-deep-dive/references/rules.md`.
- The analysts of all stocks run in parallel. Then the red-team agents of all stocks run in parallel.
- A review of 5 to 7 stocks takes about 20 minutes.
- Data: IBKR positions, SEC EDGAR filings and SIC codes, Yahoo Finance daily prices, and FRED Fed data. The agents also search the web.
- The engine uses the last US close before the review. During US market hours, it does not use the open session.
- Each report is a full review on one date. For new data, run the review again.

### Outputs

```
runs/                              one set of files per review date
├── report/<date>.html             the report: one offline HTML file
├── site/                          one page per review with a date menu, and index.html (lsea site)
├── reviews/                       /workflow-review: one review per run date, and backlog.md
└── data/<date>/                   holdings.json (IBKR snapshot), regime.json (Fed quadrant), one folder per stock
    └── <TICKER>/                  engine: fundamentals, quality, peers, analysis, levels. Agents: inputs, bear
```

- The report has one tile per stock with a value ruler. A click on a tile opens the tabs Value, Peers, Exit, Add, Thesis, Red team, and Data.
- The Value tab gives the IV range, upside ÷ downside, and the growth that the price implies. The Data tab gives ROIC and incremental ROIC.
- A panel above the tiles gives the Fed quadrant of Defiant Gatekeeper, from FRED data. It is information only: no action uses it.
- The stop check and the moat-downgrade exit compare with the last review. Keep the newest data folder and its report.
- When the data of a stock fails, its folder has `refused.txt` with the reason.
- `uv run poe publish` writes `runs/site/` and uploads only that folder to the private Vercel project `lsea-reports`. Only a login with your Vercel account opens it.
- Do not connect the Vercel project to the GitHub repository. A build from GitHub has no `runs/` folder, so it replaces the site with an empty one.

### Actions

```mermaid
flowchart TD
    stock(["Each stock"]) --> q1{"Data failed, or a file<br/>is missing or invalid?"}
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

- The IV is the base value.
- An add zone is an intact support zone below base value × (1 − margin of safety). The report shows up to 3 add zones.
- In a 10-year test of 35 US stocks, support zones bounced no more often than random levels (`worklog/zone-test.md`, `scripts/zone_test.py`). The margin of safety is the reason to add. A zone only gives a price for each part.
- The margin of safety is the gap from the base value down to the bear value. The engine limits it to the range 15% to 30%. It is 30% for a company with no moat and for each cyclical company.
- Thesis-exit triggers:
  - Revenue and operating cash flow fall 2 years in a row. Banks and other financial companies use net income in place of cash flow.
  - Debt/EBITDA is above 3. The debt includes finance leases.
  - The moat is lower than in the last review.
- Review triggers add a note. They do not change the action:
  - The price is 20% below your cost.
  - The stock trails SPY by 15% over 12 months.
  - A STOP-MANAGED holding closes below the stop of the last review.
