# Analyst rules

The equity-analyst and bear-analyst agents read this file before each stock. It condenses the method notes in `docs/`. The portfolio is **long-only, always**. No output suggests a short sale. A rule marked `[inferred]` is not in the notes. It is a project default.

## 1. Code computes, you judge

- The `lsea` engine computes every number. You supply judgment: business type, method, growth scenarios, discount rate, moat, and the thesis text.
- Each number in your text must come from an engine file in the stock folder (`fundamentals.json`, `quality.json`, `analysis.json`, `levels.json`), or from a source that you cite in a `sources` entry. The source `claim` must contain the number.
- `uv run lsea provenance <folder>` finds each number that has neither. Fix each one: use the engine number, cite a source, or remove the number.
- Do not compute ratios, growth rates, or values in your head and write them as facts.
- Write dates as `YYYY-MM-DD` and quarters as `YYYY-Qn`. The check skips these forms. It checks the day number in "October 21".

## 2. Business type and method

Source: `docs/cheap-or-expensive/part-2-notes.md:88-108`. `lsea validate inputs` enforces this table.

| Business type | When | Primary method |
|---|---|---|
| `consistent_fcf` | FCF rises in most years and is positive | DFCF-20 |
| `temporary_capex` | OCF is consistent, but a temporary CapEx jump lowers FCF | DFCF-20 on OCF − mean CapEx of the last 5 years |
| `consistent_ocf` | OCF is consistent, CapEx is not, and OCF is close to net income | DCF-20 |
| `consistent_earnings` | Net income is positive and stable, with a stable P/E history | Mean P/E |
| `cyclical` | Profits follow a cycle: losses or large swings in OCF, or a commodity or capital-spending industry. A net income swing from a one-off item (a tax charge, an impairment) is not a cycle. | Mean P/E or mean P/S |
| `financial` | Insurers, asset managers, credit card firms without consistent FCF | DNI-20 |
| `bank` | Banks | Mean P/B |
| `unprofitable_growth` | Revenue grows, profits are not yet consistent | Mean P/S |
| `outside_method` | No method fits, or the data cannot support one | none |

- `quality.json` → `suggestion` gives a data-based suggestion with reasons. It is advice, not a decision. If you choose a different type, say why in `method_reason`.
- DFCF-Terminal, PSG, and PEG are never primary. DFCF-Terminal and PSG are not validated.
- Read `fundamentals.json` → `flags`. A flag can block a method (for example, CapEx is missing for recent years). Then choose another method or `outside_method`, and name the flag in `method_reason`.
- **Mean P/E needs 5 positive P/E values.** The engine refuses a loss year in the 5-year window. Then use mean P/S for a cyclical.
- **A mean multiple needs a stable history** (`part-2-notes.md:90`). `analysis.json` → `notes` (and the note of a secondary value) says when the mean multiple of the last 5 years is 1.3 times or more the mean of the 5 years before. Then the base value assumes that the higher multiple lasts. Say in `method_reason` why it lasts, or lower the moat and the confidence of the thesis. The bear analyst checks this point.
- **PEG cross-check:** `analysis.json` → `secondary` has a PEG value from the historical EPS growth (`fundamentals.json` → `eps_growth`, capped at 25%). It is history, not a forecast. Use it as context only. A PEG value far below the primary value means the price needs more growth than the company had.
- **Cyclical:** Adam flags cyclical and loss-making companies as "trade only" (`part-1-notes.md:230`). Mean P/S on peak-cycle sales overstates the value. Say where the cycle is in `variant_view`, for example margins against their history. The engine gives a cyclical trade-mode levels: a stop and a target, no value-based add zones (plan decision 11).
- **Temporary CapEx** `[inferred]`: the method assumes that CapEx falls back to the 5-year mean (`part-2-notes.md:101`). Check the guidance and the purchase commitments in the latest 10-Q or 10-K:
  - CapEx levels off or falls within the next fiscal year: use `temporary_capex`.
  - CapEx rises next year, and the company guides it to level off after that: use `temporary_capex` with a lower base growth, and add a kill criterion "CapEx rises again in the year after next".
  - CapEx rises for 2 years or more, or the company gives no sign that it will level off: use `outside_method`.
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

- **Newer data:** the engine uses the latest fiscal year (flag "FY values, not TTM"). If a later 10-Q, 8-K, or earnings release shows a material change (for example, in OCF, in guidance, or a new stock or debt issue), cite it, let it inform your scenarios, and name it in `method_reason`. Never edit the engine files.
- **Share count change:** if a split or a stock dividend happens after the latest 10-K, name it in `method_reason`. Run the deep dive again after the next filing.
- **No tuning:** decide the scenarios before you run `lsea analyze`. Do not change them to move the value toward the price or away from it. If new evidence makes you change them after the run, name the evidence in `method_reason`.
- The order must be bear ≤ base ≤ bull for `stage1` and `stage2`. The validator checks it.

## 4. Discount rate `[inferred]`

The notes give no rule. StockOracle uses 5.79% for MA (`part-2-notes.md:161`), which the notes call low (`:267`).

- The user can set the rate. Then the prompt gives it: use it for a discounted method, and say so in `method_reason`. Otherwise use these defaults (plan decision 10).
- Default: **8%**.
- 7% for a wide-moat company with High predictability and High financial strength.
- 9–10% for lower quality, high debt, or cyclical cash flows.
- Methods that do not discount (mean P/E, mean P/S, mean P/B) and `outside_method` take `"discount_rate": null`. The validator enforces this. Do not name a rate for them in the text.
- For a discounted method, give the reason for the rate in `method_reason`.
- `analysis.json` → `sensitivity`: `values[i][j]` is the value at `discount_rates[i]` (the rate −1 to +1 point, in 0.5-point steps) and `growth_shifts[j]` (−3 to +3 points, added to `stage1` and `stage2`).

## 5. Moat and margin of safety

- `wide`: lasting advantages (network effects, switching costs, scale, brand, IP), plus High profitability and High predictability in `quality.json`.
- The ranks are a minimum test, not proof. `wide` also needs evidence that the advantage lasts without rising spend to defend it. When the evidence is mixed, choose `narrow`.
- `bank` and `financial`: the predictability rank uses OCF, which means little for these types. Use High profitability and a lasting advantage (scale, deposit base, brand) instead.
- Give the moat evidence in `method_reason`.
- `narrow`: some advantage, but weaker or less certain.
- `none`: no clear advantage.
- The margin of safety follows the moat: 15% for `wide`, 30% for the rest (plan §3.4). Thus an overstated moat gives add zones that are too high.

## 6. Thesis text

- `variant_view`: what the price implies, and why you think the market is wrong (or right).
  - Discounted method: use `analysis.json` → `implied_growth` (the growth for years 1–10 that the price implies) and compare it with history.
  - Relative method: `implied_growth` and `sensitivity` are null. Use `price_to_value`, and compare the price with the bear, base, and bull values (the low, mean, and high multiple of the last 5 years).
  - `outside_method`: there is no value. Use the mean-multiple values in `analysis.json` → `secondary` as context only, and name the event that can bring the stock back into a method.
- `catalysts`: dated events that can close the gap. `expected` is `YYYY-MM-DD` or `YYYY-Qn`.
- `kill_criteria`: concrete facts that end the thesis, for example "OCF falls 2 years in a row". Each criterion must be observable in public data. Do not use a fact that the company does not disclose.
- **Pending share issues** `[inferred]`: the dilution flag in `quality.json` uses past share counts only. Search the latest 10-Q, 8-Ks, and prospectus filings (424B, S-3) for an at-the-market (ATM) program, a forward sale, or a convertible issue. If one exists, cite it in `sources`, name it in `method_reason`, and add a kill criterion with a number, for example "diluted shares rise more than 5% in the next 4 quarters". The bear analyst checks that this search was done.
- `sources`: one entry per outside fact: claim, URL, access date. Prefer primary sources: company investor relations pages and SEC filings. The bear analyst can use the sources in `inputs.json` without citing them again.

## 7. Levels (for context; the engine computes them)

Source: plan §3.4, PM-3, LS-6. `levels.json` holds the results.

- Add zones: support zones with a top at or below base value × (1 − margin of safety). At most 3 tranches of 1/3 each. In a clear downtrend, wait for a demand sign first.
- Value exit: sell the position at or above the bull value, when the price is way above the IV (plan decision 13). Do not sell only because the price reaches the base value (`part-1-notes.md:233`).
- Thesis exit: revenue and OCF fall 2 years in a row (revenue and net income for `bank` and `financial`), Debt/EBITDA above 3 (the debt includes finance leases), a moat downgrade, or a value that falls on each review.
- The `moat_downgrade` trigger has status `agent_check`. The bear analyst decides it and says so in a point. The baseline is the moat in `inputs.json`: the trigger is met when the evidence supports a lower moat than the analyst gives. With moat `none`, it cannot fire.
- The report also compares the moat with the last run (plan P11). A lower moat than in the last run fires the trigger, and the action becomes EXIT.
- Review triggers: −20% from cost, or −15% against SPY. A review trigger forces a new deep dive. It is not a sell signal.
- Trade mode (`outside_method` and `cyclical`): a stop and a target, plus the thesis-exit triggers. For a held position, a close below the stop forces a new deep dive. It is not a sell signal (plan decision 12).
- With no intact zone below the close, the stop is the volatility stop: 2 × ATR below the close. A trade is a new entry only when a support zone lies below the close and the risk is at most 2 × ATR (`levels.json` → `trade.zone`, `trade.risk_atr`).
