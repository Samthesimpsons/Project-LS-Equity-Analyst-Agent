# Cheap or Expensive? Part 2 — Valuation Methods (Adam Khoo)

Purpose: reference notes on the 8 valuation methods in the video and on when to use each method.
Source: 1 YouTube video by Adam Khoo. The video starts with a Piranha Profits intro.
Scope: valuation recap, method selection, the DFCF-20 calculator, OracleValue™, and 3 stock examples.

> **Status of the content.** The video uses StockOracle and promotes Adam's courses at the end. Treat the method rules as the creator's guidance, not as tested rules. Prices are from 21 August 2026.

**Conventions in this file**
- Plain text = content from the video (speech or screen).
- `➜ Workflow note:` = editor addition for the workflow build. It is not from the video.
- `[fix]` = editor correction of a transcript slip or a screen error.
- `[check]` = editor calculation that tests a number in the video.
- Quoted screen text stays verbatim.

---

## 0. Source

| Video | ID | Uploaded | Length |
|---|---|---|---|
| How to Know if a Stock is Cheap or Expensive? Part 2 of 2 | `3DcW4KanvTM` | 2026-08-21 | 24:37 |

- Transcript: `worklog/transcripts/08-cheap-or-expensive-part-2.md`.
- Screenshots: `worklog/cheap-or-expensive/screenshots/p2_*` (18 files). File name = number, video time, topic.
- Part 1 has separate notes.
- For StockOracle screens, see `worklog/stockoracle/stockoracle-notes.md`.

| Time | Section |
|---|---|
| 0:00–0:52 | Intro and disclaimer |
| 0:52–4:30 | Recap of Part 1: intrinsic value, consistency, valuation range |
| 4:30–6:10 | The 8 valuation methods. DFCF is the primary method. |
| 6:10–14:30 | Mastercard (MA): DFCF-20 and the intrinsic value calculator |
| 14:30–19:50 | Micron (MU): a cyclical stock, mean P/E and PSG |
| 19:50–20:45 | The method table again: finance firms and banks |
| 20:45–22:30 | UnitedHealth (UNH): discounted net income |
| 22:30–23:00 | Entry: wait for a strong support level on the chart |
| 23:00–24:37 | Course promotion and outro |

---

## 1. Summary

- Intrinsic value = all future cash flow of the business, discounted to today, divided by the number of shares.
- Adam uses 8 valuation methods. He uses discounted free cash flow (DFCF) "90% of the time".
- DFCF is valid only when free cash flow grows consistently.
- Cyclical companies: use the mean P/E or mean P/S method.
- Finance firms (insurers, asset managers, credit cards): use discounted net income. Banks: use mean P/B.
- Valuation is a range. Buy when the price is below the base case, or better, below the bear case.
- OracleValue™ selects the best method for each company. Then it lowers growth rates that it finds too optimistic.
- Before he buys, Adam waits until the price "has waved down to a strong support level".

---

## 2. Recap of Part 1

![Intrinsic value definition](screenshots/p2_01_00m52s_intrinsic-value-definition.jpg)

- Slide: "Intrinsic Value = All Future Profits (Cash), Discounted to Today."
- Slide: "A business is worth the cash it will hand its owners over its lifetime."
- Buy when the price is far below intrinsic value. That gives a margin of safety.
- Sell when the price is far above intrinsic value.

**Point 1: consistency.** The more consistent the profits and operating cash flows, the more reliable the valuation.

![Point 1: consistency](screenshots/p2_02_02m26s_point1-consistency.jpg)

**Point 2: valuation is a range.**

![Point 2: valuation range](screenshots/p2_03_03m22s_point2-valuation-range.jpg)

- The slide example: bear $180, base $210, bull $240. Today's price is $150.
- Slide: "The more inconsistent the profits/cash flow, the WIDER the RANGE."
- Slide: "The Lower the Price, the Larger the Margin of Safety."
- Adam's examples: SpaceX could be worth $50 to $200. Mastercard has a very narrow range.

---

## 3. The 8 valuation methods

Adam's list: mean P/E, PEG, mean P/B, mean P/S, price-to-sales growth (PSG), discounted free cash flow, discounted cash from operations, and discounted net income.

![Choosing the right valuation method](screenshots/p2_04_19m55s_valuation-method-table.jpg)

Slide text (verbatim):

| Valuation Method | When to Use | Key Limitation |
|---|---|---|
| Mean P/E Ratio | Companies with fairly consistent, positive earnings and a stable P/E history. | Ignores the earnings growth rate entirely. Earnings can be distorted by non-recurring items (NRI). |
| PEG Ratio | Quick check for stocks with positive, consistently rising earnings; compares P/E to the earnings growth rate (fair value at PEG = 1; still investable below 1.5). | Built on Net Income, so non-recurring items (M&A costs, asset-sale losses, R&D spikes) can distort it. Relies on a reliable growth estimate. |
| Mean P/B Ratio | Banks (fair value 1.2–1.4), REITs (via Price/NAV), property developers, and loss-making cyclical or distressed firms. | Underestimates growing, asset-light, high-ROE businesses. Only meaningful where assets are real and marked to market. |
| Mean P/S Ratio | Speculative growth stocks not yet profitable, and highly cyclical stocks without consistent profits. | Sales ≠ profit — ignores margins. A company can grow revenue impressively while still burning cash. |
| Price-to-Sales Growth Ratio | High-growth companies with strong revenue growth but still unprofitable — the "sales cousin" of PEG. | Assumes revenue growth is sustainable and will convert to profit. Breaks down when growth decelerates sharply. |
| Discounted Free Cash Flow (PRIMARY METHOD) | Companies with consistently increasing FCF (FCF = Cash Flow from Operations − CapEx). | Needs predictable FCF and is very sensitive to growth and discount-rate inputs. Fails on lumpy CapEx or negative FCF. |
| Discounted Cash from Operations | Consistent Cash Flow from Operations but inconsistent CapEx — valid only when CFO is close to Net Income. | Ignores real CapEx needs, so it can overstate value for capital-intensive businesses. |
| Discounted Net Income | Consistent Net Income growth — especially finance firms (banks, brokers, asset managers, credit cards) where cash-flow methods don't apply. | Net Income can be distorted by NRI and accounting choices, and it doesn't reflect actual cash conversion. |

**Method selection rules (speech).**
- DFCF needs a history of consistently growing free cash flow. "If it doesn't, you cannot use this method."
- A temporary CapEx jump does not stop DFCF. Then use the average CapEx of the last 5 years.
- This rule applies only when operating cash flow stays consistent. Adam's examples: Amazon, Meta, Microsoft.
- Cyclical profits or operating cash flow: use mean P/S or mean P/E.
- Insurers, asset managers, and credit card companies: use discounted net income.
- Banks: use mean P/B. Take the 5-year average P/B and multiply it by the current book value per share.

**Formulas (Adam).**

| Method | Formula |
|---|---|
| DFCF-20 | Project free cash flow for 20 years. Discount each year to present value. Then divide by the number of shares. |
| Mean P/E | 5-year average P/E × current EPS. StockOracle uses P/E without NRI. |
| Mean P/B | 5-year average P/B × current book value per share |
| Free cash flow | Operating cash flow − capital expenditure |

- DFCF-20 assumes that the company lasts 20 years and then stops. "Anything more than 20 years is a bonus."
- Growth projections come from FactSet consensus estimates. FactSet is the data provider of StockOracle.
- You can use your own, lower projections. Adam sometimes divides the consensus growth rate by 2.

---

## 4. Example: Mastercard (MA), the DFCF-20 method

Adam holds MA as "one of my core positions".

![MA growth projections](screenshots/p2_05_06m53s_ma-growth-projections.jpg)

- FactSet projects EPS growth of 15.65% for 3–5 years and 17.22% for the long term.
- The free cash flow chart rises consistently. Thus DFCF is valid.

![MA free cash flow](screenshots/p2_07_10m38s_ma-fcf-ocf-capex.jpg)

![MA valuation chart](screenshots/p2_06_08m26s_ma-valuation-chart.jpg)

| Method | MA (USD) |
|---|---|
| DCF-20 | 787.31 |
| DFCF-20 | 719.28 |
| DNI-20 | 742.27 |
| DFCF-Terminal | (bar off screen) |
| Mean P/S | 654.15 |
| Mean P/E without NRI | 664.85 |
| Mean P/B | 390.30 |
| PSG | 97.09 |
| PEG without NRI | 427.48 |
| **OracleValue™** | **561.98** |
| Stock price | 573.85 |

**The intrinsic value calculator.** The Intrinsic Value tab has an "Intrinsic Value Calculation" panel. It has 2 columns: "Auto Calculation" and "My Calculation". You can change the inputs in "My Calculation", then Save or Load them.

![MA calculator: auto and my calculation](screenshots/p2_08_11m10s_ma-iv-calculator-auto-vs-my.jpg)

![MA calculator inputs](screenshots/p2_09_11m24s_ma-iv-calculator-inputs.jpg)

| Input | Value |
|---|---|
| Method | Discounted Free Cash Flow 20-year (DFCF-20), based on free cash flow |
| Free cash flow | 15,763 million |
| Total debt (excl. lease obligations) | 24,643 million. Deduct from intrinsic value. |
| Cash and short-term investments | 12,097 million. Add to intrinsic value. |
| Discount rate | 5.79% |
| Shares outstanding | 883 million |
| Growth rate, years 1–5 | 15.65% |
| Growth rate, years 6–10 | 17.22% |
| Growth rate, years 11–20 | 4% |

| Growth rate, years 6–10 | Intrinsic value | Discount (−) / premium (+) | Video time |
|---|---|---|---|
| 17.22% (FactSet, auto calculation) | 719.28 | −20.22% | 11:10 |
| 9.5% (Adam's guess of the OracleValue™ input) | 559.91 | +2.49% | 13:15 |
| 12% (user choice) | 607.17 | −5.49% | 14:13 |

![MA my calculation at 9.5%](screenshots/p2_10_13m15s_ma-my-calc-9p5pct.jpg)

![MA my calculation at 12%](screenshots/p2_11_14m13s_ma-my-calc-12pct.jpg)

- `[check]` These steps give all 3 values to the cent: grow FCF each year, discount each year, sum 20 years.
- `[check]` Then subtract total debt, add cash, and divide by shares. The method has no terminal value.
- `[fix]` For the 12% case, the transcript says "$67". The screen shows 607.17.
- Adam's guess: OracleValue™ uses about 9.5% for years 6–10. The result (559.91) is close to OracleValue™ (561.98).
- Adam's advice: calculate a best case and a worst case. Then use the average as the base case.

---

## 5. Example: Micron (MU), a cyclical stock

![MU cyclical cash flow](screenshots/p2_12_16m01s_mu-cyclical-cash-flow.jpg)

- Operating cash flow and free cash flow go up and down. Thus Adam does not use DFCF.
- FactSet projects 99% growth a year for 5 years and 148% long term. Adam says that this is "a bit too optimistic".

![MU growth projections](screenshots/p2_13_16m44s_mu-growth-projections.jpg)

![MU mean P/E formula](screenshots/p2_14_17m45s_mu-mean-pe-formula.jpg)

![MU valuation chart](screenshots/p2_15_18m30s_mu-valuation-chart.jpg)

| Method | MU (USD) |
|---|---|
| DCF-20 | 624,338.47 |
| DFCF-20 | 317,714.53 |
| DNI-20 | 612,648.89 |
| DFCF-Terminal | 110,915.78 |
| Mean P/S | 387.10 |
| Mean P/E without NRI | 556.42 |
| Mean P/B | 269.44 |
| PSG | 1,016.09 |
| PEG without NRI | 6,713.95 |
| **OracleValue™** | **556.89** |
| Stock price | 974.33 |

![MU valuation range](screenshots/p2_16_19m26s_mu-valuation-range.jpg)

- If Micron stays cyclical: use mean P/E without NRI. Value = 556. OracleValue™ uses this value.
- If Micron is no longer cyclical: use PSG. Value = 1,016. `[fix]` The transcript says "$1, uh $16".
- The range is about 500 to 1,000. At 974, the stock is slightly undervalued in the PSG case.
- In the mean P/E case, the stock is very overvalued.
- Adam avoids MU as a long-term investment. He trades it short term with options.

---

## 6. Example: UnitedHealth (UNH), discounted net income

![UNH growth projections](screenshots/p2_17_20m57s_unh-growth-projections.jpg)

- UNH is in Healthcare (Medical – Healthcare Plans). Adam calls it an insurance company. Thus he uses discounted net income.
- FactSet projects 15.96% growth for 3–5 years and 13.67% for the long term.
- The header shows Narrow Moat, OracleValue™ 446.05, and "13.72% Undervalued".

![UNH valuation chart](screenshots/p2_18_22m52s_unh-valuation-chart.jpg)

| Method | UNH (USD) |
|---|---|
| DCF-20 | 1,058.86 |
| DFCF-20 | 919.39 |
| DNI-20 | **529.90** (the method Adam uses) |
| DFCF-Terminal | 1,625.78 |
| Mean P/S | 611.10 |
| Mean P/E without NRI | 392.81 |
| Mean P/B | 559.13 |
| PSG | 391.50 |
| PEG without NRI | 373.46 |
| **OracleValue™** | **446.05** |
| Stock price | 384.85 |

- `[fix]` The transcript says the price is "3.84". The screen shows $384.85.
- The price is below both values (446 and 529). Adam: "So that gives a margin of safety."
- He believes that UNH is a good company. Quality must come first.

---

## 7. Entry: support level (22:30–23:00)

The video shows no chart for this step. Adam only explains it in speech:

> "I want to make sure that the the price has waved down to a strong support level and it has a higher chance of waving back up rather than it just dropping dropping and then I buy cheap and it can get even cheaper in the short term."

- He combines fundamentals (intrinsic value) with technical analysis (chart patterns).
- He says that this combination is how "you're able to beat the market consistently".
- He does not explain how to draw the support level in this video.

---

## 8. Caveats

- DFCF-20 has no terminal value. Thus it ignores all cash flow after year 20.
- The discount rate (5.79% for MA) is low. A small change in this rate or in the growth rate changes the value a lot.
- MU values go from 269 to 624,338. One method choice decides the result.
- OracleValue™ is proprietary. The 9.5% growth rate is only Adam's guess.
- The MA valuation chart is from 21 August 2026. The values differ from the July values in the StockOracle notes.
- The transcript is from auto-captions. See the `[fix]` notes.
- The video ends with promotion for Adam's paid courses.

---

## 9. Workflow notes

➜ Workflow note: a workflow can copy these parts with public data:
- The DFCF-20 formula in §4. Its inputs: FCF, total debt, cash, discount rate, shares, and 3 growth stages (years 1–5, 6–10, 11–20).
- A method selector: consistent FCF → DFCF; cyclical → mean P/E or P/S; finance firms → DNI; banks → mean P/B.
- Normalized CapEx: use the 5-year average CapEx when CapEx jumps and operating cash flow stays consistent.
- A bear/base/bull range from 3 growth scenarios. Buy only below the base value, or better below the bear value.
- A haircut on consensus growth, for example half of the FactSet rate.
