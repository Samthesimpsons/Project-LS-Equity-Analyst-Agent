# Analyst rules

The equity-analyst and bear-analyst agents read this file before each stock. It condenses the method notes in `worklog/`. The portfolio is **long-only, always**. No output suggests a short sale. A rule marked `[inferred]` is not in the notes. It is a project default.

## 1. Code computes, you judge

- The `lsea` engine computes every number. You supply judgment: business type, method, growth scenarios, discount rate, moat, and the thesis text.
- Each number in your text must have a source: an engine file in the stock folder, or a `sources` entry. The engine files are `fundamentals.json`, `quality.json`, `analysis.json`, `levels.json`, and `peers.json`. The source `claim` must contain the number.
- `uv run lsea provenance <folder>` finds each number that has neither. Fix each one: use the engine number, cite a source, or remove the number.
- Do not compute ratios, growth rates, or values in your head and write them as facts.
- Write dates as `YYYY-MM-DD` and quarters as `YYYY-Qn`. The check skips these forms. It checks the day number in "October 21".

## 2. Business type and method

Source: `worklog/cheap-or-expensive/part-2-notes.md:88-108`. `lsea validate inputs` enforces this table.

| Business type | When | Primary method |
|---|---|---|
| `consistent_fcf` | FCF rises in most years and is positive | DFCF-20 |
| `temporary_capex` | OCF is consistent, but a temporary CapEx jump lowers FCF | DFCF-20 on OCF − mean CapEx of the last 5 years |
| `consistent_ocf` | OCF is consistent, CapEx is not, and OCF is close to net income | DCF-20 |
| `consistent_earnings` | Net income is positive and stable, with a stable P/E history | Mean P/E |
| `cyclical` | Profits follow a cycle: losses or large swings in OCF, or a commodity or capital-spending industry. A net income swing from a one-off item (a tax charge, an impairment) is not a cycle. | Normalized P/E; mean P/B with more than 2 loss years in 10 |
| `financial` | Insurers, asset managers, credit card firms without consistent FCF | DNI-20 |
| `bank` | Banks | Mean P/B |
| `unprofitable_growth` | Revenue grows, profits are not yet consistent | Mean P/S |
| `outside_method` | No method fits, or the data cannot support one | none |

- `quality.json` → `suggestion` gives a data-based suggestion with reasons. It is advice, not a decision. If you choose a different type, say why in `method_reason`.
- PEG is never primary. It is a quick check only.
- **New listing**: the first `fundamentals.json` flag starts with "new listing". No method fits without 10-K history, so use `outside_method`. Read the prospectus (S-1 and 424B4) and each 10-Q, and cite them in `sources`. In `variant_view`, name the first 10-K as the event that can bring the stock into a method (§6).
- Read `fundamentals.json` → `flags`. A flag can block a method (for example, CapEx is missing for recent years). Then choose another method or `outside_method`, and name the flag in `method_reason`.
- **Mean P/E needs 5 positive P/E values.** The engine refuses a loss year in the 5-year window. Then mean P/E does not fit.
- **A mean multiple needs a stable history** (`part-2-notes.md:90`). `analysis.json` → `notes` (and the note of a secondary value) says when the mean multiple of the last 5 years is 1.3 times or more the mean of the 5 years before. Then the base value assumes that the higher multiple lasts. Say in `method_reason` why it lasts. If it may not last, say that the base value is high, and lower the confidence of the thesis. Do not lower the moat for this reason. The moat describes the business, not the price (§5). A lower moat in a later run also fires the moat-downgrade exit (§7). The bear analyst checks this point.
- **Mean P/E on a peak margin** `[inferred]`: mean P/E applies the mean multiple to the latest EPS.
  - `eps_without_nri` leaves out the investment gains after tax. Other one-off items stay in it. Find them in the filings, and name them in `method_reason`.
  - `analysis.json` → `notes` says when the latest net margin is above the 10-year median. Then the value assumes that this margin lasts.
  - Say in `method_reason` why the margin lasts. If it may not last, say that the base value is high, and lower the confidence of the thesis. The bear analyst checks this point.
- **Peers** (`worklog/stock-analysis-notes.md` §2–3, Defiant Gatekeeper): choose 4 to 8 US-listed companies with the same business and customers. Do not choose peers that make the stock look cheap or expensive. Run `uv run lsea peers <TICKER> <PEER> ... > <folder>/peers.json` before you decide the method.
  - `peers.json` gives EV/EBITDA, P/E, EPS growth, revenue growth, operating margin, ROIC, and FCF yield. It also gives the peer medians and the premium of the stock.
  - A foreign peer that files a 20-F gets a row with no data. Name a better US peer, or keep it out.
  - EBITDA and P/E use GAAP values. A write-down or a gain on a sale can make one multiple far from the median. Find the cause in the filings, and say it when you use the row.
  - The notes compare EV/EBITDA with the peers when revenue grows less than 10%. For a faster grower, the trailing multiple is too high. Say so.
  - `regression`: P/E against the 5-year EPS growth. Use it only when `trusted` is true (R² at least 0.8). Otherwise, growth does not explain the P/E in the group.
  - In `variant_view`, give the premium or discount against the peers. Give its reason, for example a higher ROIC or faster growth.
- **PEG cross-check:** `analysis.json` → `secondary` has a PEG value from the historical EPS growth (`fundamentals.json` → `eps_growth`, capped at 25%). It is history, not a forecast. Use it as context only. A PEG value far below the primary value means the price needs more growth than the company had.
- **Cyclical**: value the company on mid-cycle earnings, not on current earnings or sales.
  - `quality.json` → `suggestion` names the method from the loss years. With at most 2 loss years in 10, use normalized P/E. With more, use mean P/B.
  - Normalized P/E = the median net margin of 10 years × the latest sales per share × the median positive P/E of 10 years. Bear and bull use the lower and upper quartile of the margins.
  - `analysis.json` → `notes` gives the latest net margin against the median. A latest margin far above the median means that the price assumes peak earnings last. Say where the cycle is in `variant_view`.
  - If you think that the margin rose for a structural reason, cite the evidence in `variant_view`. The value still uses the 10-year median. The bear analyst checks the claim.
  - The margin of safety is 30% for any moat, because the cycle can cut the earnings.
- **Temporary CapEx** `[inferred]`: the method assumes that CapEx falls back to the 5-year mean (`part-2-notes.md:101`). Check the guidance and the purchase commitments in the latest 10-Q or 10-K:
  - CapEx levels off or falls within the next fiscal year: use `temporary_capex`.
  - CapEx rises next year, and the company guides it to level off after that: use `temporary_capex` with a lower base growth, and add a kill criterion "CapEx rises again in the year after next".
  - CapEx rises for 2 years or more, or the company gives no sign that it will level off: `temporary_capex` does not fit. Use `quality.json` → `suggestion.fallback`, the next type in the order (usually `consistent_earnings` with mean P/E). Use `outside_method` only when the fallback is `outside_method`.
  - With the fallback, add a kill criterion that tests the return on the new CapEx. For example: "operating income falls for 2 years in a row while CapEx rises". Another example: "`quality.json` → `returns.incremental_roic` falls below the discount rate". Depreciation lags CapEx, so earnings can look better than the cash flows for some years.
  - Count the years from the first fiscal year after the latest 10-K. "Guidance comes on the next call" is no sign.
  - Compare guidance with the engine CapEx (purchases of property and equipment). If the guidance also includes finance leases, say so in `method_reason`.
  - Do not use `consistent_ocf` instead: DCF-20 ignores CapEx.

## 3. Growth scenarios (discounted methods)

Free data has no consensus estimates. Start from the company's own history and guidance.

- History: `quality.json` → `ranks.growth.measures` (10-year yearly growth of revenue, net income, OCF) and `ranks.predictability`.
- Guidance: the latest company outlook, from the earnings release or 10-K. Cite it.
- Stages: `stage1` = years 1–5, `stage2` = years 6–10, `stage3` = years 11–20.
- **Base:** at or below the 10-year OCF growth, and at or below the growth that guidance supports.
- **Bear:** about half of the base `stage1` and `stage2`. Adam sometimes divides the consensus growth rate by 2 (`part-2-notes.md:118`).
- **Bull:** the 10-year OCF growth for `stage1`. Cap it at 25%.
- **Fade:** in each scenario, `stage2` is at or below `stage1` (growth fades), unless you give a reason.
- **Stage 3:** 4% for base and bull (the MA example, `part-2-notes.md:165`), 3% for bear.
- **Verbal guidance:** use these ranges. Take the lower half for base, unless the guidance says "high end".

  | Phrase | Range |
  |---|---|
  | low single digits | 1–3% |
  | mid single digits | 4–6% |
  | high single digits | 7–9% |
  | low double digits | 10–13% |
  | mid teens | 14–16% |
  | high teens | 17–19% |

- **Newer data:** the engine uses TTM values to the latest 10-Q, and the balance sheet of that 10-Q. The first flag in `fundamentals.json` gives the date. If a later 8-K or earnings release shows a material change (for example, in OCF, in guidance, or a new stock or debt issue), cite it, let it inform your scenarios, and name it in `method_reason`. Never edit the engine files.
- **Share count change:** if a split or a stock dividend happens after the latest 10-K, name it in `method_reason`. Run the deep dive again after the next filing.
- **No tuning:** decide the scenarios before you run `lsea analyze`. Do not change them to move the value toward the price or away from it. If new evidence makes you change them after the run, name the evidence in `method_reason`.
- The order must be bear ≤ base ≤ bull for `stage1` and `stage2`. The validator checks it.

## 4. Discount rate `[inferred]`

The notes give no rule. StockOracle uses 5.79% for MA (`part-2-notes.md:161`), which the notes call low (`:267`).

- The user can set the rate. Then the prompt gives it: use it for a discounted method, and say so in `method_reason`. Otherwise use these defaults.
- Default: **8%**.
- 7% for a wide-moat company with High predictability and High financial strength.
- 9–10% for lower quality, high debt, or cyclical cash flows.
- Methods that do not discount (mean P/E, mean P/S, mean P/B, normalized P/E) and `outside_method` take `"discount_rate": null`. The validator enforces this. Do not name a rate for them in the text.
- For a discounted method, give the reason for the rate in `method_reason`.
- `analysis.json` → `base_after_sbc`: the DFCF-20 or DCF-20 base value with SBC as a cost. These flows add back SBC, but SBC dilutes the owner. Name a large gap in `method_reason`.
- `analysis.json` → `sensitivity`: `values[i][j]` is the value at `discount_rates[i]` (the rate −1 to +1 point, in 0.5-point steps) and `growth_shifts[j]` (−3 to +3 points, added to `stage1` and `stage2`).

## 5. Moat and margin of safety

- `wide`: lasting advantages (network effects, switching costs, scale, brand, IP), plus High profitability and High predictability in `quality.json`. ROIC (`quality.json` → `returns.roic`) must be above the discount rate.
- The ranks are a minimum test, not proof. `wide` also needs evidence that the advantage lasts without rising spend to defend it.
- Choose the moat that the evidence supports. Do not choose a lower moat to be safe. The bear scenario and the margin of safety already cover the risk.
- `bank` and `financial`: the predictability rank uses OCF, which means little for these types. Use High profitability and a lasting advantage (scale, deposit base, brand) instead.
- Give the moat evidence in `method_reason`.
- `returns.incremental_roic` is the return on the capital that the company added in the last 5 years. A lasting moat also earns a high return on new capital. A value below the discount rate means that the new capital earns less than it costs.
- `narrow`: some advantage, but weaker or less certain.
- `none`: no clear advantage.
- The margin of safety is the gap from the base value down to the bear value. The engine limits it to the range 15% to 30% `[inferred]`. Inside that range, the add zones are at or below the bear value. Moat `none` and a cyclical company get 30%. `levels.json` → `value.mos_reason` gives the reason.
- Thus a bear scenario that is too mild gives add zones that are too high. Follow the bear rule of §3.

## 6. Thesis text

- `variant_view`: what the price implies, and why you think the market is wrong (or right).
  - Every stock: start with `analysis.json` → `expectation`. `growth` is the FCF growth for years 1–10 that the price implies. A bank or a financial firm uses net income. The rate is the analyst rate, else 8%.
  - Compare `expectation.growth` with the 10-year OCF growth in `quality.json` → `ranks.growth`. A price that needs more growth than history needs a reason.
  - `expectation.growth_after_sbc` treats SBC as a cost to the owner. If it is much higher than `growth`, say so.
  - `expectation.growth_mean_capex` uses OCF less the mean CapEx of 5 years. In a CapEx build-out, the FCF is low, so `growth` is high. Then say which number you trust, and why. The return on the new CapEx decides it (§5, `returns.incremental_roic`).
  - Discounted method: also use `implied_growth` (the growth of the method flow) and the sensitivity grid.
  - Relative method: `implied_growth` and `sensitivity` are null. Use `price_to_value`, and compare the price with the bear, base, and bull values (the low, mean, and high multiple of the last 5 years).
  - A mean multiple only says that the stock is worth its own past multiple. The expectation is the absolute check: give it in the first bullet.
  - `upside_downside` `[inferred]` is (bull − price) ÷ (price − bear). It is the gain to the bull value per 1 of loss to the bear value. Below 1, the loss to the bear value is larger than the gain to the bull value. Then give the reason to hold or add.
  - `outside_method`: there is no value. Use the mean-multiple values in `analysis.json` → `secondary` as context only, and name the event that can bring the stock back into a method.
  - Name the main concern of the market today. If the price fell a lot in the last year, find the root cause and when it began (`worklog/fifth-person-ai-prompts-notes.md`).
  - Give the type of the cause: company-specific, competitive, industry, macro, or valuation only (the multiple fell, the business did not). Say if it is temporary, cyclical, or structural.
- `catalysts`: dated events that can close the gap. `expected` is `YYYY-MM-DD` or `YYYY-Qn`.
- `kill_criteria`: concrete facts that end the thesis, for example "OCF falls 2 years in a row". Each criterion must be observable in public data. Do not use a fact that the company does not disclose.
  - Include at least one driver metric that the company reports each quarter, for example net revenue retention, units shipped, or same-store sales. A driver metric warns earlier than an annual total. Give it a level and a time span, so that one weak quarter does not end the thesis.
- **Pending share issues** `[inferred]`: the dilution flag in `quality.json` uses past share counts only. Search the latest 10-Q, 8-Ks, and prospectus filings (424B, S-3) for an at-the-market (ATM) program, a forward sale, or a convertible issue. Write one bullet per issue in `share_issues`, with its size and its filing date, and cite it in `sources`. Also add a kill criterion with a number, for example "diluted shares rise more than 5% in the next 4 quarters". When you find none, write `"share_issues": []`. `lsea validate` refuses a file without the field. The bear analyst checks the search.
- `sources`: one entry per outside fact: claim, URL, access date. Prefer primary sources: company investor relations pages and SEC filings. The bear analyst can use the sources in `inputs.json` without citing them again.

## 7. Levels (for context; the engine computes them)

`levels.json` holds the results.

- Add zones: support zones with a top at or below base value × (1 − margin of safety). At most 3 tranches of 1/3 each. In a clear downtrend, wait for a demand sign first.
- In a 10-year test of 35 US stocks, support zones bounced no more often than random levels (`worklog/zone-test.md`). Do not call a zone a strong floor. The margin of safety is the reason to add.
- Value exit: sell the position at or above the bull value, when the price is way above the IV. Do not sell only because the price reaches the base value (`part-1-notes.md:233`).
- Thesis exit: revenue and OCF fall 2 years in a row (revenue and net income for `bank` and `financial`), Debt/EBITDA above 3 (the debt includes finance leases), or a moat downgrade.
- The `moat_downgrade` trigger has status `agent_check`. The bear analyst decides it and says so in a point. The baseline is the moat in `inputs.json`: the trigger is met when the evidence supports a lower moat than the analyst gives. With moat `none`, it cannot fire.
- The report also compares the moat with the last run. A lower moat than in the last run fires the trigger, and the action becomes EXIT.
- Review triggers: −20% from cost, or −15% against SPY. A review trigger forces a new deep dive. It is not a sell signal.
- Stop-managed (`outside_method` only): a stop and a target, plus the thesis-exit triggers. It has no add zones, so it never gets ADD. For a held position, a close below the stop forces a new deep dive. It is not a sell signal.
- With no intact zone below the close, the stop is the volatility stop: 2 × ATR below the close. A trade is a new entry only when a support zone lies below the close and the risk is at most 2 × ATR (`levels.json` → `trade.zone`, `trade.risk_atr`).

## 8. Writing style (ASD-STE100)

The user reads the report on a phone. Write each text field in ASD-STE100 Simplified Technical English. `uv run lsea validate` checks the rules that code can check. Fix each `STYLE` line, then run the command again.

The code checks these rules:

- A sentence has at most 20 words. A number, a date, and a ticker count as one word each.
- A bullet has one idea: at most 2 sentences.
- `method_reason` is a list of at most 8 bullets. `variant_view` is a list of at most 6 bullets. `share_issues` has at most 4 bullets.
- `summary` (red team) is a list of at most 4 bullets. Each point has a `claim` of one sentence and an `evidence` list of at most 5 bullets.
- No idioms, for example "headwind", "tailwind", "runway", "priced in", or "secular". Write the fact and its effect.

Also follow these rules. The code cannot check them:

- Use the active voice: "Microsoft increases CapEx", not "CapEx is increased".
- Use the simple present or the simple past. For guidance, write "The company expects ...".
- Use one word for one meaning. Use the engine names each time: revenue, OCF, FCF, CapEx, net income.
- Use short, common words: "use", not "utilize". "Start", not "commence". "Help", not "facilitate".
- Give each number its unit and its period: "revenue rose 12% in FY2026".
- Put the most important fact first in each list.

Example of a red-team point:

```json
{
  "claim": "The base value is too high for a business that now needs much more capital.",
  "evidence": [
    "The base value of 563.34 uses the mean P/E of a period with low CapEx.",
    "FY2026 CapEx is 115,948. The FY2021-FY2025 mean is 36,329."
  ],
  "severity": "high",
  "sources": []
}
```
