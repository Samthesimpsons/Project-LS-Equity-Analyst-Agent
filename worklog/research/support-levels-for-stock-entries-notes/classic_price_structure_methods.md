# Classic price-structure methods for support levels and entry timing (excluding Adam Khoo)

Source labels used in these notes:
- [P] = primary source (the author's own text or site).
- [A] = author-affiliated source (for example, MarketSmith, which is an O'Neil product line).
- [S] = secondary summary by a third party.
- [C] = community convention or a third-party implementation choice. It is not the author's rule.
- [snippet] = the fact comes from a search-engine summary. The page itself was not fetched or was blocked (HTTP 403).

Access limits in this session:
- investors.com (IBD) blocks this crawler. No IBD page was read directly.
- thepatternsite.com (Bulkowski) and chartmill.com returned HTTP 403. Their facts come from search summaries only.
- minervini.com has no public methodology pages. It shows only product pages.
- Thus, most O'Neil and Minervini numbers come from [A] or [S] sources. Verify them against the books before you hard-code them.

## 1. William O'Neil / IBD (CAN SLIM): bases, pivot, buy range, volume, 7–8% stop, MA pullbacks, follow-on buys

### Takeaway
O'Neil buys when price trades through a pivot just above the base high, on a volume surge, inside a narrow buy range. He sells at a 7–8% loss. Pullbacks to moving averages are only secondary ("follow-on") entries after a valid breakout.

### Cited Findings

Base definitions (MarketSmith Hong Kong, O'Neil-affiliated [A]):
- Cup with handle: needs a "prior run-up of 30 percent or more". The cup lasts about 6 to 65 weeks. — [MarketSmith HK, Cup with Handle](https://www.marketsmith.hk/cup-with-handle/?lang=en)
- Cup with handle: correction depth is 8% to 50%, "measured from the absolute peak to the low point". The cup is "more like a 'U' than a 'V'". — [MarketSmith HK, Cup with Handle](https://www.marketsmith.hk/cup-with-handle/?lang=en)
- Cup with handle: the handle drifts slightly lower, "preferably on low volume". The pivot is where price passes through the peak price of the handle. The breakout occurs on heavy volume. — [MarketSmith HK, Cup with Handle](https://www.marketsmith.hk/cup-with-handle/?lang=en)
- Flat base: "Flat bases form over a 5 to 65 week range." "The minimum depth is 0% with a maximum of 15%." It "moves straight sideways in a relatively narrow price range". — [MarketSmith HK, Flat Base](https://www.marketsmith.hk/flat-base/?lang=en)
- Double bottom: "A Double Bottom can last from 7 to 65 weeks", "with depth ranges from 10% to 50%". — [MarketSmith HK, Double Bottom](https://www.marketsmith.hk/double-bottom/?lang=en)
- Double bottom: "In almost all cases, the second leg down should undercut the low price of the first to shakeout weak holders of the stock." — [MarketSmith HK, Double Bottom](https://www.marketsmith.hk/double-bottom/?lang=en)
- Double bottom pivot: "The Pivot, or optimum buy point, for a Double Bottom is equal in price to the top of the middle peak of the W." — [MarketSmith HK, Double Bottom](https://www.marketsmith.hk/double-bottom/?lang=en)

Base definitions (secondary):
- StockCharts attributes the cup with handle to O'Neil's 1988 book *How to Make Money in Stocks*. The prior trend should "ideally" be "a few months old". — [StockCharts ChartSchool, Cup with Handle](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle) [S]
- StockCharts: "The cup can last from one to six months, sometimes longer on weekly charts." Ideal depth is 1/3 or less of the prior advance. Volatile markets allow 1/3 to 1/2, and extreme cases up to 2/3. — [StockCharts ChartSchool, Cup with Handle](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle) [S]
- StockCharts: the handle lasts ideally 1 to 4 weeks. It retraces up to 1/3 of the cup's advance, "usually not more". — [StockCharts ChartSchool, Cup with Handle](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle) [S]
- StockCharts: buy on the break above the handle resistance. "There should be a substantial increase in volume on the breakout above the handle's resistance." Target = cup depth (right peak to bottom) added to the breakout price. — [StockCharts ChartSchool, Cup with Handle](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle) [S]
- Other summaries give cup duration 7 to 65 weeks and depth 12% to 33%. — [Quantstrategy.io](https://quantstrategy.io/blog/the-cup-with-handle-pattern-a-deep-dive-into-oneils/) [S, snippet]; [Daypriest Investor](https://daypriestinvestor.substack.com/p/anatomy-of-a-perfect-cup-and-handle) [S, snippet]
- Handle location conflicts: most summaries say "upper half of the cup"; one says "upper third". Handle depth "should not drop more than 10-15%" per one guide. — [Daypriest Investor](https://daypriestinvestor.substack.com/p/anatomy-of-a-perfect-cup-and-handle) [S, snippet]; [Crosstrade](https://crosstrade.io/learn/chart-patterns/cup-and-handle) [S, snippet]

Pivot, buy range, volume, stop:
- IBD buying checklist: the ideal buy point is "10 cents above the peak within the base". The buying range is up to 5% above the ideal buy point. — [IBD Buying Checklist, copy on Scribd](https://www.scribd.com/document/880463593/IBD-BuyingChecklist) [A, snippet]
- IBD buying checklist: on the breakout day, volume "should be at least 40%-50% higher than normal for that stock". — [IBD Buying Checklist, copy on Scribd](https://www.scribd.com/document/880463593/IBD-BuyingChecklist) [A, snippet]
- One secondary summary uses the 50-day average volume as the "normal" volume baseline. — search summary of [Grokipedia, Cup and handle](https://grokipedia.com/page/Cup_and_handle) [S, snippet, low reliability]
- A search for "+10 cents" found it tied to the flat-base range high. No source in this session applied it explicitly to a handle high. The IBD checklist wording ("peak within the base") is general. — [Trends and Breakouts, Flat Base](https://trendsandbreakouts.com/flat-base-pattern) [S, snippet]
- LuxAlgo summary of O'Neil base analysis: the pivot is "a small margin above" resistance (handle high or range high). Buy only as price trades through the pivot on volume "well above average". — [LuxAlgo, O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) [S]
- LuxAlgo: breakout volume "around 40% or more above average". The failure exit is 7 to 8% below the buy point, "the methodology's signature loss rule". Analysis uses weekly charts. — [LuxAlgo, O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) [S]
- LuxAlgo: a base needs a prior uptrend of roughly 30% ("conventionally"). — [LuxAlgo, O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) [S]
- Base count: a new base at least about 20% above the prior base adds one stage. A decline below the prior base's low resets the count. Per "IBD's studies", bases from about the third stage onward fail more often. — [LuxAlgo, O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) [S]
- A substack summary says IBD states that about 50% of breakouts come back to the buy point or below. This is the stated reason for the 5% buy-range cap. — [PTS Breakouts, "Why You Buy Within 5% of the Pivot"](https://ptsbreakouts.substack.com/p/why-you-buy-within-5-of-the-pivot) [S, snippet]
- Some educators narrow the buy zone to 3%–5% above the buy point. — [Bitget wiki, buy point](https://www.bitget.com/wiki/what-is-a-buy-point-in-stocks) [S, snippet, low reliability]

Moving-average pullbacks and follow-on buys:
- Gil Morales and Chris Kacher (former William O'Neil + Co. portfolio managers): "we focus on the 10-day moving average as our buy guide when determining 'continuation' pocket pivot buy points within a stock's uptrend." Volume on the bounce must exceed recent down-volume days. — [Morales & Kacher, *Trade Like an O'Neil Disciple*, O'Reilly](https://www.oreilly.com/library/view/trade-like-an/9780470616536/9780470616536_continuation_pocket_pivots_colon_using_t.html) [P for Morales/Kacher, snippet]
- A secondary entry is a post-breakout pullback to the 50-day moving average where the stock finds support. — [Grokipedia, Cup and handle](https://grokipedia.com/page/Cup_and_handle) [S, snippet, low reliability]
- A normal first pullback after a breakout often comes back to the pivot or to the 20-day or 50-day line. — [PTS Breakouts](https://ptsbreakouts.substack.com/p/why-you-buy-within-5-of-the-pivot) [S, snippet]
- Deron Wagner trades pullbacks of leading stocks to the 10-week moving average. — [Investing.com, Deron Wagner](https://m.investing.com/analysis/how-to-score-big-gains-buying-top-stocks-on-a-pullback-to-the-10week-ma-200604273?ampMode=1) [S, snippet]

### Inferences
- Implementable O'Neil rule set (assembled from the findings above; verify each number against the book):
  - `pivot = max(high over handle or base) + 0.10` (USD).
  - `trigger`: an intraday trade above `pivot` (O'Neil wording "trades through"). A close above `pivot` is a stricter variant.
  - `volume_confirm`: breakout-day volume ≥ 1.4 × 50-day average volume (1.5 × for the stricter reading). Intraday, compare projected full-day volume.
  - `buy_range`: `pivot ≤ entry ≤ 1.05 × pivot`. Above that, the stock is "extended". Do not buy.
  - `stop = entry × (1 − 0.07)` to `entry × (1 − 0.08)`.
  - `base_filters`: prior advance ≥ 30%; base depth within the pattern limits; base stage ≤ 2 preferred.
- If a buyer enters at the top of the buy range (1.05 × pivot), an 8% stop sits at about 0.966 × pivot. That is about 3.4% below the pivot. Thus the stop usually sits inside the upper part of the handle or base.
- O'Neil defines support only indirectly. The handle low and the pivot itself act as support after the breakout. The follow-on entry is a pullback to the pivot or to the 10-day / 50-day (10-week) line.
- MarketSmith HK ranges (cup depth 8%–50%, 6–65 weeks) are wider than the commonly cited 12%–33% and 7–65 weeks. The MarketSmith ranges are probably screener tolerances. The narrower ranges are probably the "ideal" text values. This is an inference; no source states it.

### Gaps
- No direct read of investors.com or of O'Neil's book. These commonly cited rules are not verified in this session: the handle must form in the upper half of the cup; handle decline of about 8%–12%; handle low above the 10-week line; cup depth 12%–33% (up to about 40%–50% in bear markets).
- The exact IBD wording for the 10-week / 50-day line follow-on buy (for example, "first and second pullback to the 10-week line") is not verified.
- Other O'Neil follow-on setups (three-weeks-tight, base-on-base, ascending base, high tight flag) were not researched in detail.
- Double bottom with a handle: a search summary states that the handle peak sets the pivot. The source page was not confirmed.
- Volume threshold conflict: "at least 40%" (LuxAlgo) vs "at least 40%–50%" (IBD checklist). The volume baseline (50-day average) is stated only by low-reliability secondary sources.

## 2. Mark Minervini (SEPA, VCP): Trend Template, volatility contraction, pivot, cheat entries, stops

### Takeaway
Minervini first filters stocks with an 8-condition Trend Template. Then he buys a volatility contraction pattern (VCP) at its pivot, or earlier at a "cheat" area. No primary text was readable; all parameters below come from secondary summaries of his books.

### Cited Findings

Trend Template (summary of *Think & Trade Like a Champion*):
- The eight conditions: (1) price above the 150-day and 200-day SMAs; (2) 150-day SMA above 200-day SMA; (3) 200-day SMA rising for about one month; (4) 50-day SMA above the 150-day and 200-day SMAs; (5) price above the 50-day SMA; (6) price at least 25% above the 52-week low; (7) price within 25% of the 52-week high; (8) IBD Relative Strength rating ≥ 70. — [MQL5, "Automating Classic Market Methods (Part 4): Minervini's Trend Template"](https://www.mql5.com/en/articles/22790) [S]
- The MQL5 article implements "rising for one month" as: 200-day SMA today > 200-day SMA 20 trading days ago. It uses 252 trading days (250 bars in code) for 52 weeks. — [MQL5](https://www.mql5.com/en/articles/22790) [S, the 20-day test is a C choice]
- Threshold conflict: the MQL5 article says *Think & Trade Like a Champion* uses 25% above the 52-week low, while "an earlier book" used 30%. — [MQL5](https://www.mql5.com/en/articles/22790) [S]
- The 200-day should trend up "for at least 1-month (preferably 4-5 months minimum)". — search summary of [ChartMill, Trend Template guide](https://www.chartmill.com/documentation/stock-screener/technical-analysis-trading-strategies/496-Mark-Minervini-Trend-Template-A-Step-by-Step-Guide-for-Beginners) and [DayTrading.com](https://www.daytrading.com/mark-minervini-momentum-strategies) [S, snippet]
- Some screeners substitute EMAs for SMAs. One variant requires the 200-day EMA to exceed its value 20 days earlier. — search summary of [TradingView, Minervini Trend Template EMA](https://in.tradingview.com/script/OXLVw8Bx-Minervini-Trend-Template-EMA) [C, snippet]

VCP and pivot:
- A VCP has typically 2–4 contractions, occasionally 5–6. Each pullback is shallower than the last, roughly half the prior depth (example: 20%, then 10%, then 5%). — [LuxAlgo, Volatility Contraction Pattern](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) [S]
- LuxAlgo measures depth from swing high to swing low on a daily chart. It formalizes volume dry-up as `V_t < SMA(V, 50)` through the final contraction. — [LuxAlgo, VCP](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) [C: formula and 50-bar length are LuxAlgo's]
- LuxAlgo: pivot = high of the final, tightest contraction. Entry = `C_t > Pivot` with `V_t > SMA(V, 50)`. Stop = under the low of the final contraction. If that stop is too wide, wait for a tighter base. Do not widen the stop. — [LuxAlgo, VCP](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) [S/C]
- LuxAlgo invalidation signs: pullbacks that widen; heavy-volume declines inside the base; an undercut that does not recover quickly; a weak-volume breakout that falls back into the range. — [LuxAlgo, VCP](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) [S]
- ChartMill: the number of contractions is "usually somewhere between 2 and 6". Minervini's shorthand "14W 24/5 3T" means a 14-week base, a 24% deepest pullback, a 5% last pullback, and 3 contractions. — [ChartMill, The Complete ChartMill VCP Guide (PDF)](https://www.chartmill.com/images/uploads/The-Complete-ChartMill-VCP-Guide.pdf) [S, snippet]

Cheat entries and stops:
- The Cup Completion Cheat (3C) is "the earliest possible time you can take a position in a stock as a trader". It is an entry earlier than the optimal pivot. — search summary of [ChartMill, Minervini's Cheat Entries](https://www.chartmill.com/documentation/stock-screener/technical-analysis-trading-strategies/502-Mark-Minervinis-Cheat-Entries-Getting-In-Before-the-Breakout) [S, snippet]
- A low cheat forms in the lower one-third or middle one-third of the base. — search summary of [The Setup Factory, Minervini Low Cheat](https://thesetupfactory.substack.com/p/mastering-the-minervini-low-cheat) [S, snippet]
- One community post describes the low cheat as a tight area in the lower third of a base, entered before the pivot, with a half position. — search summary of [TradingView ideas](https://www.tradingview.com/ideas/minervini/page-6) [C, snippet]
- Cheat stop: at the low of the cheat-area candle, or just below the low of the pivot area. — search summaries of [The Setup Factory](https://thesetupfactory.substack.com/p/mastering-the-minervini-low-cheat) and [ChartMill](https://www.chartmill.com/documentation/stock-screener/technical-analysis-trading-strategies/502-Mark-Minervinis-Cheat-Entries-Getting-In-Before-the-Breakout) [S, snippet]
- Maximum stop conflicts: one summary gives 8% to 10% per trade; another gives 7% to 8%. Risk per trade is given as 1.25% to 2.5% of account equity. — search summaries of [Financial Tech Wiz](https://www.financialtechwiz.com/post/mark-minervini-trading-strategy/) and [Elearnmarkets](https://www.elearnmarkets.com/school/units/think-and-trade-like-a-champion) [S, snippet, conflicting]
- minervini.com shows only product pages (Minervini Markets 360, Master Trader Program). It has no public rule text. — [Minervini.com](https://www.minervini.com/) [P]

### Inferences
- Implementable Minervini rule set:
  - `filter`: all 8 Trend Template conditions true on the daily close. Use 25% (newer book) or 30% (older book) for the 52-week-low test; make it a parameter.
  - `setup`: ≥ 2 successive swing pullbacks, each shallower than the prior one; volume below its 50-day average during the last contraction [C].
  - `pivot = high of the last (tightest) contraction`.
  - `trigger`: price > `pivot` with volume > 50-day average [C formula].
  - `stop`: below the low of the last contraction; reject the setup if the stop distance exceeds the maximum stop (7%–10%, conflicting sources).
  - `cheat variant`: a short, tight pause in the lower or middle third of the base; buy above the pause high; stop below the pause low.
- Conditions 5 and 7 force the stock to trade near its highs and above its 50-day line. Thus Minervini is a breakout school with a strict trend filter. The cheat entries move the trigger lower but still buy above a minor high.
- The VCP pivot is a resistance level. The support level is the low of the final contraction, which also sets the stop.

### Gaps
- No primary text was read. These commonly cited Minervini rules are not verified here: "never let a loss exceed 10%"; target average loss of about 6%–7%; exact cheat / low-cheat definitions in *Think & Trade Like a Champion*.
- No source gave a numeric volume multiple for the VCP pivot breakout.
- The RS ≥ 70 condition needs IBD's proprietary RS rating. A reproducible substitute (for example, a 12-month return percentile) is a C choice.

## 3. Stan Weinstein stage analysis and Nicolas Darvas boxes

### Takeaway
Weinstein buys a Stage 2 breakout above a base on a weekly chart, with a rising 30-week MA and positive relative strength. He also buys pullbacks toward the breakout level. Darvas buys above a confirmed "box" top and trails a stop at the box bottom; his book is a narrative, so all mechanical box rules are later readings.

### Cited Findings

Weinstein:
- Weinstein's 1988 book *Secrets for Profiting in Bull and Bear Markets* sets the core rule: buy in Stage 2, sell or short in Stage 4, stand aside in between. — [LuxAlgo, Weinstein Stage Analysis](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]
- Use a 30-week simple moving average on weekly bars. On daily charts, a 150-day average is the usual translation. — [LuxAlgo, Weinstein Stage Analysis](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S; the 150-day translation is C]
- Stage 2 breakout criteria: price closes above base resistance on strong volume; the 30-week average turns up; relative strength moves above zero; the advance makes higher lows. — [LuxAlgo, Weinstein Stage Analysis](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]
- Stage 1 shows a flattening 30-week average with price crossing back and forth across it. — search summary of [LuxAlgo](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S, snippet]
- Mansfield relative strength = (stock/index ratio ÷ its 52-week average − 1) × 100. Zero means average relative performance. Buy candidates read positive or are turning positive. — [LuxAlgo, Weinstein Stage Analysis](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]
- Long entries are taken on Stage 2 breakouts or on pullbacks toward the breakout level. — [LuxAlgo, Weinstein Stage Analysis](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]
- Colin Twiggs's summary: no entries if price is below the 30-week MA or if the MA slopes down. The breakout must have above-average volume. — [Incredible Charts, Breakout Model](https://www.incrediblecharts.com/technical/breakout_model.php) [S] (Twiggs writes "weighted" moving average; other sources say simple.)
- Twiggs's trailing stop: move the stop up to below the low of each successively higher trough, or below the 30-week MA, "whichever is the lower". When the MA levels out (a Stage 3 top), trail below troughs and ignore the MA. — [Incredible Charts, Breakout Model](https://www.incrediblecharts.com/technical/breakout_model.php) [S]
- Exit immediately if price falls below the 30-week MA and the MA no longer rises. — [Incredible Charts, Breakout Model](https://www.incrediblecharts.com/technical/breakout_model.php) [S]
- Bulkowski: Weinstein places stops below the minor low and below the 30-week SMA. He places stops below whole-dollar and half-dollar amounts; for example, a stop at 11.03 moves to 10.93, below 11.00. — search summary of [ThePatternSite, Weinstein Stops](https://www.thepatternsite.com/WeinsteinStops.html) [S, snippet]
- Bulkowski notes that Weinstein considers Stage 2 the ideal time to buy. — search summary of [ThePatternSite, Stages](https://www.thepatternsite.com/Stages.html) [S, snippet]
- A StockCharts forum user suggests testing for volume of "maybe twice the 21 day average". This is a user suggestion, not Weinstein's rule. — search summary of [StockCharts scan forum](https://scan.stockcharts.com/discussion/comment/1860) [C, snippet]

Darvas:
- Box top = a daily high that the next three completed daily highs do not exceed. Box bottom = a daily low that the next three completed daily lows do not undercut; it must sit below the top. — [The Right Trader, Darvas Box Strategy](https://therighttrader.com/learn/trading-strategies/darvas-box-strategy) [S/C]
- The Right Trader entry: buy the first daily close above the box top if that day's volume is at least the 20-day average (excluding the signal day). — [The Right Trader](https://therighttrader.com/learn/trading-strategies/darvas-box-strategy) [C]
- Stop: the initial stop is the box bottom. When a later box confirms a higher bottom, the stop moves up to it. "The stop never moves down." — [The Right Trader](https://therighttrader.com/learn/trading-strategies/darvas-box-strategy) [S]
- The 1960 book *How I Made $2,000,000 in the Stock Market* is a narrative. It describes boxes, raising stops as new boxes form, and an earnings/industry screen, but "does not give a numbered algorithm". The three-day confirmation, volume test, 15% stop cap and 1% sizing are the page's own mechanical reading. — [The Right Trader](https://therighttrader.com/learn/trading-strategies/darvas-box-strategy) [S]
- Sources conflict on details: some count the high day toward the three days, others require the three days after it. Some allow equal highs, others require lower highs. Some use a buy stop at the top, others need a close above it. — search summary of [WallStreetMojo](https://wallstreetmojo.com/darvas-box-theory), [ShareScope tutorial](https://www.sharescope.co.uk/sharescope_tutorial33.jsp), [ThePatternSite, Darvas](https://thepatternsite.com/Darvas.html) [S, snippet, conflicting]
- One example starts a box from a 52-week high followed by three sessions that do not exceed it. — search summary of [WallStreetMojo](https://wallstreetmojo.com/darvas-box-theory) [S, snippet]

### Inferences
- Implementable Weinstein rule set (weekly bars):
  - `filter`: close > SMA(close, 30 weeks); SMA30 slope > 0 (turning up); Mansfield RS > 0 or crossing up.
  - `support/resistance`: the base high is resistance before the breakout and becomes support after it.
  - `trigger A`: weekly close above base resistance with volume above average (multiple not verified; 2× is a C value).
  - `trigger B`: a later pullback toward the breakout level that holds above it and above the rising SMA30.
  - `stop`: below the base's minor low and below SMA30, shifted below the nearest whole or half dollar.
  - `trail`: below each higher weekly trough or below SMA30, whichever is lower.
- Implementable Darvas rule set (daily bars, C parameters): `box_top` confirmed after 3 non-exceeding highs; `box_bottom` confirmed after 3 non-undercutting lows; `trigger` = close (or trade) > `box_top`; `stop` = `box_bottom`, ratcheted up only.
- Weinstein and Darvas both define support as the floor of the last consolidation. Both trail stops under successive higher floors.

### Gaps
- Weinstein's exact breakout-volume multiple ("at least twice the average of the prior weeks" is commonly cited) is not verified in this session.
- Weinstein's exact initial-stop rule and his pullback ("continuation buy") rules are not verified against the book.
- No source tested the Darvas rules against US data with a credible, published methodology.

## 4. Wyckoff method: accumulation phases, spring, test, last point of support (LPS), sign of strength (SOS)

### Takeaway
Wyckoff buys inside or just after an accumulation trading range (TR), after evidence that supply is exhausted. The preferred entries are a low-volume spring or test (Phase C) and the LPS after a sign of strength (Phase D). All volume criteria are relative, not numeric.

### Cited Findings
- Preliminary Support (PS): substantial buying first appears after a long decline; volume rises and spread widens. — [Wyckoff Analytics, The Wyckoff Method](https://www.wyckoffanalytics.com/wyckoff-method/) [P for modern Wyckoff school]
- Selling Climax (SC): spread widens and volume is heavy. "Often price will close well off the low in a SC." — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Automatic Rally (AR): its high marks the upper boundary of the TR. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Secondary Test (ST): price retests the SC area with "a narrowing of spread and decreased volume". It generally stops at or above the SC price. Multiple STs are common. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- The SC and ST lows and the AR high set the TR boundaries (Phase A). — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Spring: "A 'spring' takes price below the low of the TR and then reverses to close within the TR." — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Test: a successful test "typically makes a higher low on lesser volume". A terminal shakeout is "like a spring on steroids". — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- SOS: an advance on wider spread and relatively higher volume. It often follows a spring and validates it. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- LPS: the low of the pullback after an SOS, on diminished spread and volume. There can be more than one. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Back-up (BU): a pullback to former resistance after the breakout. The site uses Robert Evans's "jump across the creek" image for the SOS and a return to the creek for the back-up. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Phases: A stops the downtrend; B builds "cause" with diminishing volume on down-swings; C is a decisive test of supply (spring or shakeout); D shows SOSs on widening spread and LPSs on smaller spread and lower volume; E is markup out of the TR. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Entries: a low-volume spring or low-volume test in Phase C is a point to start "at least a partial long". LPSs in Phase D are good places to start or add to longs. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Stops: the site says "Put your stop-loss in place and then trail it". It gives no stop location relative to the spring, test or LPS. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Reward/risk: buying test 10 needs the estimated upside to be "at least three times the loss" if the initial stop is hit. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Five-step approach: (1) market direction; (2) stocks stronger than the market; (3) a point-and-figure "cause" that meets the minimum objective; (4) the nine buying tests; (5) time the commitment to the market turn ("three-quarters or more" of issues move with the market). — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Community sources say the spring is optional: sometimes support holds and no spring occurs. They also disagree on whether the LPS belongs in Phase C or Phase D. — search summaries of [TradingView, Wyckoff education](https://www.tradingview.com/education/wyckoffmethod) and other TradingView posts [C, snippet, conflicting]

### Inferences
- Implementable Wyckoff rule set (all thresholds are C choices; the source gives only relative terms):
  - `TR`: `support = min(SC low, ST lows)`; `resistance = AR high`.
  - `spring`: low < `support`, close > `support` on the same bar (or within N bars).
  - `spring_test`: a later low > spring low with volume < spring volume ("higher low on lesser volume").
  - `SOS`: a wide-range up bar with above-average volume that reaches or crosses `resistance`.
  - `LPS`: the first pullback low after the SOS with narrower spread and lower volume; ideally above the old TR resistance (back-up).
  - `entry`: partial at the spring test; add at the LPS.
  - `stop` (C): below the spring low for a spring entry; below the LPS low for an LPS entry.
  - `filter`: reward ≥ 3 × risk; stock relatively stronger than the index.
- Wyckoff is the main school that buys at support inside the range. It still needs a demand sign (low-volume test, SOS) before the entry.

### Gaps
- No numeric volume or spread thresholds exist in the source. Software must calibrate "lesser volume" and "wider spread" (for example, versus a 20- or 50-bar average).
- No primary Wyckoff stop-placement rule was found.
- Hank Pruden's and Wyckoff's original course materials were not read.

## 5. Classic technical analysis: swing pivots, role reversal, trendlines, touches, zones vs lines, wick vs close, timeframe, round numbers, gaps, prior highs

### Takeaway
Classic TA defines support as prior reaction lows, broken resistance (role reversal), congestion areas, trendlines and unfilled gaps. Sources agree on concepts but give almost no numeric parameters. Swing-pivot width, zone width and break tolerance are conventions that software must choose.

### Cited Findings
- "Support can be established with the previous reaction lows." — [StockCharts ChartSchool, Support & Resistance](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance) [S]
- Role reversal: "Once the price breaks below a support level, the broken support level can turn into resistance." The reverse also holds. — [StockCharts ChartSchool, Support & Resistance](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance) [S]
- Murphy: after a resistance peak has been broken, it usually provides support on later pullbacks. — [StockCharts, John Murphy's 10 Laws of Technical Trading](https://chartschool.stockcharts.com/table-of-contents/overview/john-murphys-10-laws-of-technical-trading) [P for Murphy]
- Murphy: "the more recently the support or resistance level has been formed, the more power it exerts on subsequent market action." — [StockCharts, John Murphy's "Charting Made Easy"](https://chartschool.stockcharts.com/table-of-contents/overview/john-murphys-charting-made-easy-ebook) [P for Murphy, snippet]
- Murphy: the area near the bottom of a congestion area is a support area when approached from above. — [StockCharts, "Charting Made Easy"](https://chartschool.stockcharts.com/table-of-contents/overview/john-murphys-charting-made-easy-ebook) [P for Murphy, snippet]
- Zones vs lines: "Generally, the tighter the range, the more exact the level." Tight ranges under about two months favor exact levels. Ranges over many months with large swings favor zones. — [StockCharts ChartSchool, Support & Resistance](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance) [S]
- Touches: "After the second test of support at 935, this level is well established." — [StockCharts ChartSchool, Support & Resistance](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance) [S]
- Break tolerance: it is not logical to "consider a support level broken if the price closes an eighth below" the level. No percentage filter is given. — [StockCharts ChartSchool, Support & Resistance](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance) [S]
- Confirmation at support: watch for "signs of increased buying pressure", for example candles with long lower shadows (hammers). — [StockCharts ChartSchool, Support & Resistance](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance) [S]
- Gaps: "some traders believe that unfilled gaps act as areas of support and resistance". — [StockCharts ChartSchool, Gaps and Gap Analysis](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/gaps-and-gap-analysis) [S]
- Murphy: in uptrends, breakaway and runaway gaps usually give support on later dips. — [StockCharts, "Charting Made Easy"](https://chartschool.stockcharts.com/table-of-contents/overview/john-murphys-charting-made-easy-ebook) [P for Murphy, snippet]
- Volume-by-Price bars mark high-volume price ranges as support or resistance. — [StockCharts ChartSchool, Volume-by-Price](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/volume-by-price) [S, snippet]
- Trendlines: "If the lows are too far apart, the relationship between the two points could be suspect." An ideal line uses relatively evenly spaced lows. — [StockCharts ChartSchool, Trend Lines](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/trend-lines) [S, snippet]
- Touches on trendlines: two points give a tentative line; a third touch validates it. A Reddit comment attributes the words "tentative" and "valid" to Murphy's textbook. — [Investing.com Academy](https://www.investing.com/academy/analysis/drawing-accurate-trendlines/) [S, snippet]; [Reddit r/RealDayTrading](https://redlib.ssps.io/r/RealDayTrading/comments/10cmbrl/trendline_terms_and_basics/j4hw8ii/?context=3) [C, snippet]
- Steepness: "the steeper the trendline, the less reliable it is". — search summary of [Trade-Ideas, How to draw trendlines](https://www.trade-ideas.com/learning-center/chart-analysis/how-to-draw-trendlines-correctly/) [S, snippet]
- Wick vs close: Bollinger Bands use closing prices, so an intraday spike below the band does not by itself break a pattern. — [StockCharts ChartSchool, Bollinger Bands](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/bollinger-bands) [S, snippet]
- Round numbers: Weinstein places stops below whole-dollar and half-dollar levels (for example, 10.93 instead of 11.03). — search summary of [ThePatternSite, Weinstein Stops](https://www.thepatternsite.com/WeinsteinStops.html) [S, snippet]
- Timeframe: O'Neil base analysis uses weekly charts. — [LuxAlgo, O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) [S]. Weinstein uses weekly bars and a 30-week MA. — [LuxAlgo, Weinstein](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]. Wyckoff starts with the market direction from index charts. — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- Prior highs: Minervini needs price within 25% of its 52-week high. — [MQL5](https://www.mql5.com/en/articles/22790) [S]. Darvas boxes can start from a 52-week high. — search summary of [WallStreetMojo](https://wallstreetmojo.com/darvas-box-theory) [S, snippet]

### Inferences
- Implementable classic-TA rule set (all numeric values are C choices; sources do not fix them):
  - `swing_low(i)`: `low[i]` < lows of the N bars on each side. Common choices are N = 2 (5-bar fractal) to N = 5. Confirmation lags by N bars.
  - `support_candidates`: prior swing lows; prior swing highs that price has since closed above (role reversal); the low edge of congestion areas; unfilled up-gaps (the gap's lower edge); high-volume price nodes.
  - `zone`: for tight ranges (< about 2 months), use a line; for wider ranges, use a zone (for example, ± a fraction of ATR). This follows the StockCharts guidance; the width is a C value.
  - `strength score`: more touches, more recent formation (Murphy), higher timeframe (weekly), and higher volume at the level raise the score.
  - `break`: needs a close below the zone by more than a tolerance. A close "an eighth" below the level is not a break.
  - `trendline`: 2 swing lows define a tentative line; a 3rd touch validates it; reject very steep or very widely spaced anchors.
  - `entry at support`: a confirmation bar (for example, a hammer or a close above the prior bar high) inside the zone. Stop below the zone low; shift below the nearest round number.
- The polarity rule links classic TA to the breakout schools. An O'Neil pivot, a Weinstein base top, or a Darvas box top becomes support after the breakout.

### Gaps
- No authoritative source in this session fixes the swing-pivot width (N bars each side). The Bill Williams 5-bar fractal (N = 2) is a widely used convention; it was not verified here.
- No source found on round or psychological numbers as support levels (only Weinstein's stop offset).
- No source gives a numeric zone width, wick-vs-close rule for drawing levels, or a percentage break filter.
- No explicit "weekly overrides daily" hierarchy rule was found. It is implied by O'Neil's and Weinstein's use of weekly charts.
- Edwards & Magee and Murphy books were not read directly; only StockCharts excerpts were available.
- No source found on prior all-time-high levels as support, beyond the general polarity rule.

## 6. Moving averages as dynamic support: periods and pullback-buy rules

### Takeaway
Each school uses a different MA family. Common periods are 10-day, 20/21-day EMA, 50-day (10-week), 150-day / 30-week, and 200-day. All schools buy MA pullbacks only inside an established uptrend, with a bullish confirmation bar, and with a stop just below the MA.

### Cited Findings
- StockCharts MA support strategy: the 50-day SMA is the primary support and the 200-day SMA is the fallback. The 50-day must be above the 200-day. "The stronger the upward curve of both MAs and the wider the distance between them, the better." — [StockCharts ChartSchool, Finding Support and Resistance in Moving Averages](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/finding-support-and-resistance-in-moving-averages) [S]
- StockCharts: wait for a pullback toward the 50-day SMA. If price breaks below it, wait for a pullback toward the 200-day SMA. Look for a bullish price signal at or near the MA. — [StockCharts, MA support](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/finding-support-and-resistance-in-moving-averages) [S]
- StockCharts entry options: buy on a break above the high of the bounce candle, buy at once, or buy at the next open. Stop "a few points below" the 50-day or 200-day SMA. Target: 2:1 reward-to-risk, a measured move, or the next resistance. — [StockCharts, MA support](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/finding-support-and-resistance-in-moving-averages) [S]
- StockCharts gives no required number of prior MA touches. Its example cites two bounces off the 50-day. — [StockCharts, MA support](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/finding-support-and-resistance-in-moving-averages) [S]
- Oliver Kell's EMA Crossback: after a strong rally off the lows, the first pullback to the 10-day or 20-day EMA is a low-risk entry. — [TraderLion, Oliver Kell's EMA Crossback](https://traderlion.com/technical-analysis/trading-the-ema-crossback/) [S, snippet]
- Morales & Kacher use the 10-day MA as the buy guide for continuation pocket pivots. — [O'Reilly, *Trade Like an O'Neil Disciple*](https://www.oreilly.com/library/view/trade-like-an/9780470616536/9780470616536_continuation_pocket_pivots_colon_using_t.html) [P for Morales/Kacher, snippet]
- A StockCharts article calls the 21-day EMA the "first line of defense" in an uptrend, with the 50-day line as the second level. — [StockCharts Articles, "Pullback or Pitfall? Let the 21-Day EMA Be Your Guide"](https://articles.stockcharts.com/article/stock-market-pullback-or-pitfall-21-day-moving-average-guide/) [S, snippet]
- Weinstein: 30-week SMA (150-day daily equivalent). — [LuxAlgo, Weinstein](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]
- Minervini: 50/150/200-day SMAs in the Trend Template. — [MQL5](https://www.mql5.com/en/articles/22790) [S]
- O'Neil follow-on: pullback to the 50-day line (10-week line) after a breakout. — [Grokipedia](https://grokipedia.com/page/Cup_and_handle) [S, snippet, low reliability]; [Investing.com, Deron Wagner on the 10-week MA](https://m.investing.com/analysis/how-to-score-big-gains-buying-top-stocks-on-a-pullback-to-the-10week-ma-200604273?ampMode=1) [S, snippet]

### Inferences
- Period map (practitioner → MA → role):
  - Morales/Kacher: 10-day SMA → continuation buy guide for fast leaders.
  - Kell: 10-day and 20-day EMA → first pullback after a new uptrend.
  - StockCharts article (not a named school): 21-day EMA → first support; 50-day → second.
  - O'Neil/IBD: 50-day / 10-week → main follow-on buy and a sell warning.
  - Minervini: 50/150/200-day SMA → trend filter, not entry triggers.
  - Weinstein: 30-week SMA (≈150-day) → stage filter and trailing stop.
  - StockCharts strategy: 50-day primary, 200-day fallback.
- Common pullback rule: (1) uptrend filter (MA rising, faster MA above slower MA, price above long MA); (2) low trades at or near the MA; (3) a bullish confirmation bar; (4) trigger above the confirmation-bar high; (5) stop below the MA or below the pullback low; (6) prefer the first or second pullback after a breakout.
- The faster the MA, the steeper and stronger the trend it suits. A stock that respects the 10-day line is stronger than one that needs the 50-day line.

### Gaps
- No primary source gives an exact distance band for "at the MA" (for example, low within X% of the MA).
- The common claim that the first and second touches of the 10-week line are higher-probability than later touches is not verified here.
- No primary Kell text was read; the EMA Crossback facts come from a TraderLion summary.

## 7. Fibonacci retracements and Bollinger Bands as support tools

### Takeaway
Fibonacci levels and Bollinger Bands are alert zones, not stand-alone buy signals. John Bollinger explicitly states that a lower-band tag is not a buy signal; his bottom setup is the W-bottom with a retest that holds above the lower band.

### Cited Findings

Fibonacci:
- StockCharts retracement levels: 23.6%, 38.2%, 50% and 61.8%. 38.2% and 61.8% are often rounded to 38% and 62%. The page does not mention 78.6%. — [StockCharts ChartSchool, Fibonacci Retracements](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-annotation-tools/fibonacci-retracements) [S]
- 50% is not a Fibonacci ratio. It comes from Dow Theory's observation that the Averages often retrace half their prior move. — [StockCharts, Fibonacci Retracements](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-annotation-tools/fibonacci-retracements) [S]
- Strength: 23.6% is shallow (flags, short pullbacks); 38.2%–50% is moderate; 61.8% is the deep "golden retracement". — [StockCharts, Fibonacci Retracements](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-annotation-tools/fibonacci-retracements) [S]
- Retracement levels are alert zones. Confirm with candlesticks (for example, a hammer), price patterns, momentum (MACD, Williams %R, Chaikin Money Flow), volume and moving averages. "The more confirming factors, the more robust the signal." — [StockCharts, Fibonacci Retracements](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-annotation-tools/fibonacci-retracements) [S]
- Murphy: chartists also use 38% and 62% retracements, called Fibonacci retracements. — [StockCharts, John Murphy's 10 Laws](https://chartschool.stockcharts.com/table-of-contents/overview/john-murphys-10-laws-of-technical-trading) [P for Murphy, snippet]
- The StockCharts page does not say which swing to anchor to, or whether to use wicks or closes. — [StockCharts, Fibonacci Retracements](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-annotation-tools/fibonacci-retracements) [S]

Bollinger Bands (John Bollinger's own rules):
- Defaults: 20-period average, 2 standard deviations. These are starting points. — [BollingerBands.com, Bollinger Band Rules, rule 9](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Scale deviations with length: "from 2 at 20 periods, to 2.1 at 50 periods"; 1.9 at 10 periods. — [BollingerBands.com, rule 11](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Use an SMA for the middle band (rule 12). Exponential bands need exponential averages for both the middle band and the standard deviation (rule 13). — [BollingerBands.com](https://www.bollingerbands.com/bollinger-band-rules) [P]
- "Tags of the bands are just that, tags not signals." A lower-band tag is not a buy signal. — [BollingerBands.com, rule 6](https://www.bollingerbands.com/bollinger-band-rules) [P]
- "In trending markets price can, and does, walk up the upper Bollinger Band and down the lower Bollinger Band." — [BollingerBands.com, rule 7](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Closes outside the bands are at first continuation signals, not reversal signals. — [BollingerBands.com, rule 8](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Bands help clarify "M" tops and "W" bottoms. — [BollingerBands.com, rule 5](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Combine the bands with an indicator that is not directly related; for example, momentum plus volume. "two momentum indicators aren't better than one." — [BollingerBands.com, rule 4](https://www.bollingerbands.com/bollinger-band-rules) [P]
- About 90% of data falls inside default bands, not 95%; make no normal-distribution assumptions. — [BollingerBands.com, rule 14](https://www.bollingerbands.com/bollinger-band-rules) [P]
- %b shows where price is within the bands (an adaptation of the Stochastics formula). It helps with divergences, pattern recognition and system code. — [BollingerBands.com, rules 15–16](https://www.bollingerbands.com/bollinger-band-rules) [P]
- BandWidth = band width relative to the middle band; with defaults it equals "four times the coefficient of variation". Its best-known use is "The Squeeze". — [BollingerBands.com, rules 18–19](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Bands identify setups where "the odds may be in your favor". They are not continuous advice. — [BollingerBands.com, rule 22](https://www.bollingerbands.com/bollinger-band-rules) [P]
- W-bottom steps: (1) a first reaction low, usually below the lower band; (2) a bounce toward the middle band; (3) a second low, lower than the first, that holds above the lower band; (4) a strong move off the second low that breaks resistance. — [StockCharts ChartSchool, Bollinger Bands](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/bollinger-bands) [S, snippet]
- %B = 0 at the lower band and < 0 when price closes below it. Readings below 0.20 mean price is near the lower band. — [StockCharts ChartSchool, %B Indicator](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/b-indicator) [S, snippet; the 0.20 value is StockCharts' convention]

### Inferences
- Implementable Bollinger W-bottom rule:
  - `bands`: SMA(close, 20) ± 2 × stdev(close, 20); `%b = (close − lower) / (upper − lower)`.
  - `low1`: a swing low with close < lower band (%b < 0).
  - `bounce`: a rally toward the middle band; its high = `resistance`.
  - `low2`: a new swing low ≤ `low1` (price) but with close ≥ lower band (%b > 0). This is a positive %b divergence.
  - `trigger`: close > `resistance`; confirm with a volume-based indicator that does not make a new low (Bollinger rule 4).
  - `stop` (C): below `low2`.
- Implementable Fibonacci rule: anchor at the swing low and swing high of the last impulse (wick or close is a C choice); mark 38.2/50/61.8%; buy only on a confirmation bar inside a level that coincides with another support (prior swing high, MA, gap). Stop below the next deeper level or the swing low (C).
- A pure "buy the lower band" rule contradicts Bollinger's rules 6–8. Software must not label it as Bollinger's method.

### Gaps
- No primary Bollinger source in this session states a W-bottom stop rule or a numeric volume-indicator threshold.
- No primary source defines Fibonacci anchors (wick vs close, which swing).
- Bulkowski's measured statistics for Fibonacci levels or W-bottoms were not reachable (thepatternsite.com returned HTTP 403).

## 8. Mean reversion vs breakout: where each school sits

### Takeaway
Almost every school here is trend-following; the split is the trigger location. O'Neil, Minervini, Darvas and Weinstein buy above resistance. Wyckoff and MA/Fibonacci pullback methods buy near support inside an uptrend, and even these use a minor-high break as the trigger.

### Cited Findings
- O'Neil: buy only as price trades through the pivot on volume "well above average". — [LuxAlgo, O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) [S]
- IBD (per a secondary source): about 50% of breakouts come back to the buy point or below. — [PTS Breakouts](https://ptsbreakouts.substack.com/p/why-you-buy-within-5-of-the-pivot) [S, snippet]
- Minervini: the trade is the move through the pivot on expanding volume. — [LuxAlgo, VCP](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) [S]. The 3C cheat is an entry earlier than the optimal pivot. — [ChartMill, Cheat Entries](https://www.chartmill.com/documentation/stock-screener/technical-analysis-trading-strategies/502-Mark-Minervinis-Cheat-Entries-Getting-In-Before-the-Breakout) [S, snippet]
- Darvas: buy above the box top. — [The Right Trader](https://therighttrader.com/learn/trading-strategies/darvas-box-strategy) [S]
- Weinstein: buy Stage 2 breakouts or pullbacks toward the breakout level. — [LuxAlgo, Weinstein](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) [S]
- Wyckoff: buy a low-volume spring or test (Phase C) and the LPS after an SOS (Phase D). — [Wyckoff Analytics](https://www.wyckoffanalytics.com/wyckoff-method/)
- StockCharts MA strategy: buy pullbacks to the 50-day SMA when the 50-day is above the 200-day. — [StockCharts, MA support](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/finding-support-and-resistance-in-moving-averages) [S]
- Kell: buy the first pullback to the 10- or 20-day EMA after a strong rally. — [TraderLion](https://traderlion.com/technical-analysis/trading-the-ema-crossback/) [S, snippet]
- Bollinger: band tags are not signals; closes outside the bands are first continuation signals. — [BollingerBands.com, rules 6 and 8](https://www.bollingerbands.com/bollinger-band-rules) [P]
- Fibonacci levels are alert zones that need confirmation. — [StockCharts, Fibonacci Retracements](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-annotation-tools/fibonacci-retracements) [S]
- Bulkowski cup with handle (bull market, upward breakouts): rank 3 of 39; break-even failure rate 5%; average rise 54%; throwback rate 62%; 61% meet the price target. — search summary of [ThePatternSite, Cup with Handle](https://www.thepatternsite.com/cup.html) [S, snippet; page returned 403]
- Bulkowski defines a failure as price not moving more than 5% past the breakout before reversing. Many pages misread the 5% failure rate as a "95% success rate". — search summary; the result set included [LuxAlgo, cup and handle success rates](https://www.luxalgo.com/blog/cup-and-handle-pattern-success-rates-explained/) and [Alphaex Capital](https://www.alphaexcapital.com/stocks/technical-analysis-for-stock-trading/price-action-and-chart-patterns/cup-and-handle-pattern-explained) [S, snippet; the exact page for each claim is not confirmed]

### Inferences
- Position of each school:

| School | Trigger location | Support role | Trend filter |
|---|---|---|---|
| O'Neil / IBD | Above pivot (base high + $0.10) | Pivot and handle low after breakout; 10-day / 50-day line for follow-on buys | Prior advance ≥ 30%; market in confirmed uptrend |
| Minervini | Above VCP pivot; cheat = above a tight pause lower in the base | Last contraction low (stop) | 8-point Trend Template |
| Darvas | Above box top | Box bottom (stop, trailed up) | Near 52-week highs; earnings screen |
| Weinstein | Above base resistance; or pullback to breakout level | Old base top; 30-week MA; minor lows | Stage 2, rising 30-week MA, Mansfield RS > 0 |
| Wyckoff | Spring test / LPS (at support); SOS = breakout | TR low, spring low, LPS | Market direction; relative strength |
| Classic S/R | Confirmation bar at support zone | Swing lows, role reversal, gaps, congestion | Not fixed |
| MA pullback | Above the bounce-bar high at the MA | 10/20/21/50/200 MA | MA rising; faster MA above slower MA |
| Fibonacci | Confirmation bar at 38.2/50/61.8% | Retracement level plus confluence | Prior impulse up |
| Bollinger | Break of W-bottom resistance | Lower band (retest must hold above it) | None required |

- No author in this set endorses counter-trend mean reversion (buy a falling stock at a lower band or a support line without a demand sign). Bollinger rejects band tags as signals.
- Even "buy at support" methods trigger on a minor breakout: the bounce-bar high (StockCharts), the cheat-area high (Minervini), the W-bottom resistance (Bollinger), or the SOS (Wyckoff). Thus software can use one trigger engine: "price crosses above a reference high, with a volume condition, and a stop below a reference low". Only the reference levels differ by school.
- Breakout entries have a defined price (pivot) but can fail quickly. The IBD 50% retrace claim and Bulkowski's 62% throwback rate both suggest a second entry at the old pivot on the first pullback. This links breakout and pullback logic.
- A combined rule engine needs these method-specific parameters: pivot offset, buy range, volume multiple and baseline, stop type (percent vs structure), MA family, swing width N, zone width and break tolerance. Parameters marked [C] above have no author-fixed value and need backtesting on US equities.

### Gaps
- No controlled study in this session compares breakout entries with pullback entries on US equities.
- Bulkowski's statistics for flat bases, double bottoms, Darvas boxes, Weinstein breakouts and Fibonacci levels were not reachable.
- Bulkowski numbers vary by edition. An older edition table shows different values (for example, average rise 34% and throwback 58%), and the column labels were not clear. — search summary of a [PDF excerpt of Bulkowski's book](http://www.sponser.co.il/ForumFiles/6910Cup%20With%20Handle.pdf) [snippet, unofficial copy]
