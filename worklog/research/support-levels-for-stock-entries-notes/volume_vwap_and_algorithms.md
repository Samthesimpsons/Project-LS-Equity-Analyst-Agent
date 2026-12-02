# Volume-based support, anchored VWAP, and algorithmic support detection

Scope: daily and weekly bars for US stocks. The notes show where a method needs intraday data. Values that come from a source have a citation. Values that I infer have the label "(inferred)".

Source-quality legend:
- Primary: the author or the vendor of the method (TradingView docs, StockCharts docs, alphatrends.net, papers).
- Secondary: a third-party summary or a community script.
- "Search snippet": the text came from a search-result extract. I did not read the full page.

## 1. Volume profile and market profile (POC, value area, HVN, LVN, profile types)

### Takeaway
The point of control (POC) is the price row with the highest volume. The value area (VA) is the band that holds 70% of the volume. The VA grows outward from the POC one row at a time. High-volume nodes (HVN) are candidate support. Low-volume nodes (LVN) are thin zones that price crosses fast. A correct profile needs intraday data. A daily-only system must approximate the profile, and the approximation loses precision.

### Cited Findings
- Definitions from TradingView (primary) — [TradingView: Volume Profile](http://www.tradingview.com/support/solutions/43000502040-volume-profile/):
  - POC: "The price level for the time period with the highest traded volume."
  - VA: the price range that holds a set percentage of the period volume. "Typically, this percentage is set to 70%." The user can change it.
  - VAH and VAL: the highest and the lowest price levels in the VA.
  - HVN: a volume peak at a price level. TradingView calls it a consolidation zone or a fair value area.
  - LVN: a volume valley. It usually forms during fast breakouts or breakdowns. TradingView calls it an "unfair value area."
  - The page gives no numeric thresholds for HVN or LVN.
- Value-area algorithm (TradingView, primary) — [TradingView: Volume Profile](http://www.tradingview.com/support/solutions/43000502040-volume-profile/):
  1. Sum the total volume of the profile.
  2. Multiply it by the VA percentage (default 70%). The result is the target volume.
  3. Include the POC row. Subtract its volume from the target.
  4. Compare the next row above the POC with the next row below the POC. Select the row with more volume.
  5. Add the selected row if it does not exceed the remaining target. Update VAH or VAL. If it exceeds the target, stop.
  6. Advance one row on the side that you added. Keep the current row on the other side. Repeat step 4.
  7. Tie rule: if the volumes are equal, select the row nearer to the POC. If the distances are also equal, select the row above.
- Dalton (Market Profile, "Mind Over Markets", appendix): the VA is the region that holds 70 percent of the day volume. The calculation adds "dual price" totals (two price rows at a time) with the highest volume until it reaches 70 percent. When volume is not available, TPO counts replace volume — [O'Reilly: Mind Over Markets, Appendix 1](https://oreilly.com/library/view/mind-over-markets/9781118659762/b01.html) (search snippet; the page returned HTTP 403).
- Data requirement: TradingView builds each profile from lower-timeframe bars of the same symbol. Example: a daily session profile loads all 1-minute bars of that session — [TradingView: Volume Profile](http://www.tradingview.com/support/solutions/43000502040-volume-profile/).
- Up and down volume: a lower-timeframe bar counts as up volume if close ≥ open. It counts as down volume if close < open — [TradingView: Volume Profile](http://www.tradingview.com/support/solutions/43000502040-volume-profile/).
- Profile types in TradingView: Auto anchored, Fixed range, Periodic, Session, Session HD, Visible range — [TradingView: Volume Profile](http://www.tradingview.com/support/solutions/43000502040-volume-profile/).
- Fixed Range Volume Profile: the inputs are Rows Layout and Row Size. The real row count can differ from the specified number because of tick-size rounding — [TradingView: Fixed Range Volume Profile](https://ru.tradingview.com/support/solutions/43000480324) (search snippet).
- Row count: I found no official built-in default. One community script uses 24 rows (range 10–100) and a 70% VA — [Fixed Range Volume Profile (ApexFlow)](https://www.tradingview.com/script/MKcYFqdB-Fixed-Range-Volume-Profile-ApexFlow/) (secondary, search snippet).
- HVN as support, hedged claims:
  - OANDA says high-volume areas "often act as key support or resistance" — [OANDA](https://www.oanda.com/us-en/trade-tap-blog/trading-knowledge/volume-profile-explained) (search snippet).
  - Capital.com says price "may slow" at an HVN, "although this is not guaranteed" — [Capital.com](https://capital.com/en-ae/learn/technical-analysis/volume-profile-trading) (search snippet).
- 70% VA and one standard deviation: only a forum post links the two (VA ≈ 68% ≈ one SD). Dalton does not state this link — [NexusFi forum](https://nexusfi.com/showthread.php?p=910061) (search snippet; low-quality source).
- Python tools for OHLCV input:
  - `volprofile` takes open, high, low, close, volume columns. It returns `minPrice`, `maxPrice`, `aggregateVolume` per price bin — [PyPI: volprofile](https://pypi.org/project/volprofile/).
  - `py-market-profile` has `mode='vol'` (volume profile) and `mode='tpo'` (time-price-opportunity count) — [GitHub: py-market-profile](https://github.com/jec324/py-market-profile); [MarketProfile docs](https://marketprofile.readthedocs.io/en/stable/).
  - A common approximation spreads each bar's volume across the price bins that the bar's high–low range covers — [TradingView script eG8a0CeM](https://www.tradingview.com/script/eG8a0CeM/) (search snippet).
  - Standard OHLCV bars have no trade-by-trade data. Thus an OHLC-based profile cannot measure true buy or sell volume — [Precision Volume Profile (AxeAlgo)](https://www.tradingview.com/script/0ZeyEITk-Precision-Volume-Profile-AxeAlgo/) (search snippet).

### Inferences
- Daily-only approximation (inferred): for each daily bar, spread its volume evenly over the bins between `low` and `high`. An alternative is a triangular weight that peaks at typical price `(H+L+C)/3`. Sum over all bars in the range. This is the fallback when 1-minute or 5-minute data is not available.
- Better approximation (inferred): use intraday bars (5-minute or 30-minute) for the last 6–12 months. Use the daily approximation only for older history.
- Bin width (inferred): use about 0.1–0.25 × ATR(14) at the end of the range, or 50–100 bins over the range. Smaller bins add noise. Larger bins merge separate nodes.
- Profile ranges for stock entries (inferred):
  - Fixed range from a major swing low, an earnings gap, or a base start to the current bar.
  - Composite profile over the last 6 or 12 months of daily bars.
  - Weekly-session profiles are not useful on daily bars, because each "session" is only five bars.
- HVN and LVN detection (inferred): smooth the volume-at-price histogram, for example with a 3-bin moving average. Run `scipy.signal.find_peaks` on it. HVN = peaks with prominence above about 10% of the maximum bin. LVN = peaks of the negated histogram.
- Use (inferred): POC or HVN below price = candidate support zone. An LVN directly below an HVN means price can fall fast through the gap if the HVN fails. Put the stop below the LVN, not inside it.

### Gaps
- I found no official numeric HVN or LVN threshold in TradingView, CME, or thinkorswim documentation.
- I did not verify the built-in TradingView row-count defaults or the composite-profile behavior.
- I did not access Steidlmayer's primary text. The Dalton text came only from a search snippet.
- I found no empirical study that measures POC, VA, or HVN support hit rates on US stocks.

## 2. Anchored VWAP (Brian Shannon): anchors, support behavior, entry and stop rules

### Takeaway
Anchored VWAP (AVWAP) is a VWAP that starts at a chosen event bar and ends at the current bar. Shannon anchors to events where price "began or reversed." When price stays above an AVWAP, the average buyer since the event has a profit, so buyers tend to defend it. Shannon does not use a fixed-percentage stop. He puts the stop below the most recent relevant higher low, or just below the anchor line.

### Cited Findings
- Formula: AVWAP uses the same formula as VWAP. The chartist selects the first bar. "The last bar is always the most recent bar available." Price before the anchor "should be excluded from the calculations" — [StockCharts ChartSchool: Anchored VWAP](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/anchored-vwap).
- VWAP formula: VWAP_t = Σ(P_i·V_i) / Σ(V_i), with the sum from the anchor bar to t — [DeepSupp, arXiv:2507.01971, Eq. 1](https://arxiv.org/pdf/2507.01971).
- Anchor examples (StockCharts): a significant high or low, an earnings announcement, a gap, news, or "any point of interest" — [StockCharts ChartSchool](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/anchored-vwap).
- Confluence: "Where multiple Anchored VWAP lines converge, that can indicate an especially strong area of support or resistance" — [StockCharts ChartSchool](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/anchored-vwap); the same statement appears in [Barchart](https://www.barchart.com/education/technical-indicators/anchored_vwap) (search snippet).
- Shannon (primary, alphatrends.net, 2017) — [Alphatrends: How To Use The Anchored VWAP](https://alphatrends.net/archives/2017/12/use-anchored-vwap-avwap/):
  - An event is "any date from which price movement began or reversed."
  - His examples: earnings dates, week-to-date, month-to-date, year-to-date, FDA and Fed announcements, and simple swing highs and lows.
  - His SPY anchors: the election date, the start of 2017, significant pullback lows, a panic low, and swing highs.
  - If price stays above an AVWAP, the average participant since that date is "assumed to be in a winning position."
  - "The longer the anchor point is on the chart, the less sensitive to current price action it will become."
  - "Price has memory." Broken support tends to act as resistance. Broken resistance tends to act as support.
  - Mechanism: "trapped longs" try to exit at breakeven. Their supply forms resistance below the AVWAP.
  - In a trend, AVWAPs act as dynamic levels when horizontal levels are not clear.
  - Example: buyers defended the 2017 YTD AVWAP during pullbacks in March and April.
  - Example: a cluster of AVWAPs at 264–264.25 acted as resistance. He expected it to become support after a gap higher.
  - The page gives no entry rules, stop rules, or numeric slope or distance thresholds.
- Shannon, earnings-gap anchor (primary): he plots VWAP from Jan 1 and from Jan 24, the date of an earnings gap lower in AAPL. He calls a reclaim of that average price "a milestone" for buyers — [Alphatrends: VWAP "Since the Events" in Apple](https://alphatrends.net/archives/vwap-since-the-events-in-apple-aapl/) (search snippet).
- Shannon, event-gap rule (primary): "After an event-driven move, watch the anchored VWAP from the gap as your risk zone. Buy only if it bounces off that anchor with a stop just below" — [Alphatrends: PLTR, AMD & MP setups](https://alphatrends.net/archives/palantir-amd-and-mp-trade-setups-risk-zones-for-the-week-ahead/) (search snippet).
- Shannon: indicators, AVWAP included, "are areas of interest, not guarantees" — [alphatrends.net search results](https://alphatrends.net/archives/stocks-that-look-ready-and-those-you-should-avoid-brians-weekly-breakdown/) (search snippet; exact post not verified).
- Shannon, stop rule (interview): he buys a higher high above a rising AVWAP. He does not want a fixed 4%, 7%, or 8% stop. He puts the stop below "the most recent and relevant higher low" — [Yahoo Finance video: How to chart anchored VWAP multiple time frames](https://uk.finance.yahoo.com/video/chart-anchored-vwap-multiple-time-140029041.html) (search-indexed transcript snippet; the fetched page had no transcript).
- Shannon, gap behavior (primary, session VWAP on intraday charts): "it is usually a suckers bet to purchase the stock as it gaps up." He waits until buyers take control again. Entry examples: a cross back above the daily VWAP, or a break of the morning high while price is above a falling VWAP. Stop example: "just below 5.00" after a gap open near 5.20. Trend filter: rising 10-, 20-, and 50-day MAs — [Alphatrends: Chase the Gap, or Wait for VWAP?](https://alphatrends.net/archives/chase-the-gap-or-wait-for-vwap/).
- Book: "Maximum Trading Gains with Anchored VWAP: The Perfect Combination of Price, Time, and Volume" — [The Friendly Bear podcast episode title](https://www.buzzsprout.com/1782340/12390951-brian-shannon-anchored-vwap-the-perfect-combination-of-price-time-volume) (search result); the same subtitle appears in a Yahoo Finance interview listing that now returns 404 ([AOL mirror](https://www.aol.com/news/heres-traders-vwap-ultimate-sentiment-151803452.html)).
- Automatic anchor options in TrendSpider: highest high, lowest low, highest volume, recent gap, or "Blue Raindrop" — [TrendSpider Learning Center: Anchored VWAP](https://trendspider.com/learning-center/anchored-vwap/) (search snippet).
- Secondary, unverified paraphrase of a Shannon interview — [forex.in.rs: Anchored VWAP basics](https://www.forex.in.rs/anchored-vwap-basics) (search snippet; the page refused the connection):
  - Anchors: the earnings day, the exact pivot high or low that launched the trend, the IPO open, the first 1–5 minutes of a gap day.
  - Stack several AVWAPs. A confluence of two or more anchors within 0.5% is a higher-quality zone. Put the stop inside the cluster.
  - Stop 0.2–0.4 ATR (or 5–15 cents) beyond the failure wick. Trail with the last higher low.
  - Treat these numbers with caution. I could not confirm them in Shannon's own text.

### Inferences
- Daily-bar AVWAP (inferred): use typical price `(H+L+C)/3` × daily volume, summed from the anchor bar. On daily bars the anchor bar is a full session. An intraday anchor (for example, the first 5 minutes of a gap day) needs intraday data.
- Automatic anchor set for a daily detector (inferred, based on the sources above):
  - Each earnings date in the last 4–8 quarters. Give priority to gap days where |open − prior close| ≥ 1 × ATR(14) and volume ≥ 2 × 50-day average.
  - First trading day of the year (YTD), of the quarter, and of the month.
  - 52-week high and 52-week low bars.
  - The highest-volume bar in the last 252 days.
  - The most recent major swing low and swing high, for example from a ZigZag with a 10% threshold.
  - The IPO date for stocks with less than about 3 years of history.
- Support test against an AVWAP (inferred): `low ≤ AVWAP × (1 + 0.5%)` and `close ≥ AVWAP`. Count more when several AVWAPs are within 0.5% or 0.5 × ATR of each other.
- AVWAP break (inferred): two consecutive daily closes below the AVWAP, or one close below it by more than 0.5 × ATR(14).
- Trend context (inferred from Shannon): accept AVWAP support entries only when the stock makes higher highs and higher lows above a rising AVWAP, with rising 10-, 20-, and 50-day MAs.

### Gaps
- I did not access the book text. I could not confirm Shannon's own IPO anchor rule or any fixed stop buffer.
- I found no backtest or published hit rate for AVWAP support on US stocks.
- The weekly/daily multi-timeframe method in "Technical Analysis Using Multiple Timeframes" is not in these notes. I did not access the book.

## 3. Other volume methods (reversal bars, gaps, accumulation days, OBV, pocket pivots)

### Takeaway
Most volume confirmation rules compare the current volume with recent volume. Pocket pivots, accumulation days, and OBV give exact, codable rules. High-volume reversal bars and gap-with-volume levels are common in practice, but I found no primary source with exact thresholds.

### Cited Findings
- Pocket pivot (Morales and Kacher, "Trade Like an O'Neil Disciple", 2010):
  - An up day whose volume exceeds the highest down-day volume of the prior 10 sessions. Up-day volume does not set the bar — [LuxAlgo: Pocket Pivot](https://www.luxalgo.com/library/concept/pocket-pivot/) (secondary); [O'Reilly: Definition of a Pocket Pivot Buy Point](https://www.oreilly.com/library/view/trade-like-an/9780470616536/9780470616536_definition_of_a_pocket_pivot_buy_point.html) (search snippet).
  - Context: inside a base or an early advance. It should act constructively near the 10-day MA. It can undercut the 10-day MA if the volume rule holds — [chartmill: Pocket Pivots](https://chartmill.com/documentation/technical-analysis/indicators/36-Pocket-Pivots) (search snippet).
  - One source says only the volume signature has an exact definition — [chartmill](https://chartmill.com/documentation/technical-analysis/indicators/36-Pocket-Pivots) (search snippet).
- IBD accumulation and distribution days (index-level rule):
  - Distribution day: a major index closes down at least 0.2% on higher volume than the prior session. Accumulation day: the mirror rule (up ≥ 0.2% on higher volume) — [Bulkowski: Distribution Day](https://thepatternsite.com/DistributionDay.html); [LuxAlgo: Distribution Days](https://www.luxalgo.com/library/concept/distribution-days.md) (search snippets).
  - A distribution day drops out of the count after 25 sessions, or earlier if the index rallies 5% above that day's close — [LuxAlgo: Distribution Days](https://www.luxalgo.com/library/concept/distribution-days.md) (search snippet).
  - One script uses 5 distribution days in 20 sessions as a downtrend signal — [TradingView: IBD Distribution Tracker](https://www.tradingview.com/script/4iQbqb6k-IBD-Distribution-Tracker/) (secondary).
  - A stock-level variant uses volume ≥ 1.25 × 20-day average volume — [TradingView search results for IBD distribution scripts](https://www.tradingview.com/scripts/distributiondays/) (secondary, search snippet).
  - I did not find IBD's own published method.
- On-balance volume (StockCharts, primary) — [StockCharts ChartSchool: OBV](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/on-balance-volume-obv):
  - If close > prior close: OBV = prior OBV + volume. If close < prior close: OBV = prior OBV − volume. If equal: no change.
  - The base indicator has no parameters.
  - Granville noted that OBV "would often move before price."
  - Bullish divergence: OBV makes a higher low while price makes a lower low.
  - "OBV can be used to confirm a price trend, upside breakout or downside break."
  - OBV is "not a standalone indicator."
- Volume features in a published detector: VolumeRatio_t = V_t / mean(V over the last 20 bars). PriceChangeVolume_t = ((P_t − P_{t−1}) / P_{t−1}) × V_t — [DeepSupp, arXiv:2507.01971](https://arxiv.org/pdf/2507.01971).
- DeepSupp "Volume Confirmation" metric: it checks whether high volume comes with support bounces — [DeepSupp](https://arxiv.org/pdf/2507.01971). The paper does not give the exact threshold.

### Inferences
- Codable volume features for each candidate support zone (inferred):
  - `vol_ratio_at_pivot` = volume of the pivot-low bar / 50-day average volume. Flag ≥ 1.5 as a high-volume reversal.
  - High-volume reversal bar: a bar with low inside the zone, close in the upper 50% of its range, and `vol_ratio` ≥ 1.5–2.0.
  - Gap level: the prior-close level of a gap-up day with `vol_ratio` ≥ 2. The gap day low and the gap AVWAP are also candidates.
  - Accumulation count at the zone: the number of up days ≥ 0.2% on volume above the prior day, during the 20 days after the zone formed.
  - OBV check: OBV makes a higher low while price retests the zone.
  - Pocket pivot near the zone: use it as an entry trigger, not as a level.
- The index-level distribution-day count can act as a market-regime filter. Skip new long entries when the count is 5 or more in 25 sessions (inferred from the IBD rule above).

### Gaps
- I found no primary source with exact thresholds for "high-volume reversal bars" or "gap levels with volume" on daily stock data.
- I found no published accuracy study for pocket pivots or for OBV confirmation of support.

## 4. Algorithms to detect support: pivots, ZigZag, clustering, KDE, volume-at-price, scoring, merging, round numbers, break rules

### Takeaway
A standard pipeline has five steps. (1) Find swing lows with an N-bar pivot or a ZigZag. (2) Merge nearby pivots into zones with an ATR or percentage tolerance, clustering, or KDE peaks. (3) Score each zone by touches, recency, and volume. (4) Keep the strongest zones below price. (5) Mark a zone as broken on a confirmed close below it. Published research supports two scoring ideas: more prior bounces raise the bounce probability, and the effect decays with time.

### Cited Findings
Pivot and swing detection:
- Williams fractal: a 5-bar pattern with the lowest low in the middle and two higher lows on each side. It is confirmed only after the two right-hand bars close, so it appears two bars late — [MetaTrader 5 Help: Fractals](https://www.metatrader5.com/en/terminal/help/indicators/bw_indicators/fractals); [LuxAlgo: Williams Fractal](https://www.luxalgo.com/library/concept/williams-fractal/). Implementations differ on equal lows. Strict inequality is the common default — [LuxAlgo](https://www.luxalgo.com/library/concept/williams-fractal/).
- N-bar pivot (`ta.pivotlow(low, leftBars, rightBars)` in Pine): the pivot is confirmed only after `rightBars` bars print. More right bars increase reliability and also increase lag — [LuxAlgo: Pivot High Low Points](https://www.luxalgo.com/library/indicator/9dK1FvCB-pivot-high-low-points/) (search snippet). Larger lengths give fewer, more significant pivots — [TradingView: Pivot Points High Low - JVersion](https://www.tradingview.com/script/MgBCGNDY-Pivot-Points-High-Low-JVersion/) (search snippet).
- Values in use:
  - 10 bars each side on daily data, with `argrelextrema(lows, np.less_equal, order=10)` on the Low series — [DEV: Algorithmically identifying support and resistance in Python](https://dev.to/ayratmurtazin/algorithmically-identifying-stock-price-support-and-resistance-in-python-4l5d).
  - 10 bars each side — [TradingView: Auto Support & Resistance](https://www.tradingview.com/script/KtjDlLNe-Auto-Support-Resistance/) (search snippet).
  - 5 bars each side (11-bar window) — [TradingView: S/R Pivot-Cluster Zones](https://vn.tradingview.com/script/vNUZuCIK-S-R-Pivot-Cluster-Zones/).
  - 21 bars (`bars_for_peak=21`) — [GitHub: etnfrank/support_resistance](https://github.com/etnfrank/support_resistance).
  - `find_peaks(close_smooth, distance=15, width=3, prominence=atr)` on a smoothed close, inverted for troughs — [readmedium tutorial](https://readmedium.com/how-to-calculate-support-and-resistance-levels-using-python-a-step-by-step-guide-e94a33c6cbda) (search snippet; the exact source of this line is not verified).
  - I could not verify the built-in TradingView "Pivot Points High Low" default lengths.
- ZigZag (StockCharts, primary) — [StockCharts ChartSchool: ZigZag](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/zigzag):
  - "Five (5%) is the default parameter." StockCharts can also select the percentage per security.
  - Candle and OHLC charts use highs and lows. Line charts use closes.
  - The last segment "is subject to change as new bars are added." The indicator "has no predictive power" because it uses hindsight.

Zone formation (merge, cluster, density):
- Sorted-pivot merge: sort all pivot prices. A pivot joins the current group if it is within 0.5 × ATR(14) of the previous pivot. Zone = lowest to highest pivot in the group, plus 0.25 × ATR padding on each side. Lookback = 250 bars — [TradingView: S/R Pivot-Cluster Zones](https://vn.tradingview.com/script/vNUZuCIK-S-R-Pivot-Cluster-Zones/).
- Agglomerative clustering on ZigZag pivots: parameters `peak_percent_delta` (ZigZag threshold), `merge_distance` or `merge_percent` (maximum distance for a merge), `min_bars_between_peaks`, `peaks='All'|'High'|'Low'`, `level_selector='median'|'mean'`. The README says the method is slow — [GitHub: etnfrank/support_resistance](https://github.com/etnfrank/support_resistance).
- Agglomerative clustering with average linkage. The silhouette method selects the number of levels — [TradingView: Lorentzian Key S/R Levels Detector](https://kr.tradingview.com/scripts/clustering) (search snippet).
- Average-linkage merge until a target cluster count. Strength = percentage of total pivots or raw count — [LuxAlgo: Machine Learning Key Levels (AlgoAlpha)](https://www.luxalgo.com/library/indicator/fm7TWJSE-machine-learning-key-levels) (search snippet).
- Ward-linkage clustering of raw prices with a fixed cluster count. Each cluster gives min = support, max = resistance, mean = average — [Hugging Face: IntelliStock res_sup.py](https://huggingface.co/spaces/IntelliStock/logic-center/raw/main/logic/res_sup.py) (search snippet).
- KDE over pivot prices (daily SPY, 1-year lookback) — [DEV article](https://dev.to/ayratmurtazin/algorithmically-identifying-stock-price-support-and-resistance-in-python-4l5d):
  - `gaussian_kde(all_extrema, bw_method=0.015)` over `np.linspace(min_close*0.98, max_close*1.02, 2000)`.
  - Density peaks: `argrelextrema(density, np.greater, order=20)`.
  - Rank by density. Greedy filter: keep a peak only if it is at least 0.5% of the current price from all kept levels. Keep the top 6.
  - Support = kept levels below the last close.
  - No recency weighting. The author lists it as a future extension.
- KDE with a range-scaled kernel: each pivot adds a triangular kernel with width = the range (High − Low) of the pivot candle. Rank density peaks. Apply a minimum distance in ATR multiples. Draw zones with a width in ATR multiples. The page gives no default values — [TradingView: Support & Resistance KDE](https://www.tradingview.com/script/4XYcYFbA-Support-Resistance-KDE/).
- DBSCAN: `eps = 0.1`, `min_samples` = 10% of the dataset size, applied to learned 16-dimension embeddings, not to raw prices. Level = median price of the bars in each cluster — [DeepSupp, arXiv:2507.01971](https://arxiv.org/pdf/2507.01971).

Level width, touch, bounce, and break definitions in research:
- Chung and Bellotti (2021) — [arXiv:2101.07410](https://arxiv.org/abs/2101.07410v1):
  - A support level is an interval [a, b]. Price that enters it is more likely to exit above b than below a, for a horizon of ω steps.
  - Detection: in a rolling window of length i, support = min(X_t) ± γ.
  - γ = mean |x_t − x_{t−1}| over the full series. This γ gives p(bounce) = 0.5 on random-walk simulations. A higher γ inflates p(bounce). A lower γ deflates it.
  - Bounce: price enters through the upper boundary and exits through the upper boundary without going below the lower boundary. Penetration: price enters through the upper boundary and exits through the lower boundary.
  - Bounce count S_b = floor(crosses of the upper boundary / 2), because one cross is only an entry.
  - The level freezes while price is inside it, so that a new window minimum does not move it.
- Garzarelli et al. (2014): the stripe half-width δ is the mean absolute price increment at the sampling scale τ. A bounce is "a future price entering in a stripe centered on the support/resistance and exiting from the stripe without crossing it." A cross below the stripe breaks the level — [Garzarelli et al., Sci. Rep. 4:4487 (arXiv:1110.5197)](https://ar5iv.arxiv.org/html/1110.5197).
- Osler (2000): a "hit" is price within 0.01% of the level (0.00% and 0.02% also tested). A "bounce" is price on the correct side of the level 15 minutes later (30 minutes also tested) — [Osler, FRBNY Economic Policy Review, 2000](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf).

Strength, recency, and decay evidence:
- More prior bounces predict a higher bounce probability. The bounce probability decreases over time — [Chung and Bellotti, arXiv:2101.07410](https://arxiv.org/abs/2101.07410v1).
- Decay numbers (EURUSD, 1-minute data): a level with 1 prior bounce decays to p = 0.5 at about a 350-minute window. A level with 4 prior bounces decays to 0.5 at about a 900-minute window — [arXiv:2101.07410](https://arxiv.org/pdf/2101.07410).
- BRENT: a level with only 1 prior bounce decays to 0.5 within 300 minutes, and then falls below 0.5. Thus one prior bounce can predict a penetration. The authors link this partly to a bear market in late 2018 — [arXiv:2101.07410](https://arxiv.org/pdf/2101.07410).
- LLOY (a stock): the memory effect is more persistent. Most bounce probabilities do not decay to 0.5 — [arXiv:2101.07410](https://arxiv.org/pdf/2101.07410).
- Published FX levels kept predictive power for at least five business days — [Osler 2000](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf).
- Vendor "strength" ratings (1, 2, 3) had "no consistent" relation with bounce frequency — [Osler 2000](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf).
- Touch metrics in a community script: `piv` = count of separate swing pivots in the zone. `touches` = count of bars in the lookback whose range traded into the zone — [TradingView: S/R Pivot-Cluster Zones](https://vn.tradingview.com/script/vNUZuCIK-S-R-Pivot-Cluster-Zones/).

Round numbers:
- More than 70% of published FX support and resistance levels end in 0. 96% end in 0 or 5 — [Osler 2000](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf).
- In about 9,700 stop-loss and take-profit orders at a dealing bank, take-profit orders cluster strongly at round numbers. Stop-loss orders cluster strongly just beyond round numbers — [Osler, FRBNY Staff Report 125](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.html) (search snippet); [Osler 2003, Journal of Finance](https://ideas.repec.org/a/bla/jfinan/v58y2003i5p1791-1819.html).
- Take-profit orders tend to reverse trends. Stop-loss orders tend to propagate trends and can cause price cascades — [Osler, FRBNY Staff Report 150](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.html) (search snippet).

Break rules:
- Daily stocks: the traditional convention is a penetration of about 3% beyond the level, attributed to the Edwards and Magee era. One close beyond the level is the minimum in most rule sets. Two consecutive closes, or a close on a higher timeframe, is stricter — [LuxAlgo: Breakout Confirmation](https://www.luxalgo.com/library/concept/breakout-confirmation.md) (secondary; I did not verify the 3% figure in Edwards and Magee).
- A daily close beyond a zone suggests that the zone is breaking. A broken zone often changes role — [TradingView: S/R Pivot-Cluster Zones](https://vn.tradingview.com/script/vNUZuCIK-S-R-Pivot-Cluster-Zones/).

### Inferences
Reference pipeline for daily US stock data (all parameter values inferred unless the line cites a source above):
1. Data: 2–3 years of split- and dividend-adjusted daily OHLCV. Also build weekly bars from the same data.
2. ATR: ATR(14) on daily bars. Express all tolerances as ATR multiples, so that one setting works across price levels and volatilities.
3. Pivots (two scales):
   - Minor: N = 5 bars each side on daily bars (source value: S/R Pivot-Cluster Zones).
   - Major: N = 10 bars each side on daily bars (source value: DEV article, Auto S/R), or N = 3–5 on weekly bars.
   - Optional: a ZigZag filter with a threshold of max(5%, 2 × ATR%) (5% = StockCharts default; the ATR term is inferred).
   - Use the Low series for swing lows. Keep pivot bar index, price, and bar volume.
4. Volume-at-price nodes: build a fixed-range profile over 6–12 months with the Section 1 method. Add the POC, VAL, and HVN peaks as candidate levels with source tag "volume".
5. AVWAP lines: compute the anchor set from Section 2. Use each AVWAP's current value as a dynamic candidate level with source tag "avwap".
6. Merge into zones: sort the candidates. Merge a candidate into the current group if it is within 0.5 × ATR(14) (source value) or 1–1.5% of price. Zone = [min, max] of the group ± 0.25 × ATR (source value). Cap the zone width at about 1.5 × ATR. Split wider groups with KDE peaks or agglomerative clustering (average linkage, distance threshold = 0.5 × ATR).
7. Score each zone (inferred formula; the weights need a backtest):
   - `touches`: count of separate pivot lows inside the zone. Weight more prior bounces higher (Chung and Bellotti evidence).
   - `recency`: Σ exp(−age_days / H) over the touches, with half-life H ≈ 60–120 trading days (decay evidence; the value is inferred).
   - `volume`: Σ vol_ratio at touch bars, plus the profile volume inside the zone as a share of total volume.
   - `confluence`: +1 for each independent source in the zone (pivot cluster, HVN or POC, AVWAP, round number, gap level).
   - `role_flip`: + if the zone was resistance before and price broke above it.
   - `round_number`: + if a whole-dollar or 5/10/50/100 level is inside the zone. Weight it as a tie-breaker, not as a primary signal.
   - Penalize zones with only one prior touch in a downtrend (BRENT result).
8. Select: keep the 1–3 highest-scoring zones within 0–3 × ATR below the last close for entry planning. Keep deeper zones for stop and target logic.
9. Break and invalidation:
   - Broken if one daily close is below the zone low − 0.5 × ATR, or two consecutive closes are below the zone low. A 3% penetration rule is a stricter alternative.
   - An intraday undercut that closes back inside or above the zone is not a break. Record it as a "reclaim" event, which can be an entry trigger (Section 6).
   - After a break, keep the zone as a candidate resistance level (role flip).
10. Avoid look-ahead: a pivot exists only after its right-side bars close. A ZigZag last leg is provisional. Backtests must use only confirmed pivots at each date.

### Gaps
- I found no peer-reviewed study that tests these detectors on daily US stock bars. The Chung and Bellotti, Garzarelli, and Osler results use intraday FX, Brent, or LSE stocks.
- I found no source that gives an evidence-based recency half-life for daily bars.
- I found no source that tests round-number support on US stocks. The Osler evidence is from FX orders.

## 5. Open-source implementations, parameters, and published evaluations

### Takeaway
Open-source tools exist for each step: pivots, ZigZag, clustering, KDE, and volume profile. Most tools are community scripts with few documented defaults. Published evaluation is thin. The only multi-method benchmark on S&P 500 stocks (DeepSupp) is an unrefereed preprint with quality problems. In that benchmark, simple local-minima detection had the best bounce accuracy.

### Cited Findings
Implementations:
- `trendln` (Python) — [PyPI: trendln](https://pypi.org/project/trendln/):
  - `calc_support_resistance` returns local extrema, averages, and trend lines.
  - Extremum methods: `METHOD_NAIVE`, `METHOD_NAIVECONSEC`, `METHOD_NUMDIFF` (default).
  - Line methods: `METHOD_NCUBED`, `METHOD_NSQUREDLOGN` (default), `METHOD_HOUGHPOINTS`, `METHOD_HOUGHLINES`, `METHOD_PROBHOUGH`.
  - Defaults: `window=125`, `errpct=0.005`, `accuracy=2`, `hough_scale=0.01`, `hough_prob_iter=10`, `sortError=False`.
  - Lines are sorted by slope standard error, or by the area on the wrong side of the line if `sortError=True`.
  - Note: `trendln` fits sloped trend lines. A horizontal-zone detector needs a different method.
- `etnfrank/support_resistance` (Python): `ZigZagClusterLevels` and `RawPriceClusterLevels` with scikit-learn `AgglomerativeClustering`. `RawPriceClusterLevels` defaults: `bars_for_peak=21`, `level_selector='median'`, `use_maximums=True`. A `TouchScorer` scores levels on touches, cuts, and nearby pivots. Its parameters are only in the source code — [GitHub: etnfrank/support_resistance](https://github.com/etnfrank/support_resistance).
- DEV article code (Python, daily SPY): `WINDOW=10`, `KDE_BANDWIDTH=0.015`, `TOP_N_LEVELS=6`, `MIN_LEVEL_SEPARATION=0.005`, `PERIOD="1y"`, `INTERVAL="1d"` — [DEV](https://dev.to/ayratmurtazin/algorithmically-identifying-stock-price-support-and-resistance-in-python-4l5d).
- `volprofile` and `py-market-profile` for volume-at-price from OHLCV — [PyPI: volprofile](https://pypi.org/project/volprofile/); [GitHub: py-market-profile](https://github.com/jec324/py-market-profile).
- TradingView community scripts with documented logic:
  - S/R Pivot-Cluster Zones: pivots 5/5, lookback 250, ATR(14), merge 0.5 × ATR, padding 0.25 × ATR — [TradingView](https://vn.tradingview.com/script/vNUZuCIK-S-R-Pivot-Cluster-Zones/).
  - Support & Resistance KDE: range-width triangular kernel on pivots, ATR distance filter — [TradingView](https://www.tradingview.com/script/4XYcYFbA-Support-Resistance-KDE/).
  - Auto Support & Resistance: pivots of 10 bars each side, then clustering — [TradingView](https://www.tradingview.com/script/KtjDlLNe-Auto-Support-Resistance/) (search snippet).
- TradingView built-ins: the volume profile family is documented in Section 1. I could not verify the built-in defaults for "Pivot Points High Low" or "Auto Fib Retracement."

Published evaluations:
- DeepSupp benchmark (S&P 500 tickers, 2 years of price and volume data) — [arXiv:2507.01971](https://arxiv.org/pdf/2507.01971):
  - Metrics: Support Accuracy = how often price bounces off the level with at least 1% recovery. Price Proximity = closeness to the 5th–35th price percentiles. Volume Confirmation, Market Regime Sensitivity, Support Hold Duration, False Breakout Rate (recovery after a break within 3%).
  - Weights in the overall score: Support Accuracy 25%, Price Proximity 20%, Volume Confirmation 20%, Regime 15%, Duration 15%, False Breakout 5%.
  - Support Accuracy: Local Minima 0.603, Fractal 0.583, Fibonacci 0.570, DeepSupp 0.483, HMM 0.408, Moving Average 0.311, Quantile Regression 0.197.
  - Overall score: DeepSupp 0.554 ± 0.039, HMM 0.550 ± 0.044, Local Minima 0.507 ± 0.048, Fractal 0.478 ± 0.049, Fibonacci 0.449 ± 0.044, Moving Average 0.385 ± 0.081, Quantile Regression 0.336 ± 0.147.
  - The moving-average method made tightly packed, redundant levels (seven levels between about $135 and $143 in one chart).
- Osler (2000), published FX levels from six firms, January 1996 to March 1998, versus 10,000 sets of arbitrary levels — [FRBNY EPR](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf):
  - Bounce frequency: 60.8% at published levels versus 56.2% at arbitrary levels.
  - Published levels beat arbitrary levels in all 16 firm-currency pairs. The result is significant at 5% in all but 3 pairs.
  - Average edge: +4.2 percentage points (mark), +5.6 (yen), +4.0 (pound). Best case: +9.2 points (Firm 1, yen).
- Garzarelli et al. (2014), 9 LSE stocks, tick data, 2002 (251 trading days) — [ar5iv: arXiv:1110.5197](https://ar5iv.arxiv.org/html/1110.5197):
  - Bounce probabilities are "well above 0.5" and rise with the number of prior bounces. Shuffled returns stay near 0.5.
  - χ² test of dependence on prior bounces (b_prev = 1–4): p < 0.0001 for supports and resistances at 45 s, 60 s, and 90 s. At 180 s: p = 0.077 (resistances) and 0.318 (supports), not significant.
  - Bayesian estimator: E[p(b|b_prev)] = (n + 1) / (N + 2).
- Chung and Bellotti (2021), 1-minute data, 2018: EURUSD (372,607 rows), LLOY (127,606), BRENT (307,678) — [arXiv:2101.07410](https://arxiv.org/pdf/2101.07410). The bounce probability rises with prior bounces, and it is higher than in shuffled-return series. Results for a 240-minute window are similar to a 60-minute window, but with lower probabilities.

### Inferences
- The DeepSupp result suggests that simple local-minima or fractal pivots are a strong baseline for bounce accuracy. A complex model is not necessary for a first version.
- DeepSupp quality concerns (my assessment): it is an unrefereed preprint. It does not give baseline parameters. Its table column "Breakout Recovery" does not match the text metric "False Breakout Rate." Reference [11], which the text cites for HMMs in finance, is a cancer-biology paper. Treat its numbers as weak evidence.
- Research evidence supports two design choices: count prior bounces, and decay old touches. The evidence is intraday and non-US. An engineer must validate both on daily US data.
- Evaluation design for our detector (inferred): walk forward on daily data. At each date, detect zones with confirmed pivots only. Record each first re-entry into a zone. Label a bounce if price closes ≥ 1 × ATR (or ≥ 1%, the DeepSupp threshold) above the zone top before a close below the zone low − 0.5 × ATR, within 20 bars. Compare with random levels at the same distance from price (the Osler method) and with shuffled-return series (the Garzarelli and Chung method).

### Gaps
- I found no peer-reviewed benchmark of S/R detectors on daily US stock data.
- Most TradingView scripts do not publish default values on their pages. The defaults are only in the Pine source.
- I did not verify the TradingView built-in "Pivot Points High Low" and "Auto Fib Retracement" defaults.

## 6. Combining a support zone with a trigger and with position sizing

### Takeaway
Practitioners do not buy a support zone by itself. They wait for evidence that buyers defend the zone: a bounce or reclaim of the level, a higher low, or a volume signal. The stop goes below the zone or below the most recent relevant higher low. Position size comes from the distance between entry and stop, with a fixed fraction of equity at risk.

### Cited Findings
- Shannon: buy a higher high above a rising AVWAP. Put the stop below "the most recent and relevant higher low." Do not use a fixed 4%, 7%, or 8% stop — [Yahoo Finance video](https://uk.finance.yahoo.com/video/chart-anchored-vwap-multiple-time-140029041.html) (search-indexed transcript snippet).
- Shannon: after an event gap, buy only on a bounce off the gap AVWAP, with a stop just below it — [Alphatrends: PLTR, AMD & MP](https://alphatrends.net/archives/palantir-amd-and-mp-trade-setups-risk-zones-for-the-week-ahead/) (search snippet).
- Shannon: do not chase a gap. Enter on a cross back above VWAP or on a break of the morning high. Use a stop just below the nearby round level (example: "just below 5.00") — [Alphatrends: Chase the Gap, or Wait for VWAP?](https://alphatrends.net/archives/chase-the-gap-or-wait-for-vwap/).
- Shannon: wait for a pullback and a higher low before you join a move. Put the stop under last week's low or the prior pivot low — [alphatrends.net search results](https://alphatrends.net/archives/stocks-that-look-ready-and-those-you-should-avoid-brians-weekly-breakdown/) (search snippet; exact post not verified).
- Pocket pivot as a volume trigger near the 10-day MA — [LuxAlgo: Pocket Pivot](https://www.luxalgo.com/library/concept/pocket-pivot/).
- OBV confirms a breakout or a downside break. A bullish OBV divergence can show a possible reversal up — [StockCharts: OBV](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/on-balance-volume-obv).
- Stop placement evidence: stop-loss orders cluster just beyond round numbers, and they propagate trends — [Osler, FRBNY SR125](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.html); [Osler, FRBNY SR150](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.html) (search snippets).
- Zone padding in a community script: 0.25 × ATR on each side of the pivot cluster — [TradingView: S/R Pivot-Cluster Zones](https://vn.tradingview.com/script/vNUZuCIK-S-R-Pivot-Cluster-Zones/).
- Secondary, unverified: a stop 0.2–0.4 ATR beyond the failure wick. Trail with the last higher low — [forex.in.rs](https://www.forex.in.rs/anchored-vwap-basics) (search snippet).
- R-multiple sizing (Van Tharp concept, secondary sources):
  - R = |E − S₀| per share. Position size Q = (A × f) / R, where A = account value and f = risk fraction — [LuxAlgo: R-multiple Framework](https://www.luxalgo.com/library/concept/r-multiple-framework.md).
  - Example: a $10,000 account at 1% risk has $100 of initial risk per trade — [Prof-FX: R and R-multiples](https://www.prof-fx.com/2024/08/management-risk-r-and-r-multiples.html).
  - R-multiple = trade P&L / initial risk. A stop-out at the initial stop = −1R. R stays fixed at the original stop, even if the stop trails later — [LuxAlgo](https://www.luxalgo.com/library/concept/r-multiple-framework.md); [TraderLion: R and R-Multiples](https://www.traderlion.com/risk-management/r-and-r-multiples/).
  - Expectancy = win rate × average win (R) − loss rate × average loss (R) — [LuxAlgo](https://www.luxalgo.com/library/concept/r-multiple-framework.md).

### Inferences
Entry rule set for a daily detector (all thresholds inferred; they need a backtest):
- Setup: the last close is within 0–1.5 × ATR(14) above the top of a high-score support zone. The stock is in an uptrend (close > rising 50-day MA, or higher highs above a rising AVWAP).
- Trigger options (one is necessary):
  1. Bounce candle: the bar's low trades into the zone. The close is above the zone top, and the close is in the upper 40% of the bar range (hammer or bullish engulfing type).
  2. Reclaim: one close below the zone low, then a close back above the zone top within 1–3 bars. This is a failed breakdown, and it traps shorts.
  3. Higher-low confirmation: a new 3-bar pivot low forms inside or above the zone. Then price closes above the high of the pivot bar (Shannon-style higher low and higher high).
  4. AVWAP hold: the low touches a key AVWAP that sits inside the zone, and the close is above it.
  5. Volume confirmation (optional filter): `vol_ratio` ≥ 1.5 on the trigger bar, or a pocket pivot within 3 bars, or an OBV higher low.
  6. Oscillator (optional filter): RSI(14) < 35–40 at the touch, or a bullish RSI divergence. No source above supports a specific value.
- Stop: `stop = min(zone_low, trigger_bar_low) − max(0.25 × ATR(14), 0.5% of price)`. If a round number (whole dollar, or a 5, 10, 50 multiple) sits just below the zone, put the stop below the round number plus the buffer. Stop orders cluster there (Osler).
- Skip the trade if `(entry − stop) > 2 × ATR(14)`. Wide zones give poor R.
- Size: `shares = floor((equity × 0.5%–1%) / (entry − stop))`. Cap the position at a maximum percentage of equity and of average daily dollar volume.
- Targets: first target = the nearest resistance zone, overhead HVN, or overhead AVWAP. Take the trade only if that target is ≥ 2R away. Take partial profit at 2R. Trail the rest below each new higher low (Shannon) or at the zone-break rule.
- Invalidation before entry: cancel the setup if the zone breaks under the Section 4 rule before a trigger occurs.

### Gaps
- I found no backtested evidence for a specific trigger at a support zone on daily US stocks (candle type, reclaim, or oscillator level).
- I found no primary source for an oversold-oscillator threshold combined with support.
- I did not access Shannon's books. His exact multi-timeframe entry and stop rules are not confirmed here.
