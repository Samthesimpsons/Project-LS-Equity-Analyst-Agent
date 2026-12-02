# StockOracle Notes — Adam Khoo Video

Purpose: reference notes on the StockOracle platform and on the stock analysis process in the video.
Source: 1 YouTube video by Adam Khoo. The video starts with a Piranha Profits intro.
Scope: StockOracle tools, proprietary scores, the analysis checklist, and 4 stock examples.

> **Status of the content.** The video promotes StockOracle. The description links to a 7-day free trial. Treat the tool claims as marketing until you test the tool. All prices and values are from 30–31 July 2026.

**Conventions in this file**
- Plain text = content from the video (speech or screen).
- `➜ Workflow note:` = editor addition for the workflow build. It is not from the video.
- `[fix]` = editor correction of a transcript slip or a screen error.
- `[not shown]` = the item is on the screen, but the video does not demonstrate it.
- Quoted screen text stays verbatim.

---

## 0. Source

| Video | ID | Uploaded | Length |
|---|---|---|---|
| How to Pick Winning Stocks (The Simple Way) by Adam Khoo | `k_-PAhvvTU8` | 2026-07-31 | 27:59 |

- Transcript: `worklog/transcripts/06-how-to-pick-winning-stocks-stockoracle.md`.
- Screenshots: `worklog/stockoracle/screenshots/` (26 files). File name = number, video time, topic.
- The shared link starts at 1:51 (`&t=111s`). These notes cover the full video.

| Time | Section |
|---|---|
| 0:00–0:10 | Intro and disclaimer |
| 0:10–0:48 | Dashboard |
| 0:48–3:15 | Value Radar heatmap |
| 3:15–8:25 | Micron (MU): why a low P/E can be a trap |
| 8:25–10:47 | Micron trade setup (thinkorswim, not StockOracle) |
| 10:48–11:35 | Mastercard (MA): compounder example |
| 11:36–12:35 | Oracle (ORCL): the debt check fails |
| 13:00–14:42 | Value Radar: Valuation & Moat chart |
| 14:42–20:40 | Meta (META): full analysis |
| 21:02–24:45 | Stock Screener (custom filters) |
| 24:45–26:10 | Screening Ideas (preset scans) |
| 26:10–27:59 | Meta entry point on the chart (thinkorswim) |

---

## 1. Summary

- StockOracle is a web app (`app.stockoracle.com`) for fundamental stock research.
- Main tools: Dashboard, Value Radar, Stock Screener, Screening Ideas, stock detail pages, Watchlist, Portfolio.
- Three proprietary scores drive most tools: OracleValue™, OracleMoat™ / AI Moat, and OracleIQ™.
- Adam's process: quality first, then valuation, then a debt check, then a free cash flow check.
- He uses a price chart only to find the entry point.
- He invests only in predictable "compounders". He says these are less than 1% of all stocks.
- He trades the other 99% with a stop-loss. He does not invest in them.

---

## 2. StockOracle tools

### 2.1 Navigation

- Top bar: Screener, Value Radar, Watchlist, Portfolio, More.
- The Screener menu has 2 items: Stock Screener and Screening Ideas.
- Other controls: search (Ctrl+S), notifications, and a chat button. The chat button is `[not shown]`.
- Watchlist, Portfolio, and More are `[not shown]`.

### 2.2 Dashboard

![Dashboard](screenshots/01_00m10s_dashboard.jpg)

- Market Overview: index futures (/YM, /NQ, /ES, /RTY). Columns: last price, daily, monthly, and YTD change.
- S&P 500 Trend: a medium-term and a short-term trend label. Both showed "Uptrend".
- Portfolio: market value and unrealized profit of the user's portfolio.
- Featured Quotes and Announcements.

### 2.3 Value Radar

Value Radar shows the S&P 500 as a heatmap. Box size = market cap. The boxes are grouped by sector.

![Value Radar color options](screenshots/02_00m56s_value-radar-color-by-menu.jpg)

![Value Radar discount and premium view](screenshots/03_01m44s_value-radar-sp500-heatmap.jpg)

| Color-by option | Meaning |
|---|---|
| Discount (-) / Premium (+), % | Price against OracleValue™. Minus = below intrinsic value (green). Plus = above (red). Scale −30% to +30%. |
| Change D, % | 1-day price change |
| Performance W / M / 3M / 6M / YTD / Y, % | Price change over the period |

- Click a sector name to zoom in on that sector.
- Adam uses only the discount/premium view. He says past performance is "not really useful".

![Technology sector zoom](screenshots/04_02m56s_value-radar-technology-sector.jpg)

**S&P 500: Valuation & Moat.** This chart is lower on the same page. The screen says "Powered by OracleValue™ and OracleMoat™".

![Valuation and Moat chart](screenshots/11_13m03s_value-radar-valuation-and-moat.jpg)

| Bucket | Definition on screen | Stocks | Wide / Narrow / No moat |
|---|---|---|---|
| Very Undervalued | >30% below intrinsic value | 56 (11.2%) | 19% / 63% / 18% |
| Undervalued | ">30% below intrinsic value" `[fix]` | 86 (17.2%) | 25% / 41% / 34% |
| Fairly Valued | Within ±10% of intrinsic value | 137 (27.3%) | 25% / 39% / 36% |
| Overvalued | 10–30% above intrinsic value | 94 (18.8%) | 30% / 36% / 34% |
| Very Overvalued | >30% above intrinsic value | 128 (25.5%) | 25% / 35% / 40% |

- `[fix]` The "Undervalued" label repeats the "Very Undervalued" text. The correct range is probably 10–30% below.
- The screen says: "55.7% of the S&P 500 is Undervalued or Fairly Valued."
- Click a bucket to show its tickers. The ticker color shows the moat: green = wide, yellow = narrow, red = no moat.

![Ticker grid colored by moat](screenshots/12_14m13s_value-radar-ticker-grid-by-moat.jpg)

Adam reads these "very undervalued" examples: CPRT, TSCO, META, NKE, NOW, FICO, ZTS.
`[fix]` The transcript says "Core Part" for CPRT (Copart). It says "Tesco", probably for TSCO (Tractor Supply).

### 2.4 Stock detail page

- URL pattern: `app.stockoracle.com/stock-details/<TICKER>/<tab>`.
- Tabs: Overview, Financials, Company Metrics, Intrinsic Value, Dividend, Compare, VMI™, OracleIQ™, AI Insights.
- The video shows the first 4 tabs only. Dividend, Compare, VMI™, OracleIQ™, and AI Insights are `[not shown]`.

**Header.** The header shows these items:
- Sector, industry, exchange, and a delayed price.
- A moat badge: No Moat, Narrow Moat, or Wide Moat.
- OracleValue™ and the percentage that the stock is over or under that value.
- Buttons: "Add to watchlist" and "Add to portfolio".
- A TradingView price chart (1Y, 3Y, 5Y).

**Overview tab.**

![Micron overview](screenshots/05_03m17s_mu-overview-oracleiq.jpg)

- "My Favorites" panel with 10 metrics. The ⋮ menu suggests that you can change the list.
- The 10 metrics: P/E (TTM), forward P/E (next year), projected 3–5 year EPS growth, dividend yield, ROE (TTM).
- Also: ROIC (TTM), FCF yield (TTM), projected long-term EPS growth, diluted shares outstanding, PEG (TTM).
- OracleIQ™ chart: 6 ranks on one line. See §3.3.
- Company description and Key Statistics.

**Financials tab.** This tab shows the Financials Trend Chart. Options: line or bar, annual or quarterly. Units: USD millions.
- Chart 1: Revenue, Operating Income, Net Income.
- Chart 2: Net Operating Cash Flow, Free Cash Flow, Net Income, Stock-Based Compensation.
- More charts are below. The video does not explain them.

![Micron financials: cyclical profits](screenshots/06_03m54s_mu-financials-trend-chart.jpg)

![Mastercard financials: compounder](screenshots/09_11m12s_ma-financials-compounder.jpg)

![Meta financials: free cash flow drop from CapEx](screenshots/15_19m00s_meta-financials-fcf-capex.jpg)

**Company Metrics tab.** This tab has trend charts and ratio tables. Columns: each year (2017–2026), Current, 5Y Avg, 10Y Avg.
- Profitability rows, for example Return on Invested Capital (ROIC).
- Debt & Liquidity Ratios: Cash Ratio, Current Ratio, Debt Servicing Ratio, Interest Coverage, Total Debt / EBITDA.
- Efficiency Ratios: asset turnover, CapEx to operating cash flow, CapEx to operating income, CapEx to revenue.
- More efficiency ratios: cash conversion cycle, days payables, days inventory, fixed asset turnover, inventory turnover, receivables turnover.

![Oracle debt ratios](screenshots/10_12m28s_orcl-debt-liquidity-ratios.jpg)

![Meta debt ratios](screenshots/14_16m53s_meta-debt-liquidity-ratios.jpg)

**Intrinsic Value tab.** The Valuation Chart shows 10 valuation methods as bars. A line shows the stock price. Hover shows the value and the discount or premium.

![Micron valuation chart](screenshots/07_08m02s_mu-intrinsic-value-chart.jpg)

![Meta valuation chart](screenshots/16_19m54s_meta-intrinsic-value-chart.jpg)

| Method | MU (USD) | META (USD) |
|---|---|---|
| Discounted Cash Flow 20-year (DCF-20) | 490,817.93 | 1,765.35 |
| Discounted Free Cash Flow 20-year (DFCF-20) | 249,770.46 | 557.10 |
| Discounted Net Income 20-year (DNI-20) | (hidden by a tooltip) | 923.97 |
| Discounted Free Cash Flow Terminal (DFCF-Terminal) | 91,828.09 | 474.78 |
| Mean Price to Sales (PS) Ratio | 379.22 | 658.23 |
| Mean Price to Earnings (PE) Ratio Without NRI | 556.42 | 646.97 |
| Mean Price to Book (PB) Ratio | 260.52 | 678.68 |
| Price to Sales Growth (PSG) Ratio | 1,016.09 | 327.34 |
| Price to Earnings Growth (PEG) Ratio Without NRI | 6,713.95 | 746.60 |
| **OracleValue™** | **556.63** | **905.68** |
| Stock price | 874.66 | 539.03 |

- NRI = non-recurring items.
- A Valuation Ratios table is below the chart. It shows P/E and other ratios per year, Current, 5Y Avg, and 10Y Avg.

### 2.5 Stock Screener

URL: `app.stockoracle.com/screener`. Adam calls this the "à la carte" option.

![Screener: all filters](screenshots/18_21m22s_screener-all-filters.jpg)

- Filter tabs: All, AI Moat, Company Metrics, Dividend, Financials, Growth, OracleIQ, Overview, Price, Valuation.
- The "All" tab lists 492 filter parameters. Adam says "400 metrics".
- A search box finds parameters by name.
- Each selected parameter becomes an Active Filter. A filter is a range (from–to) or a multi-select list.
- "Run Scan" shows a results table. You can sort each column.
- Result views: Default View, OracleIQ View, and "+ New View" (custom columns).
- Buttons: Reset all filters, Save, and New Screen. Save and New Screen are `[not shown]`.
- Results include foreign ADR and OTC tickers, for example AIPUY (Airports of Thailand) and SNROY (Sanrio).

**AI Moat filters.**

![AI Moat filters](screenshots/19_22m10s_screener-ai-moat-filters.jpg)

- AI Moat (Wide / Narrow / None)
- AI Moat – Overall Score (1 to 10)
- AI Moat – Brand Loyalty and Pricing Power Score
- AI Moat – Economies of Scale Score
- AI Moat – High Switching Costs Score
- AI Moat – Network Effect Score
- AI Moat – High Barriers to Entry Score

**OracleIQ filters.** OracleValue™, OracleMoat™, Predictability Rank, Profitability Rank, Growth Rank, Financial Strength Rank, Valuation Rank.

![OracleIQ filters](screenshots/20_22m48s_screener-oracleiq-filters.jpg)

**Valuation filters.** The tab has 57 parameters. Examples:
- EV/EBIT, EV/EBITDA, EV/FCF, EV/Revenue, earnings yield, FCF yield, forward P/E.
- Mean and median P/E, P/S, and P/B, each as a ratio and as a fair "value".
- PEG, PSG, price to cash, price to FCF, price to tangible book, price to net asset value.
- DCF-20, DFCF-20, DNI-20, DFCF-Terminal values, and the price to each of them.
- Price to OracleValue™ and Rule of 40.

![Valuation filters](screenshots/21_23m05s_screener-valuation-filters.jpg)

**Adam's demo scan.**

| Filter | Setting |
|---|---|
| AI Moat – Overall Score | 7 to 10 |
| AI Moat | Wide |
| Financial Strength Rank | High and Medium |
| Predictability Rank | High |
| Profitability Rank | High |
| Growth Rank | High and Medium |
| Price to OracleValue™ | 0 to 1 (price below intrinsic value) |

- Sorted by growth, the top results are LLY, NVDA, AVGO, ASMIY, and AIPUY.
- ASMIY is ASM International. Adam says it is not ASML.

![Screener results](screenshots/22_24m00s_screener-results.jpg)

### 2.6 Screening Ideas (preset scans)

URL: `app.stockoracle.com/screening-ideas`. Adam calls this the "set meal" option.

![Screening Ideas, part 1](screenshots/24_25m38s_screening-ideas-1.jpg)

![Screening Ideas, part 2](screenshots/25_25m54s_screening-ideas-2.jpg)

Descriptions are verbatim screen text.

| Preset | Description on screen |
|---|---|
| High Quality Compounders | Top-tier "wide-moat" businesses with high historical profitability and consistent growth metrics. Filters for structurally defensive companies currently trading at or below fair value estimates. |
| Dividend Income Kings | Dividend payers filtered for income-focused strategies. Prioritizes historical growth in both dividends and underlying earnings, alongside manageable payout ratios, rather than screening solely for high current yield. |
| Speculative High Growers | Aggressive stocks for high-risk growth strategies. Targets companies experiencing—and projecting—rapid revenue expansion alongside high historical market momentum and volatility. |
| Defensive Recession Proof | Low-volatility stocks in traditionally defensive sectors (Healthcare, Staples, Utilities). Built to filter for companies with strong balance sheets and historical resilience during broader market downturns. |
| Fallen Angels | Wide-moat companies trading at steep discounts from their all-time highs. Despite the price drop, this screens for businesses maintaining positive cash flow and solid financial health metrics. |
| Undervalued Cyclicals | Stocks in economically sensitive sectors (Energy, Materials, Industrials, Financials) that have experienced recent price declines. Combines low valuation multiples with manageable leverage metrics to identify cyclical rotation opportunities. |
| Undiscovered Gems | Under-the-radar small and mid-cap stocks. Features fundamentally strong businesses exhibiting competitive advantages and historical growth rates at discounted valuation multiples. |
| Peter Lynch | Inspired by Lynch's "growth at a reasonable price" (GARP) strategy. Targets highly profitable, lightly indebted mid-sized companies trading at valuation multiples that are low relative to their historical earnings growth. |
| Warren Buffett | Mirrors Buffett's strategy of seeking quality companies at fair prices. Exclusively targets predictable, wide-moat businesses demonstrating high profit margins, consistent earnings, and strong cash flow with minimal debt. |

A preset opens the normal screener with the filters already set. High Quality Compounders opens `/screener?screenId=305`:

![High Quality Compounders preset filters](screenshots/23_25m10s_screener-high-quality-compounders-preset.jpg)

| Filter | Setting |
|---|---|
| OracleMoat™ | 1 value selected (value not visible) |
| Predictability, Profitability, Growth, Financial Strength Rank | 2 values selected each |
| Valuation Rank | 3 values selected |
| Return on Equity (TTM) | ≥ 12% |
| Piotroski F-Score | ≥ 5 |
| 30-Day Average Volume | ≥ 0.1 million |

- Sorted by growth, Adam reads: Eli Lilly, Nvidia, Alnylam, Google, Broadcom, Palantir, Airbnb, Microsoft, ResMed, Hershey's.
- `[fix]` The transcript says "Anyang Pharmaceutical". The screen shows ALNY (Alnylam Pharmaceuticals).

---

## 3. Proprietary scores

### 3.1 OracleValue™ (intrinsic value)

- OracleValue™ is one fair value per share. The page shows the percentage discount or premium to the price.
- The Intrinsic Value tab shows it next to 9 other valuation methods (§2.4).
- Adam: "The Oracle value takes the more conservative stance."
- MU example: OracleValue™ 556.63 is almost equal to the mean P/E without NRI (556.42).
- For MU, OracleValue™ ignores the DCF values, which assume that memory profits keep growing.
- META example: Adam says OracleValue™ "normalizes the free cash flow if there's a sudden jump in the CapEx".
- He says it uses "an AI machine learning algorithm" for this step.
- For META, OracleValue™ is 905.68. The value from recent free cash flow (DFCF-20) is 557.10.
- The video does not give the formula.

### 3.2 OracleMoat™ and AI Moat

- Moat categories: Wide (green), Narrow (yellow), No moat (red).
- Wide moat: a "very strong durable competitive advantage" that protects the company from competition.
- Narrow moat: "some competitive advantages".
- No moat: profits can go up in the short term. In the long term, competition can disrupt the company. It has little pricing power.
- AI Moat has an overall score (1 to 10) and 5 sub-scores. See §2.5.
- The screener has an "AI Moat" filter and an "OracleMoat™" filter. The video does not explain the difference.

### 3.3 OracleIQ™

OracleIQ™ gives 6 ranks. Each rank is High, Medium, or Low. The Overview chart shows the ranks on one line: green = high, yellow = medium, red = low.

![Meta OracleIQ with the Predictability tooltip](screenshots/13_14m54s_meta-oracleiq-predictability-tooltip.jpg)

| Rank | What it measures (screen tooltip or Adam's words) |
|---|---|
| Predictability | How predictable revenue and profits are. Sub-ranks: Revenue Rank, Operating Income Rank, Operating Cash Flow Rank. |
| Profitability | How profitable the company is. |
| Growth | "Ranks companies by the strength and consistency of their revenue, earnings, and cash flow growth." |
| OracleMoat™ | The strength of the economic moat. |
| Financial Strength | The strength of the balance sheet. |
| Valuation | High = very undervalued. |

META: Predictability High, Profitability High, Growth Medium, Moat Wide, Financial Strength High, Valuation High.

---

## 4. The analysis process (Adam Khoo)

### 4.1 Steps

1. Put quality first and valuation second. "Cheap crap is still crap."
2. Find ideas with Value Radar (discount view), the Stock Screener, or Screening Ideas.
3. Look at the profit history on the Financials tab. Consistent growth = "compounder". Profits that go up and down = cyclical.
4. Check the moat. He never invests in no-moat companies. He can trade them.
5. Check debt on the Company Metrics tab (§4.2). If a stock fails, he rejects it: "I don't care how cheap it is."
6. Check free cash flow. A drop is bad only when revenue and operating cash flow also drop.
7. Check value on the Intrinsic Value tab. Use normalized numbers, not peak or trough numbers.
8. Use a price chart for the entry. He buys undervalued stocks at a support level.

### 4.2 Thresholds

| Metric | Formula (Adam) | Safe level |
|---|---|---|
| Current ratio | Current assets ÷ current liabilities | Above 1 |
| Debt servicing ratio | Interest expense ÷ cash flow from operations | Below 30% |
| Interest coverage | (not stated) | At least 3, better 5 or more |
| Total Debt / EBITDA | Number of years to pay off all debt | 3 or less. More than 3 is "too dangerous". |
| Price to OracleValue™ | Price ÷ intrinsic value | Below 1 = undervalued |
| AI Moat – Overall Score | (proprietary) | 7 to 10 in his demo |

### 4.3 Key concepts

**The cyclical P/E trap (Micron).**
- P/E = share price ÷ EPS. At a profit peak, EPS is high, so the P/E is low.
- MU had a forward P/E of 5.6. Adam calls this "an illusion".
- If profits fall back, the P/E goes back up to about 30.
- He cannot tell if memory chip demand stays high. "When I'm not sure of something, I don't dare to invest."
- P/E works only for companies with stable earnings.

**Free cash flow and CapEx (Meta).**
- Free cash flow = cash flow from operations − capital expenditure (CapEx).
- Meta's free cash flow fell because CapEx for data centers went up.
- Revenue, net income, and operating cash flow continue to grow.
- Growth CapEx is temporary. After the build-out, free cash flow goes up again.
- Thus he values Meta on normalized free cash flow, not on recent free cash flow.

**Debt in context.**
- Do not look at debt alone. Compare it with earnings and cash flow.
- Headlines say that big tech companies take on much debt. Meta's ratios show that its debt is small.

**Investing and trading.**

| | Investing | Trading |
|---|---|---|
| Universe | Less than 1% of stocks: predictable compounders | The other 99%: "not investable, but tradeable" |
| Basis | Fundamentals and intrinsic value | Price action only |
| Stop-loss | None ("I know that it's undervalued") | Yes, below the swing low |
| Target | Intrinsic value | About 2R (2 × the risk) |

### 4.4 Micron trade setup (thinkorswim, not StockOracle)

![Micron trade setup](screenshots/08_09m26s_mu-trade-setup-thinkorswim.jpg)

- Pattern: double bottom, or "bear trap".
- The price made a lower swing low. Then it closed with a bullish candle above the earlier swing low.
- The price went below the lower Bollinger Band. The stochastic went into the oversold zone.
- Entry: at the market open. Stop-loss: below the swing low (1R risk).
- Take profit: at about 2R, above the previous high.
- The chart also shows moving averages (40 EMA, 50 SMA, 150 SMA) and a full stochastic.

---

## 5. Stock examples (prices of 30 July 2026)

| Stock | Moat | Price | OracleValue™ | Gap | Decision | Reason |
|---|---|---|---|---|---|---|
| MU (Micron) | No moat | 874.66 | 556.63 | 57.13% overvalued | Do not invest. Trade only. | Cyclical profits. A forward P/E of 5.6 is "an illusion". |
| MA (Mastercard) | Wide moat | 577.35 | 561.98 | 2.73% overvalued | Example of an investable stock | Profits grow consistently. |
| ORCL (Oracle) | Narrow moat | 127.56 | 230.64 | 44.69% undervalued | Avoid | Total Debt / EBITDA is 4.32. That is more than 3. |
| META (Meta) | Wide moat | 539.03 | 905.68 | 40.48% undervalued | "Highest conviction". He adds more. | Strong ranks, small debt, and the FCF drop comes from growth CapEx. |

![Meta header](screenshots/17_20m38s_meta-header-oraclevalue.jpg)

**META details.**
- Current ratio 2.23. Debt servicing ratio 0.00%. Interest coverage about 70. Total Debt / EBITDA 0.75.
- Adam: "They can pay off all their debt in 0.75 years."
- The stock moves in a range. Adam says it fell 9% after earnings. The screen shows −7.95% for the day.
- The price is at a support level near 532.
- The stochastic is not yet oversold. Adam says this is "not too important in investing".
- Disclosure from Adam: he owns much Meta stock, and he continues to add more.

![Meta support level](screenshots/26_27m30s_meta-support-level-thinkorswim.jpg)

---

## 6. Caveats

- The video promotes StockOracle. The description links to a free trial.
- OracleValue™, OracleMoat™, AI Moat, and OracleIQ™ are proprietary scores. The video gives no formulas.
- The valuation methods give a very wide range. For MU, the range is 260 to 490,818. One OracleValue™ hides this spread.
- The "Undervalued" bucket label on the Value Radar page is wrong (§2.3).
- The trading charts use thinkorswim (Charles Schwab). They are not part of StockOracle.
- The transcript is from auto-captions. Some names are wrong. See the `[fix]` notes.
- The data is from July 2026. On 2026-11-28, it is 4 months old.

---

## 7. Workflow notes

➜ Workflow note: a workflow can copy these parts with public data:
- A table of valuation methods (DCF-20, DFCF-20, DNI-20, DFCF-Terminal, mean P/S, mean P/E without NRI, mean P/B, PSG, PEG). Then select a conservative value.
- A cyclicality check on the net income history before you use P/E.
- A debt gate: current ratio above 1, debt servicing below 30%, interest coverage 3 or more, Debt / EBITDA 3 or less.
- A free cash flow check that separates growth CapEx from a drop in operating cash flow.
- The High Quality Compounders hard filters: ROE ≥ 12%, Piotroski F-Score ≥ 5, 30-day volume ≥ 0.1 million.
