# Stock Analysis Notes — Defiant Gatekeeper Series

Purpose: reference notes for a stock and portfolio analysis workflow.
Source: 5 YouTube videos by the channel "Defiant Gatekeeper" (creator says ~15 years in investment banking and private equity).
Scope: valuation (P/E, EV/EBITDA), Fed liquidity regimes, macro indicators, regime-based allocation, market-entry signals, failure modes, mindset.

> **Status of the content.** This is the creator's personal strategy, not tested rules. The creator gives most thresholds as "general guidance", not as hard rules. Treat every number as a starting parameter, and test it before you use it.

**Conventions in this file**
- Plain text = content from the videos.
- `➜ Workflow note:` = editor addition for the workflow build. It is not from the videos.
- `[fix]` = editor correction of a transcript slip or speaker error.

---

## 0. Sources

| # | Video | ID | Uploaded | Length | Segment in video 1 (approx.) |
|---|---|---|---|---|---|
| 1 | Full course on stock investing (2 hours) | `GCzjetZZU54` | 2026-07-04 | 2:05:44 | — (compilation) |
| 2 | Easy way to make money with stocks | `QQRyTednY2w` | 2026-04-26 | 28:38 | 1:36–2:05 |
| 3 | Macro investing 101 for beginners | `cZN__KbCVsM` | 2025-09-29 | 22:22 | 0:37–0:59 |
| 4 | In-depth explanation on EV/EBITDA | `SqeEOmznIEM` | 2025-09-15 | 18:52 | 0:10–0:29 |
| 5 | P/E Ratio REALLY Explained | `vgY062KvlvY` | 2024-12-26 | 8:55 | 0:01–0:10 |

Video 1 contains videos 2–5 (88–98% text overlap). Video 1 also contains 3 segments with no separate link here:
- Fed framework (0:29–0:37)
- Stock investing strategy for everyone (0:59–1:21)
- Investment mindset (1:21–1:36)

Raw transcripts: `worklog/transcripts/`. To make them again:

```
yt-dlp --skip-download --no-playlist --write-auto-subs --write-subs \
    --sub-langs en-orig --sub-format vtt -o "%(id)s.%(ext)s" <video-url>
python3 scripts/vtt2txt.py <id>.en-orig.vtt <id>.txt
```

---

## 1. Framework overview

The creator's process has 4 layers:

1. **Liquidity regime** — Fed rate direction × Fed balance sheet direction → 4 quadrants → how much cash to invest and which stock type to buy.
2. **Macro indicators** — 10 official data series → forecast the next Fed action → forecast the regime.
3. **Market timing** — 5 signals ("buy the fear") + 3 risk overrides (credit, inflation, accounting trust).
4. **Stock selection and valuation** — 4 screen metrics → stock archetype (A–D) → forward P/E, EV/EBITDA, peer comparison.

Mindset rules sit on top of all 4 layers (Section 9).

Core belief: after the 2008 crisis, Fed actions are the most important driver of stock prices. Long-term holders (10+ years) who ignore the Fed get less value from this framework.

---

## 2. Valuation — P/E ratio

### 2.1 Formula and meaning
- **P/E = Market cap ÷ Net income** (equal to Price ÷ EPS).
- Example: market cap $100B, net income $10B → P/E 10x.
- Meaning: the number of years the company needs to earn the price you paid. At 10x, the company earns your purchase price in 10 years.
- As a shareholder, you own a proportional claim on net income. You get it through dividends or buybacks.

### 2.2 Five rules
1. **Low P/E is not always better.** Future earnings matter more than past earnings.
   - Example: A and B both have $10B market cap. A earns $1B/yr flat (P/E 10x). B earns $0.5B → $1B → $2B → $3B → $4B (P/E 20x).
   - 5-year total: A = $5B, B = $10.5B. B was the better buy, despite the "expensive" P/E.
2. **P/E follows the earnings forecast.** High growth forecast → high P/E, and the reverse.
3. **Check P/E against growth with a regression.**
   - x = next-5-year EPS growth. y = P/E. Use ~10 companies from the **same industry**.
   - Fit a linear trend line (y = a + bx). Show R² (Excel scatter chart → trend line → R²).
   - Trust the P/E–growth relation only if **R² ≥ 0.8**. Then a high or low P/E is explained by high or low growth.
   - `➜ Workflow note:` compare the stock's actual P/E with the fitted P/E at its growth rate. Above the line = expensive relative to growth. Below the line = cheap relative to growth.
4. **Always use forward P/E.**
   - Trailing 4-quarter earnings contain one-off items (one-off taxes, one-off expenses).
   - Use the current fiscal-year estimate. Near year end, use the next fiscal-year estimate.
   - Equity investors care about the future, not the past.
5. **Do not rely only on P/E.** One-off events move P/E: political pushes, geopolitical tension, disasters (COVID-19), sudden capital inflows. Make your own projections.

---

## 3. Valuation — EV/EBITDA

P/E measures value for equity holders only. EV/EBITDA includes the debt structure. It shows the value of pure operations, independent of capital structure.

### 3.1 Enterprise value (EV)

```
EV = Market cap
   + Total debt          (interest-bearing only)
   + Preferred stock     (if any)
   + Minority interest   (if any)
   − Cash and cash equivalents
```

| Item | Where to find it | Rule |
|---|---|---|
| Market cap | Any quote site | As quoted |
| Total debt | Balance sheet | Short-term debt + long-term debt. Add long-term operating lease liabilities (IFRS 16 treats rent like interest). Add convertible bonds, redeemable convertible shares, revolver draws if they bear interest. |
| Preferred stock | Balance sheet, "preferred stock" | Listed → market value. Unlisted → book value (usually small). |
| Minority interest | Balance sheet | Value of the subsidiary stake you do not own (e.g., the 20% in an 80%-owned subsidiary). Add it because EBITDA includes 100% of controlled subsidiaries. |
| Cash | Balance sheet, first line | Cash and cash equivalents |

### 3.2 EBITDA
- **EBITDA = Operating income + D&A**. Take operating income from the income statement. Take D&A from the cash flow statement.
- Worked example: market cap $10B + debt $3.0B ($2.9B debt + $0.1B lease) − cash $1B → **EV $12B**. Operating income $1.0B + D&A $0.2B → **EBITDA $1.2B** → **EV/EBITDA 10x**.
- Yahoo Finance and similar sites publish EV/EBITDA if you do not want to calculate it.

### 3.3 Meaning — house analogy
- House value $1M, mortgage $500k. You pay $500k → **equity value**. People still say "a $1M house" → **EV**.
- Gross rent $50k (before interest and tax) ≈ **EBITDA**. Net rent $20k (after interest and tax) ≈ **net income**.
- EV/EBITDA = 1,000/50 = **20x**. P/E = 500/20 = **25x**.
- D&A is a non-cash loss of asset value (a laptop loses value every year, but you pay no cash for that). Add it back to see cash generation.

### 3.4 When EV/EBITDA adds value
- **Low value:** asset-light, no debt, little cash. Then EV ≈ market cap and EBITDA ≈ operating income. EV/EBITDA ≈ P/E (except tax).
- **High value:** company has a net loss but strong growth, high debt, or heavy assets (manufacturing).
- **Do not use** for banks and insurance companies.

### 3.5 Loss-making growth company — worked case (Company B)
- Market cap $2B. Operating income **−$100M**. Net income **−$200M**. `[fix: speaker said +$100M and +$200M; the numbers below require negative values]`
- P/E is negative. A "low P/E only" rule rejects this stock. That can be a mistake.
- Revenue grows ~30%/yr → worth a look.
- Debt $2B at ~5% → interest ~$100M. This explains the $100M gap between operating income and net income.
- **Check the use of debt.** The debt paid for a new factory 1 year ago. Good use: the factory drives the 30% growth. Bad use: new debt only pays interest on old debt.
- Start-up costs of the new factory (hiring, utilities) explain the operating loss. Operating income should rise with revenue.
- **Interest coverage:** D&A $200M + operating income −$100M → EBITDA $100M ≥ interest $100M → the company can pay interest → low bankruptcy risk.
- In high liquidity (low rates + QE), you can relax this test. Growing companies can refinance cheaply even if EBITDA < interest.
- Valuation: EV $4B ÷ EBITDA $100M = **40x today**. In 3–5 years: debt paid down by $1B → EV $3B; EBITDA triples to $300M → **10x forward**. Decide on the forward multiple.

### 3.6 Summary rules
1. EV/EBITDA can find good companies with net losses (example given: Tesla had losses for ~10 years).
2. It values the company independent of capital structure.
3. Calculating it yourself forces you to study the capital structure and the business.
4. It is very useful for manufacturing and heavy-asset companies.
5. **Peer comparison basis:**
   - Revenue growth **< 10%** → compare **historical** EV/EBITDA with peers (capital structure is the status quo).
   - High growth → compare **forward** EV/EBITDA with peers (after QE, companies trade leverage for growth).

---

## 4. Fed liquidity regimes

### 4.1 The two Fed tools
| Tool | Low / increasing | High / decreasing |
|---|---|---|
| **Policy rate** (FOMC) | Low rate = cheap money = more liquidity | High rate = expensive money = less liquidity |
| **Balance sheet** (Treasuries + MBS) | Increasing = Fed buys bonds for cash = QE = more liquidity | Decreasing = Fed sells bonds or lets them mature without reinvestment = QT = less liquidity |

- Fed cuts when the economy is weak (2008 Lehman, 2020 COVID). `[fix: speaker said "going up"]`
- Fed hikes when the economy is strong or inflation is high (2004, 2022).
- Balance sheet up: 2008, 2020. Balance sheet down: 2018–2019, 2022 onward.
- Expansionary action = rate cut or QE. Contractionary action = rate hike or QT.

### 4.2 Why low rates raise valuations
1. **Discount rate falls.** WACC = cost of debt + cost of equity. Cost of debt falls with rates. Cost of equity falls because the risk-free rate (Treasury yield) falls.
   - Example: $100 cash flow next year. At 10% WACC → $90.9 today. At 8% → $92.6 today.
   - Earnings stay the same, value rises → P/E and EV/EBITDA rise.
2. **Bonds pay less.** Investors move from bonds to stocks → more demand for stocks.
3. **Debt burden falls.** Fast-growing companies that borrow and have low profits benefit most.

High rates do the opposite. Companies with high profit and high cash flow benefit most.

QE effect: banks receive cash for bonds → they lend eagerly → borrowing is easy and cheap. QT effect: borrowing is harder and more expensive.

### 4.3 The four quadrants (the "Fed chessboard")

| Quadrant | Rate | Balance sheet | Liquidity | Max cash to invest | Preferred archetype | Market focus |
|---|---|---|---|---|---|---|
| **Q1** (video "A") | Low / falling | Increasing (QE) | Highest | **100%, even borrowed money** | **D** (hyper-growth, losses) | Revenue growth only. Ignore profitability; debt and leverage keep companies alive. |
| **Q2** (video "B") | High / rising | Increasing | Mixed | **≤ 50%** or sideline | **B** (B or C work; B preferred) | Selective; market wants growth **and** profitability. Moderate leverage tolerates high rates. Moderate P/E limits WACC damage. |
| **Q3** (video "C") | Low / falling | Decreasing (QT) | Mixed | **≤ 50%** or sideline | **C** (B or C work; C preferred) | Growth **and** profitability (example: Nvidia). C already has its debt, so it refinances at lower rates and does not need new money. |
| **Q4** (video "D") | High / rising | Decreasing | Lowest | **≤ 20%** or sideline | **A** (stable, cheap, low debt) | Profitability, high margins, low P/E. Traditional sectors: pharma, food and beverage, manufacturing. |

Q4 logic for A: low debt keeps it solvent. A low multiple falls less when WACC rises. The creator observes that high-multiple stocks trigger sell-offs when rates rise.

**Q1 exit rule (critical):** for D-type stocks, sell at the first sign of a rate rise or of the end of QE. Take 20%, 50%, 100% or 200% profit. Ignore media and Wall Street hype.

---

## 5. Stock screen and archetypes

### 5.1 Four screen metrics
1. **Revenue growth**
2. **Earnings growth** = next-year earnings ÷ last-year earnings − 1
3. **Forward P/E** — never trailing (Section 2.2, rule 4)
4. **Debt/EBITDA** — years needed to repay debt from EBITDA. 1x ≈ almost no debt; 3x = some debt; 5x = high debt. It matters more now, because Fed policy changes refinancing cost and access.

### 5.2 Archetypes (illustrative)

| Type | Revenue growth | EPS growth | Fwd P/E | Debt/EBITDA | Profile | Best quadrant |
|---|---|---|---|---|---|---|
| **A** | 5% | 5% | 10x | 1x | Very stable, low growth, almost no debt | Q4 |
| **B** | 10% | 10% | 20x | 3x | Okay growth, slightly high valuation, some debt | Q2 |
| **C** | 20% | 10% | 25x | 5x | High growth, high valuation, high debt | Q3 |
| **D** | > 50% (80–100%) | n/a (losses) | n/a | n/a (negative EBITDA, large debt) | Hyper-growth, unprofitable | Q1 |

- Ideal stock in all regimes: D's growth + A's valuation and leverage. It is rare. Buy it if you find it.
- Always compare valuation and growth against **same-sector peers**.

### 5.3 Valuation style by regime
- Very liquid market (Q1) → aggressive multiples such as **price-to-revenue** are acceptable.
- Less liquid market (Q2–Q4) → traditional multiples: **P/E** and **EV/EBITDA**.
- For every purchase, set a numerical target: purchase price and exit price.

---

## 6. Macro indicators (predict the Fed)

### 6.1 Principles
- GDP = C + G + I + NX (consumer spending, government spending, investment, net exports). Recent US GDP growth: 2–3%. GDP is an output number. The weekly and monthly data behind it matter more.
- Use **official data only**. The Fed uses official data, and the goal is to forecast the Fed.
- The 10 indicators below cover ~80–90% of the economy, according to the creator.
- Indicators correlate. Read them together, not one by one.
- **One data point does not decide Fed action.** Politics and other data can override it. Example: the Fed cut despite low unemployment and high inflation.
- A shock (COVID-19, 2020) can make all prior data useless. Update your view with the news.
- Importance changes over time. Example: few people watched CPI before 2022; then it became the key data point.
- Data sources named: Yahoo Finance, Investing.com. Turn on economic data alerts.

### 6.2 The 10 indicators

Fed reaction: "Hot" reading → contractionary (hike / QT). "Cold" reading → expansionary (cut / QE).

| # | Group | Indicator | Basis | Cold (→ ease) | Normal | Hot (→ tighten) | Notes |
|---|---|---|---|---|---|---|---|
| 1 | Jobs | Unemployment rate | Level | > 5.5% (weak economy) | 4–5.5% | < 4% (strong) | Fed views ~4% as full employment |
| 2 | Jobs | Initial jobless claims | Weekly | > 350k | 250k–350k | < 250k | Leading indicator for unemployment |
| 3 | Jobs | Non-farm payrolls | Monthly change | < 50k | 50k–250k | > 250k | Excludes farms (cyclical, small share) |
| 4 | Inflation | CPI | YoY | < 2% | ≈ 2% (±10–20 bp OK) | > 2% | Fed target 2%. YoY removes seasonality |
| 5 | Inflation | Core CPI | YoY | < 2% | ≈ 2% | > 2% | CPI minus food and energy (most volatile) |
| 6 | Inflation | PPI | MoM | < 0% | 0–0.2% | > 0.2% | Producer costs. Leading indicator for CPI |
| 7 | Activity | ISM Manufacturing PMI | Monthly survey | < 50 (contraction) | 50–55 | > 55 (strong expansion) | Survey of 300–400 firms. Fed's favourite leading indicator. Manufacturing ≈ 10–12% of US economy |
| 8 | Activity | ISM Non-Manufacturing (Services) PMI | Monthly survey | < 50 | 50–55 | > 55 | Services ≈ 70% of US economy. Sticky prices (labour cost) |
| 9 | Activity | Chicago PMI | Monthly survey | < 50 | 50–55 | > 55 | Midwest manufacturing hub. Leads ISM Manufacturing by 1–2 months |
| 10 | Activity | Consumer Confidence Index | Monthly survey (5,000 households) | < 100 | 100–120 | > 120 | Leading indicator for inflation and unemployment |

Additional: **Core PCE** — similar to core CPI, but wider scope (includes employer-paid healthcare) and adjusts for changes in consumer patterns. The Fed prefers it.

---

## 7. Market timing — the 5-signal model ("buy the fear")

The creator used this model for two public buy calls: **April 2025** (theme: Magnificent 7) and **March 2026** (leading theme: semiconductors; allocation: Magnificent 7 + semiconductors).
Reported results as of ~April 2026: April 2025 entry +75–80%. March 2026 entry: Magnificent 7 +20–25%, semiconductors +40–45%.

### 7.1 The 5 signals (all must be true)

| # | Signal | Condition | Notes |
|---|---|---|---|
| 1 | **Fear** | **VIX > 30** | VIX = CBOE implied volatility of S&P 500 options, next 30 days. Calm uptrend: 15–20. Euphoria: ≤ 10. |
| 2 | **Fed rate path** | Fed does **not** signal rate rises | Rates drive the discount rate. Check the dot plot and Fed communication. March 2026: dot plot showed flat rates for the year; the incoming Fed chair (Kevin Warsh) talked about fast cuts. |
| 3 | **Deleveraging** | **FINRA margin debt is falling** | Debit balances in customer securities margin accounts. Published ~3–4 weeks after month end. Look for ≥ 1 month of decline in the latest release. If the market also falls in the current month, more deleveraging is likely. Less leverage now = room to re-leverage later. |
| 4 | **Leading theme** | A clear leading sector exists | A theme attracts institutional capital and powers the next rise. 2025: Magnificent 7. 2026: semiconductors. |
| 5 | **Leader earnings** | Leaders **beat EPS and revenue estimates** during the panic | Audited results prove the business is insulated from the macro fear. When fear fades, leaders recover first. |

Claim: when all 5 signals are true, the chance of profit is **~80–85%**, especially after 2008 (QE era). This claim is anecdotal, not a published backtest.

### 7.2 Historical cases where the model worked
| Period | Context |
|---|---|
| 1997 | Asian financial crisis. Correction, then rebound. |
| 2011 | Euro crisis + US downgrade. VIX near 50. Fed kept zero rates. |
| 2018 | Powell rate hikes panic the market. VIX ~35–40. Market recovered. `➜ Workflow note:` signal 2 turned true only after the Fed paused in January 2019. |
| 2020 | COVID crash. VIX ~83. Fed pivot. Tech leadership. |
| Apr 2025 | VIX > 30, Fed not hiking, deleveraging, Mag 7 leaders beating estimates. |
| Mar 2026 | Same pattern. Semiconductor and Mag 7 leaders. |

April 2025 additional context (mindset segment): rates showed signs of falling in H2; valuations fell to reasonable levels; the government softened its stance on inflation, which calmed the market.

### 7.3 Failure modes (the other ~15–20%): systemic imbalance
| Period | What broke | Detail |
|---|---|---|
| **2000–2001 dot-com** | Leading-sector fundamentals | Fed cut ~6.5% → 1.75% from Jan 2001 `[fix: speaker said 2021]`. Margin debt fell ~$300B → ~$140B. Leaders (Cisco, Sun Microsystems, Yahoo) missed earnings badly. Leverage concentrated in sectors with no real earnings. Stocks at 150x P/E with falling cash flow. Rate cuts could not stop it. |
| **2002 accounting scandals** | Trust in reported earnings | All 5 signals true: VIX > 40, Fed at 1.75%, margin falling, leaders (financials, telecoms) reporting strong earnings. Then fraud at Enron, WorldCom, Tyco. If you cannot trust signal 5, the model is void. Lower lows until Oct 2002. |
| **2008 GFC** | Credit system | All 5 true in March 2008 → bull trap. VIX high, Fed cutting, margin unwinding, energy and materials leading, ExxonMobil record profits. Toxic MBS had not fully exploded. Banks stopped lending to each other → credit freeze. Fed injections did not work. |
| **2022** | Fed credibility | Fed called inflation "transitory" for ~1 year. Late reaction → inflation stayed → long decline. |
| **1973** | Inflation constraint | OPEC oil embargo. Fed chose to fight inflation, not to save asset prices. Market fell ~50%. |

### 7.4 Three risk overrides (check before you act on the 5 signals)
1. **Credit spread** — ICE BofA US High Yield Index spread (junk yield minus Treasury yield).
   - Creator's levels: up to ~8–10% in normal stress; **15–20% = credit crunch** (small companies near bankruptcy → unemployment → weak data → further market falls).
   - A Fed response can compress spreads fast (2020).
   - `➜ Workflow note:` historical reference: this spread is usually ~3–5% in calm markets. It peaked near 20% in late 2008 and near 11% in March 2020. Calibrate the alert levels on history.
2. **Inflation** — the model assumes the Fed can ease. High inflation removes that option (1973).
   - As of ~April 2026: CPI YoY ≈ **3.3%** (creator calls it "extremely high").
   - Creator wants CPI **< 2.5%** so the Fed has room to act in a credit crunch.
3. **Accounting trust** — any sign of fabricated reports at top-tier companies. Accounting is the language of finance. If trust breaks, even Fed liquidity is distrusted.

---

## 8. Holding and exit rules
- No short-term trading. Hold **≥ 3 months**, up to a few years, until the target return.
- Reason: the market needs time to price your logic. A 3x target does not arrive in one day.
- Expect to say "bye-bye" to the cash for 6 months to 2 years. Short-term falls are normal.
- Do not chase fast money: "the more you chase it, it'll run away".
- Exit triggers:
  - Target price from your numerical logic is reached.
  - Regime change (especially for D-type stocks: first sign of rate rises or QE end).

---

## 9. Investment mindset

The creator says that mindset matters more than knowledge. Fewer than half of the creator's IB, PE and hedge fund colleagues succeed in personal investing, despite deep knowledge.

### 9.1 Critique of generic mindset advice
- It assumes one correct mindset for all. Innate character rarely changes. Find the strategy that fits your character.
- It is not realistic. Buffett-style 70-year horizons and decades-long DCA do not match real lives:
  - Asset prices rose much faster in the last 10 years.
  - High inflation forces people to withdraw money for living costs.

### 9.2 Five principles
1. **Have your own principle and stick to it.** Every strategy can work (long-term, value, momentum, options, scalping, crypto, FX…). Each strategy needs a matching personality:
   - Long-term → patience and endurance.
   - Value → instinct for numbers and industries.
   - Scalping → intuition for market moves.
   - Creator's self-assessment: has a day job (no all-day trading), is risk-averse, is strong in numbers, patience, perseverance → result: mid/long-term holds, valuation-based, macro-timed entries.
2. **Ignore noise and stick to the principle.** The creator worked ~10 years (early 2010s) before investing (late 2019): time to know themselves and wait for a fit opportunity. Following others makes you "a follower dragged into the game". Example: the creator's "how I lost $100,000 in one day" video.
3. **Review your principle regularly.** Markets evolve. Test the principle. Adapt with your own logic, not with other people's advice.
4. **Remove emotion after you invest.** Professionals are cold and logical with client money, but emotional with their own (they chase Nvidia, Tesla, Bitcoin at peaks). Treat invested money as money given to a company to grow. A mid/long-term investor who checks the account more than 3 times a day has a problem.
5. **Do not tell others what you bought or sold** (also online). Public calls create anxiety and make it harder to keep your principle. (Analogy: you recommend a restaurant to a friend.)

---

## 10. Workflow blueprint (synthesis of Sections 2–9)

`➜ Workflow note:` this section converts the notes into ordered steps. The step structure is editorial. The rules inside each step come from the videos.

| Step | Input | Rule | Output |
|---|---|---|---|
| 1. Regime | Fed rate direction (decisions, dot plot), Fed balance sheet trend | Section 4.3 | Quadrant Q1–Q4 → max equity %, preferred archetype, preferred multiple |
| 2. Fed forecast | 10 macro indicators + core PCE | Section 6.2 (cold/normal/hot) | Expected next Fed move → expected regime change |
| 3. Entry timing | VIX, Fed path, FINRA margin, sector leadership, leader earnings vs consensus | Section 7.1 (all 5) | Buy signal yes/no |
| 4. Risk overrides | HY credit spread, CPI YoY, accounting news | Section 7.4 | Veto or reduce the buy signal |
| 5. Screen and classify | Revenue growth, EPS growth, forward P/E, Debt/EBITDA per holding | Section 5 | Archetype A–D per holding |
| 6. Valuation | Forward P/E, peer set (~10, same industry), 5-yr EPS growth, EV build, EBITDA, interest | Sections 2–3 | P/E vs regression line (R² ≥ 0.8), EV/EBITDA vs peers (historical if growth < 10%, else forward), interest coverage |
| 7. Portfolio fit | Holdings, weights, regime | Sections 4.3, 5.2 | Mismatch flags (e.g., D-type stocks in Q4), allocation vs regime cap |
| 8. Exit and review | Target prices, regime signals | Section 8 | Sell/hold per holding; periodic review of principles |

### 10.1 Formula cheat sheet
```
P/E (forward)        = Market cap / Forward net income  = Price / Forward EPS
EV                   = Market cap + Debt (incl. leases) + Preferred + Minority interest − Cash
EBITDA               = Operating income + D&A
EV/EBITDA            = EV / EBITDA
Debt/EBITDA          = Total debt / EBITDA            (years to repay)
Interest coverage    = EBITDA / Interest expense      (≥ 1 → can pay interest)
Earnings growth      = Next-year earnings / Last-year earnings − 1
PV of cash flow      = CF / (1 + WACC)^t
Peer regression      = P/E = a + b × (5-yr EPS growth); trust if R² ≥ 0.8
```

### 10.2 Gaps the videos do not cover
- Position sizing per stock and diversification limits (only total cash % per regime).
- Stop-loss rules (exits are target-based or regime-based).
- Exact rules for "rate direction" and "balance sheet direction" (which time window, which threshold).
- Valuation of banks and insurers.
- A full DCF method (WACC is only explained at concept level).
- A backtest of the 5-signal model.
- Taxes and transaction costs.

---

## Appendix A — Glossary
| Term | Meaning |
|---|---|
| QE / QT | Quantitative easing (Fed buys bonds, balance sheet grows) / quantitative tightening (Fed sells or runs off bonds) |
| Dot plot | Chart of FOMC members' rate projections |
| WACC | Weighted average cost of capital: blend of cost of debt and cost of equity |
| Risk-free rate | US Treasury yield; core input of cost of equity |
| IFRS 16 | Accounting standard that puts leases on the balance sheet as liabilities |
| Minority interest | Value of a controlled subsidiary's stake owned by others |
| Margin debt | Money that investors borrow from brokers to buy stocks |
| HY spread | Extra yield that junk-rated companies pay over Treasuries |
| Magnificent 7 | Group of the largest US tech stocks |

## Appendix B — Data sources for automation
`➜ Workflow note:` editor addition. The videos name only Yahoo Finance, Investing.com and the FINRA website. Verify each series before you use it.

| Data | Suggested source |
|---|---|
| Fed funds rate | FRED `DFF` (daily), `FEDFUNDS` (monthly) |
| Fed balance sheet | FRED `WALCL` (weekly total assets) |
| Unemployment rate | FRED `UNRATE` |
| Initial jobless claims | FRED `ICSA` |
| Non-farm payrolls | FRED `PAYEMS` (level; take the monthly change) |
| CPI / Core CPI | FRED `CPIAUCSL` / `CPILFESL` (calculate YoY) |
| PPI (final demand) | FRED `PPIFIS` (calculate MoM) |
| Core PCE | FRED `PCEPILFE` |
| VIX | FRED `VIXCLS`, Yahoo `^VIX` |
| HY credit spread | FRED `BAMLH0A0HYM2` (ICE BofA US High Yield OAS) |
| 10-year Treasury (risk-free rate) | FRED `DGS10` |
| ISM Manufacturing / Services PMI | ISM website (not on FRED) |
| Chicago PMI | ISM-Chicago / MNI release (not on FRED) |
| Consumer Confidence | Conference Board release (not on FRED; FRED `UMCSENT` is a different survey, University of Michigan) |
| Margin debt | FINRA "Margin Statistics" page (monthly, ~3–4 week lag) |
| Forward EPS, peers, fundamentals | Yahoo Finance or a data vendor API |
