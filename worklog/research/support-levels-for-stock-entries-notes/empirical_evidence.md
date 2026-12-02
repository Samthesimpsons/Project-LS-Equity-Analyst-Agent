# Empirical Evidence on Support Levels and Related Entry Tools

Scope note: These notes collect academic and quantitative evidence on support/resistance (S/R) and related entry tools. Each finding gives market, sample period, and effect size where the source states them. Each finding also states whether the result survives costs and out-of-sample tests. "FX" flags results from currency markets. Such results may not transfer to single stocks.

## 1. Direct evidence on support/resistance levels

### Takeaway
Prices bounce at S/R levels more often than at random levels, but the edge is small: about 4–5 percentage points in FX (Osler 2000). It is strongest at intraday horizons and decays within hours to days. No study in this set shows a net-of-cost profit from S/R bounces in single stocks. The authors of the main equity study say costs and execution delays usually remove the edge.

### Cited Findings
**Osler (2000), FRBNY Economic Policy Review, "Support for Resistance" (FX)**
- Data: daily S/R levels from six firms (commercial banks, investment banks, real-time information services), January 1996 to March 1998. Markets: intraday dollar-mark, dollar-yen, and dollar-pound quotes. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Method: a "hit" is a quote within 0.01% of a level. A "bounce" is a hit where the rate does not cross the level in the next 15 minutes. The test compares published levels with 10,000 sets of random ("artificial") levels in a bootstrap. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Effect size: rates bounced off published levels 60.8% of the time. They bounced off artificial levels 56.2% of the time. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- By currency, the published-level advantage was 4.2 points (mark), 5.6 points (yen), and 4.0 points (pound). The best firm-currency pair beat random levels by 9.2 points. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- All 16 firm-currency pairs beat random levels. 13 of 16 were significant at 5%. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Decay: five business days after publication, published levels still beat random levels in all 16 cases. Only 9 of 16 were significant. Bounce rates were 1.7 points lower than on publication day. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Regime dependence: in the low-volatility first half of the sample, results were significant in all but one case. In the second half, at normal volatility, significance was lost in half the cases. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Firm "strength" ratings (1–3) had no useful link to bounce rates. All but two differences were negative, and the three significant ones were negative. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Levels that two or more firms agreed on did not bounce significantly more often than single-firm levels. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- The paper measures bounce frequency, not trading profit. — [Osler 2000 abstract page](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html)

**Osler (2003), Journal of Finance 58(5), "Currency Orders and Exchange Rate Dynamics" (FX)**
- Take-profit orders cluster strongly at round numbers. Stop-loss orders cluster just beyond round numbers. The paper uses this to explain reversals at S/R and faster trends after a level breaks. — [IDEAS](https://ideas.repec.org/a/bla/jfinan/v58y2003i5p1791-1819.html); [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:58:y:2003:i:5:p:1791-1819)
- Data (working-paper version): about 9,700 orders at a large dealing bank, September 1999 to April 2000, in dollar-yen, dollar-pound, and euro-dollar. — [FRBNY Staff Report 125](https://fraser.stlouisfed.org/files/docs/publications/frbnysr/frbny_sr125.pdf). A later Brandeis paper describes the dataset as running to September 2002. The discrepancy is unresolved. — [Brandeis WP04](https://www.brandeis.edu/economics/RePEc/brd/doc/Brandeis_WP04.pdf)
- Follow-up: executed stop-loss sell orders sit just below round numbers. Stop-loss buy orders sit just above. Take-profit orders cluster more tightly at the exact round number. — [FRBNY Staff Report 150](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.html)

**Garzarelli, Cristelli, Pompa, Zaccaria & Pietronero (2014), Scientific Reports, "Memory effects in stock price dynamics" (equities)**
- Data: tick-by-tick prices of 9 London Stock Exchange stocks in 2002 (251 trading days). Prices are sampled at 45, 60, 90, and 180 seconds. — [arXiv PDF](https://arxiv.org/pdf/1110.5197); [published version DOI](https://www.nature.com/articles/srep04487)
- Result: the conditional bounce probability p(b|b_prev) is "well above 0.5" for real prices. It is "nearly 0.5" for shuffled-return series. In the figures, the plotted values stay below about 0.65. — [arXiv PDF](https://arxiv.org/pdf/1110.5197)
- Bounce probability rises with the number of previous bounces at 45, 60, and 90 seconds (chi-square test). It does not rise at 180 seconds. — [arXiv PDF](https://arxiv.org/pdf/1110.5197)
- Anti-persistence (average Hurst exponent below 0.5) does not explain the effect. A fractional random walk with matching H gives p(b|b_prev) close to 0.5 and flat. — [arXiv PDF](https://arxiv.org/pdf/1110.5197)
- Authors' caveat: "when transaction costs and frictions (i.e. the delay between order submissions and executions) are taken into account, these minor arbitrage opportunities are usually no more profitable." — [arXiv PDF](https://arxiv.org/pdf/1110.5197)

**Chung & Bellotti (2021), arXiv 2101.07410, "Evidence and Behaviour of Support and Resistance Levels in Financial Time Series"**
- Data: one-minute prices in 2018 for EURUSD (FX), Lloyds Banking Group (LLOY, LSE equity), and Brent crude. — [arXiv PDF](https://arxiv.org/pdf/2101.07410v1)
- Result: levels with more previous bounces bounce again more often. Bounce probability is higher than in shuffled-return series. AR(1) processes do not explain the levels. — [arXiv abstract](https://arxiv.org/abs/2101.07410v1)
- Decay (EURUSD): levels with 1 previous bounce decay to 0.5 bounce probability at about a 350-minute window. Levels with 4 previous bounces decay at about 900 minutes. — [arXiv PDF](https://arxiv.org/pdf/2101.07410v1)
- Decay (LLOY): most bounce probabilities do not decay to 0.5. Levels with 1 previous bounce decay quickly to 0.5 within about 300 minutes, and then go below 0.5. The authors relate this partly to the 2018 bear market in LLOY. — [arXiv PDF](https://arxiv.org/pdf/2101.07410v1)
- The charts show 68% confidence bands (one standard deviation) because some standard deviations are large. — [arXiv PDF](https://arxiv.org/pdf/2101.07410v1)
- The paper reports no trading P&L or transaction-cost test. — [arXiv abstract](https://arxiv.org/abs/2101.07410v1)

**Sullivan, Timmermann & White (1999): one S/R rule in a large rule universe (DJIA)**
- In a universe of 7,846 rules, the best rule for 1897–1914 by mean return was "5-day support & resistance, 0.005 band, 5-day holding period." It earned 16.48% a year, with White's Reality Check p = 0.000. — [STW 1999 PDF, Tables I and III](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- The S/R rule was not the best rule in any later subperiod (1915–1938, 1939–1962, 1962–1986) or out of sample. — [STW 1999 PDF, Table I](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)

**2015–2026 work**
- Chan et al. (2022, MDPI Mathematics): S/R features added to machine-learning trading models raised aggregate profitability by 65% across eight currency pairs (FX). — [IDEAS](https://ideas.repec.org/a/gam/jmathe/v10y2022i20p3888-d947666.html)
- DeepSupp (2025, arXiv): a deep-learning method that detects support levels with DBSCAN clustering. It is a detection method, not a test of returns. — [arXiv 2507.01971](https://www.arxiv.org/abs/2507.01971)
- An essay on TradingView (authorship and review status unclear) tests 158,391 configurations on 22 instruments, daily data, 2010–2024. The instruments include SPY, QQQ, IWM, and DIA. It reports support bounce rates near 28% and resistance near 23%. It concludes the levels do not predict reversals better than chance. This source is not peer-reviewed. — [TradingView essay](https://www.tradingview.com/chart/NQ1!/E9llteXp-Support-and-Resistance-in-Financial-Markets/)

### Inferences
- The baseline is not 50%. In Osler's data, random levels bounced 56.2% of the time. A backtest must compare S/R bounces to random levels drawn from the same volatility range. A comparison with 50% is not sufficient.
- The edge is a few percentage points of hit rate. It is concentrated at minute-to-hour horizons. Its sign can change in a trending stock (LLOY, 2018). A daily-bar swing system for single stocks cannot assume it gets this edge.
- More previous touches give a higher bounce probability in two independent datasets (LSE 2002, multi-asset 2018). This is the most consistent micro-level finding. It decays with time since the last touch.
- Subjective "strength" labels and consensus between analysts added nothing in Osler's FX test. An engineer should not weight levels by analyst conviction.
- Definitions drive results. Different "bounce" definitions give bounce rates of about 25% (TradingView essay) or about 60% (Osler). A system must fix one operational definition before it tests anything.

### Gaps
- I found no peer-reviewed 2015–2026 study of daily-horizon S/R bounce probabilities in a broad cross-section of US single stocks.
- No source in this set measures net-of-cost P&L for an S/R bounce entry rule in single stocks.
- Garzarelli et al. give p(b|b_prev) only as plots. I did not extract exact point estimates.

## 2. Trading-range-break and moving-average rules (BLL 1992, STW 1999, later out-of-sample work)

### Takeaway
Trading-range-break (TRB) and moving-average (MA) rules on the DJIA beat cash in 1897–1986, even after a data-snooping correction. They failed out of sample after 1986 and on S&P 500 futures. Low transaction costs remove the edge. Index-level MA signals keep some value for market timing, mainly in recessions.

### Cited Findings
- Brock, Lakonishok & LeBaron (1992, JF): 26 MA and TRB rules on the DJIA, 1897–1986. Buy signals give higher returns than sell signals. Returns after sell signals are negative. These returns do not fit the random walk, AR(1), or GARCH-M null models. — [IDEAS](https://ideas.repec.org/a/bla/jfinan/v47y1992i5p1731-64.html); [Santa Fe Institute working paper](https://www.santafe.edu/research/results/working-papers/simple-technical-trading-rules-and-the-stochastic-)
- In BLL, the TRB rule buys when price breaks above resistance (a local maximum). It sells when price breaks below support (a local minimum). Returns after buy signals are less volatile than returns after sell signals. — [IDEAS](https://ideas.repec.org/a/bla/jfinan/v47y1992i5p1731-64.html)
- STW (1999, JF): 7,846 rules (MA, filter, S/R, channel breakout, on-balance volume) on the DJIA. White's Reality Check corrects for data snooping. Some rules beat the benchmark in 1897–1986 after this correction. — [STW 1999 PDF](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- STW in-sample: the best rule over 1897–1996 earned 17.17% a year from 6,310 trades (63.1 a year). The break-even cost is 0.27% per trade. — [STW 1999 PDF](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- STW out of sample, DJIA 1987–1996: the best full-universe rule earned 14.41% a year. Its Reality Check p-value is 0.341, while its nominal p-value is 0.004. — [STW 1999 PDF, Table III](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- STW out of sample, S&P 500 futures 1984–1996: the best rule earned 9.43% a year. Its Reality Check p-value is 0.908, while its nominal p-value is 0.042. The best of BLL's original 26 rules earned 4.25% (p = 0.421). — [STW 1999 PDF, Table III](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- STW conclusion: "there is scant evidence that technical trading rules were of any economic value during the period 1987–1996." They suggest cheaper computing, lower costs, and more liquidity removed the patterns. — [STW 1999 PDF](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- Bajgrowicz & Scaillet (2012, JFE): DJIA 1897–2011, with a false-discovery-rate correction. Persistence tests show an investor could not select the future best rules in advance. Low transaction costs remove even in-sample performance. — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:106:y:2012:i:3:p:473-491); [paper PDF](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Bajgrowicz_Scaillet.pdf)
- Park & Irwin (2007, Journal of Economic Surveys): of 95 modern studies, 56 are positive, 20 negative, and 19 mixed. Early studies found profits in FX and futures, but not in stocks. Modern studies find profits in speculative markets "at least until the early 1990s." The authors flag data snooping, ex post rule selection, and weak risk and cost estimates. — [IDEAS](https://ideas.repec.org/a/bla/jecsur/v21y2007i4p786-826.html)
- Neely, Rapach, Tu & Zhou (2014, Management Science): MA, momentum, and volume indicators forecast the US equity risk premium in and out of sample. They match or beat macroeconomic variables. — [EconPapers](https://econpapers.repec.org/RePEc:inm:ormnsc:v:60:y:2014:i:7:p:1772-1791)
- The working-paper version uses monthly data for 1960–2008. Gains concentrate in recessions, where MA rules detect the drop in the equity premium early. — [FRB St. Louis WP 2010-008](https://fraser.stlouisfed.org/docs/publications/frbsl_wp/2010-008.pdf)
- Han, Yang & Zhou (2013, JFQA): an MA timing rule (10-day in the main tests) on volatility-decile portfolios gives large CAPM and Fama-French alphas in high-volatility portfolios. The alphas are larger than momentum profits. — [EconPapers](https://econpapers.repec.org/RePEc:cup:jfinqa:v:48:y:2013:i:05:p:1433-1461_00); [CFA digest](https://rpc.cfainstitute.org/research/cfa-digest/2014/08/a-new-anomaly-the-cross-sectional-profitability-of-technical-analysis-digest-summary)
- Han, Yang & Zhou's US sample is listed as 1965–2009. — [EconBiz record](https://www.econbiz.de/Record/a-new-anomaly-the-cross-sectional-profitability-of-technical-analysis-han-yufeng/10011120652)
- Decay after publication: McLean & Pontiff studied 97 return predictors. Portfolio returns are 26% lower out of sample and 58% lower after publication (working-paper figures). — [McLean & Pontiff working paper](https://ivey.uwo.ca/media/3775549/pontiff.pdf)
- Average monthly returns in McLean & Pontiff are 0.582% in sample, 0.402% out of sample before publication, and 0.264% after publication. — [CFA digest](https://rpc.cfainstitute.org/research/cfa-digest/2016/06/does-academic-research-destroy-stock-return-predictability-digest-summary)
- Chinese indices (Shanghai, Shenzhen): the best MA/TRB rule beats buy-and-hold before costs. Costs eliminate the profit completely. — [arXiv 1504.04254](https://arxiv.org/pdf/1504.04254)

### Inferences
- A TRB rule is the mirror image of a support-bounce rule. TRB sells when support breaks, and buys when resistance breaks. The historical DJIA evidence favors acting on the break, not fading it. That evidence is mostly pre-1987.
- The nominal-versus-adjusted p-value gap (0.004 versus 0.341) shows the size of data-snooping bias. A system that searches many level definitions, lookbacks, and bands must use a Reality Check, SPA, or FDR correction. It must also hold out data.
- STW's break-even cost of 0.27% per trade is close to round-trip costs for many small-cap single stocks. High-turnover S/R rules need a cost model before any claim of an edge.
- The surviving evidence for MA rules is at index or portfolio level with monthly horizons (Neely et al.) or on high-volatility portfolios (Han et al.). It is not evidence for single-stock pullback entries.

### Gaps
- I could not access BLL's full tables, so these notes give no BLL point estimates (for example, buy-day versus sell-day mean returns).
- I did not confirm whether Han, Yang & Zhou's alphas survive realistic costs for the high-volatility decile.
- The 26% and 58% McLean & Pontiff figures come from a working-paper version. I did not check the exact wording in the published JF article.

## 3. Pattern recognition (Lo-Mamaysky-Wang, Bulkowski, Savin-Weller-Zvingelis)

### Takeaway
Algorithmic chart patterns change the distribution of later returns in US stocks. The effect is clearer on Nasdaq than on NYSE/AMEX. Double bottoms were not significant on NYSE/AMEX. Head-and-shoulders adds risk-adjusted value only as an overlay, not as a stand-alone strategy. Bulkowski's statistics are descriptive practitioner data without risk adjustment, costs, or an out-of-sample test.

### Cited Findings
- Lo, Mamaysky & Wang (2000, JF; NBER w7613): a kernel-regression algorithm detects 10 patterns in NYSE/AMEX and Nasdaq daily stock returns, 1962–1996. The study compares conditional and unconditional return distributions with goodness-of-fit and Kolmogorov-Smirnov tests. — [NBER w7613](https://www.nber.org/papers/w7613); [NBER PDF](https://www.nber.org/system/files/working_papers/w7613/w7613.pdf)
- On NYSE/AMEX, conditional returns differ significantly for 7 of 10 patterns. They do not differ for broadening bottoms (p = 5.1%), triangle tops (p = 21.2%), and double bottoms (p = 16.6%). — [NBER PDF](https://www.nber.org/system/files/working_papers/w7613/w7613.pdf)
- On Nasdaq, all 10 patterns are significant, with Q statistics from 34.12 to 92.09. NYSE/AMEX statistics range from 12.03 to 50.97. — [NBER PDF](https://www.nber.org/system/files/working_papers/w7613/w7613.pdf)
- LMW state that "informativeness does not guarantee a profitable trading strategy." Their test is distributional and is not a profit test. — [NBER PDF](https://www.nber.org/system/files/working_papers/w7613/w7613.pdf)
- Savin, Weller & Zvingelis (2007, Journal of Financial Econometrics): the LMW algorithm with filters, on S&P 500 and Russell 2000 stocks, 1990–1999. Risk-adjusted excess returns to a head-and-shoulders strategy are 5–7% a year. The strategy works partly because it identifies negative-momentum stocks. — [EconPapers](https://econpapers.repec.org/RePEc:oup:jfinec:v:5:y::i:2:p:243-265); [working paper, Oct 2006](https://www.biz.uiowa.edu/faculty/gsavin/papers/HSrevision_paw_10%2019%2006.pdf)
- SWZ find little or no support for stand-alone profitability. Combined with the market portfolio, the pattern raises excess return at fixed risk. — [EconPapers](https://econpapers.repec.org/RePEc:oup:jfinec:v:5:y::i:2:p:243-265)
- SWZ test Bulkowski-based filters. For Russell 2000 stocks, the filters cut detected patterns by 30% (6,406 to 4,452). They have no effect on excess returns. — [SWZ working paper](https://www.biz.uiowa.edu/faculty/gsavin/papers/HSrevision_paw_10%2019%2006.pdf)
- Bulkowski (practitioner, not peer-reviewed): the confirmation-failure rate for double bottoms is 44% in bull markets and 50% across all markets. — [ThePatternSite, Confirmation](https://www.thepatternsite.com/Confirmation.html)
- Bulkowski's ugly-double-bottom page compares against a set of 1,452 double bottoms from 7/1991 to 11/2004. It reports a 33.7% average rise. The page wording is not clear about which set this figure describes. — [ThePatternSite, Ugly Double Bottom](https://www.thepatternsite.com/udb.html)

### Inferences
- The double bottom is the classic "support held twice" pattern. It had no significant distributional effect on NYSE/AMEX stocks in LMW. An engineer should treat double-bottom entries as unproven for large-cap stocks.
- SWZ show that pattern returns can be a proxy for momentum. A pattern signal must be tested for alpha after controls for momentum and other factors.
- Bulkowski's averages lack a benchmark, a cost model, and risk adjustment. Use them as frequency descriptions, not as expected returns.

### Gaps
- I did not verify Bulkowski's exact rise measurement method (for example, whether he measures to an "ultimate high" chosen after the fact). This matters for look-ahead bias.
- I found no peer-reviewed post-2010 replication of LMW on recent US data in this search.

## 4. Round numbers and psychological levels in stocks

### Takeaway
Order clustering and buy/sell imbalances at round numbers are well documented. In US stocks, liquidity demanders buy just below and sell just above round numbers. This costs them money, and it does not give them an edge. The evidence supports round numbers as places where orders cluster. It does not support a profitable "buy at the round number" rule.

### Cited Findings
- Osler (2000, FX): over 70% of published S/R levels end in 0, and 96% end in 0 or 5. Random choice would give 10% and 20%. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Osler (2003, FX): take-profit orders cluster at round numbers, and stop-loss orders cluster just beyond them. — [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:58:y:2003:i:5:p:1791-1819)
- Donaldson & Kim (1993, JFQA): price barriers in the DJIA. — [EconPapers](https://econpapers.repec.org/RePEc:cup:jfinqa:v:28:y:1993:i:03:p:313-330_00)
- A secondary source says Donaldson & Kim used Monte Carlo methods. It reports evidence that 100-point levels act as S/R. — [Cuadernos de Economía](https://www.elsevier.es/es-revista-cuadernos-economia-329-articulo-psychological-barriers-in-stock-market-S0210026616300541)
- Sources disagree on the Donaldson & Kim sample. One gives 1974–1990, another 1952–1990. — [Cuadernos de Economía](https://www.elsevier.es/es-revista-cuadernos-economia-329-articulo-psychological-barriers-in-stock-market-S0210026616300541); [Monash bibliography](https://bridges.monash.edu/articles/An_empirical_evaluation_of_the_psychological_barriers_hypothesis_of_security_pricing/5584162/1)
- Bhattacharya, Holden & Jacobsen (2012, Management Science): more than 100 million stock transactions. Liquidity demanders buy too much one penny below round numbers and sell too much one penny above. — [SMU Scholar](https://scholar.smu.edu/business_finance_research/103)
- The imbalance is largest at integers, then at half-dollars, and so on. — [SSRN](https://papers.ssrn.com/ab_id=1569922)
- The evidence favors limit-order cluster undercutting as the cause. Strong imbalances appear when the price approaches a round number, not when it crosses one. — [HKUST summary](https://bm.hkust.edu.hk/bizinsight/2017/03/penny-wise-dollar-foolish)
- The authors estimate losses near $1 billion a year for liquidity demanders. — [paper PDF](https://host.kelley.iu.edu/cholden/Bhattacharya%20Holden%20and%20Jacobsen%20(2012).pdf)
- Kuo, Lin & Zhao (2015, RFS), Taiwan futures and options: investors with a higher share of round-number limit orders lose more. This applies to all their order types and round-trip trades. The relation is monotonic. — [IDEAS](https://ideas.repec.org/a/oup/rfinst/v28y2015i3p838-875..html)

### Inferences
- Round numbers are where limit orders cluster, so they are plausible "support" locations. The micro-level evidence says the profitable side is to front-run the cluster by one tick. Waiting at the round number is the losing side.
- For an engineer, a round-number level is a reasonable place to set a limit order slightly above (for buys). Kuo et al. suggest that an entry exactly at the round number is a sign of naive order flow.

### Gaps
- I could not access Donaldson & Kim's full text. Effect sizes and the exact sample are unverified.
- I found no study that measures daily-horizon returns after single stocks touch round-dollar levels, net of costs.

## 5. 52-week high/low anchoring and prices near prior highs

### Takeaway
Nearness to the 52-week high predicts higher future returns in US stocks. This works against "buy near the 52-week low as support." Breaks of the 52-week range bring volume spikes and, per one study, positive later returns. The 52-week high is an anchor that holds back prices, so a break through it is a continuation signal.

### Cited Findings
- George & Hwang (2004, JF 59(5)): nearness to the 52-week high explains a large part of momentum profits. It predicts future returns better than past returns do. Its forecasts do not reverse in the long run. — [JF abstract mirror](https://academicnewsletter.sufe.edu.cn/info/361244)
- The George & Hwang US sample runs from July 1963 to December 2001. The 52-week-high strategy earned about 0.45% a month, close to Jegadeesh-Titman momentum (practitioner summary). — [Alpha Architect](https://alphaarchitect.com/2014/11/the-secret-to-momentum-is-the-52-week-high)
- A study of international stock indexes disputes the "no reversal" result. It finds momentum and reversals together. — [NAU record](https://experts.nau.edu/en/publications/the-52-week-high-and-momentum-investing-in-international-stock-in/)
- Li & Yu (2012, JFE): nearness of the Dow to its 52-week high positively predicts aggregate market returns. Nearness to the historical high negatively predicts them. The results hold across G7 countries. — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:401-419)
- Ran, Li, Ko & Yang (2022, Finance Research Letters): price momentum and 52-week-high momentum are profitable only when the 52-week high is near the historical high. — [IDEAS](https://ideas.repec.org/a/eee/finlet/v46y2022ipbs1544612321004256.html)
- Huddart, Lang & Yetman (2009, Management Science): volume jumps when price breaks above or below the 52-week range. The jump is larger when the extreme is old, the firm is small, individual investor interest is high, and valuation is ambiguous. Returns are reliably positive after either kind of break. — [IDEAS](https://ideas.repec.org/a/inm/ormnsc/v55y2009i1p16-31.html); [SSRN PDF](https://www.evidenceinvestor.com/wp-content/uploads/2022/10/SSRN-id353749.pdf)

### Inferences
- The 52-week-high evidence makes a prior high act as resistance that later breaks. It does not make a prior low act as support. Stocks far below their 52-week high have lower expected returns under George & Hwang.
- A support-based buy rule near the 52-week low conflicts with this literature, unless it has a separate catalyst or value filter.
- The positive return after a break below the 52-week low (Huddart et al.) is a possible contrarian exception. I could not verify its magnitude or horizon.

### Gaps
- I did not extract Huddart et al.'s return magnitudes, horizons, or sample period.
- I did not find post-2015 evidence on whether the 52-week-high effect decayed after publication.

## 6. Fibonacci retracements, Bollinger Bands, stochastic oscillators, and MA pullback entries

### Takeaway
Evidence for these tools is weak or negative. Bollinger Band rules do not beat buy-and-hold after costs. Fibonacci studies are small or show only that wider zones catch more bounces. Stochastic-oscillator results are mostly unprofitable after costs. I found no rigorous test of MA-pullback entries in single stocks.

### Cited Findings
- Tsinaslanidis, Guijarro & Voukelatos (2022, Expert Systems with Applications): an algorithm identifies Fibonacci levels and zones in three main equity markets. Wider zones have a higher probability of a price bounce. The authors say this "does not necessarily imply a profitable strategy." — [RiuNet record](https://riunet.upv.es/handle/10251/195083)
- Shaker, Asad & Zulfiqar (2018), four Pakistani cement stocks: Fibonacci retracements matched 17 of 63 support levels (27%) and 24 of 66 resistance levels (36%). — [IDEAS](https://ideas.repec.org/a/arp/ijefrr/2018p159-164.html)
- An HKUST undergraduate project on Vanguard ETFs finds that Fibonacci trading underperforms a passive strategy. — [HKUST PDF](https://cse.hkust.edu.hk/~rossiter/independent_studies_projects/fibonacci_trading/fibonacci_trading.pdf)
- A 2021 study of S&P 1500 energy stocks (November 2017 to January 2020) reports higher returns than buy-and-hold. The sample is short and covers one sector. — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8752186)
- Wikipedia cites Merrill (1977): 38%, 50%, and 62% retracements were no more common than other values. This claim is secondhand and unverified. — [Wikipedia](https://en.wikipedia.org/wiki/Fibonacci_retracement)
- Lento, Gradojevic & Wright (2007, Applied Financial Economics Letters): "after adjusting for transaction costs, the BB are consistently unable to earn profits in excess of the buy-and-hold trading strategy." A contrarian approach improves profitability. — [EconPapers](https://econpapers.repec.org/RePEc:taf:raflxx:v:3:y:2007:i:4:p:263-267)
- Lento & Gradojevic (2007, Journal of Applied Business Research): Bollinger Bands are not profitable alone. — [CORE PDF](https://core.ac.uk/download/268103714.pdf)
- Five Southeast Asian indices, with rules including the stochastic oscillator, RSI, MACD, DMI, and OBV: after costs, most rules give no net profit. Thailand is the exception. — [PMC (SpringerPlus 2015)](https://pmc.ncbi.nlm.nih.gov/articles/PMC4583561)
- In Osler's 2000 review, traders call 38.2% and 61.8% retracements common levels. She tests published levels, not Fibonacci levels specifically. — [Osler 2000 PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)

### Inferences
- The Fibonacci zone-width result is close to mechanical: a wider band touches more turning points. Without a random-level control, as in Osler (2000), it is not evidence for Fibonacci ratios.
- The contrarian Bollinger result (Lento et al.) agrees with short-horizon mean reversion. The Bollinger result is about buying stretched prices, not about a support level.
- An engineer should treat Fibonacci, Bollinger, and stochastic entries as unvalidated filters. Each needs its own out-of-sample, net-of-cost test.

### Gaps
- I found no peer-reviewed test of MA-pullback entries (for example, "buy on a touch of the 50-day or 200-day MA in an uptrend") in single stocks.
- I could not isolate the stochastic-oscillator result in the Southeast Asian study.
- I did not reach the full text of Tsinaslanidis et al. Market names, sample period, and the random-level comparison are unverified.
- I could not verify the markets and sample period in Lento, Gradojevic & Wright (2007).

## 7. Volume profile / VWAP as support, and the self-fulfilling / order-clustering mechanism

### Takeaway
No academic evidence was found that VWAP or volume-profile levels act as support. The mechanism evidence for S/R in general is good: S/R levels line up with limit-order-book depth and with clusters of take-profit and stop orders. The bounce effect strengthens with repeated touches, which fits a self-fulfilling feedback.

### Cited Findings
- Kavajecz & Odders-White (2004, RFS): S/R levels coincide with peaks in limit-order-book depth. MA signals carry information about where depth sits relative to the quote. Technical rules locate depth that is already on the book. — [IDEAS](https://ideas.repec.org/a/oup/rfinst/v17y2004i4p1043-1071.html)
- A Taiwan Stock Exchange study with order-level data reports that S/R levels relate to peaks in limit-order-book liquidity. — [Sinoss PDF](https://www.sinoss.net/uploadfile/2013/0813/20130813093423563.pdf)
- Osler (2003, FX): take-profit clustering explains reversals at levels. Stop-loss clustering explains faster trends after a break. — [IDEAS](https://ideas.repec.org/a/bla/jfinan/v58y2003i5p1791-1819.html)
- Garzarelli et al. (2014): bounce probability rises with the number of previous bounces. The authors read this as a self-reinforcement of traders' beliefs. — [arXiv PDF](https://arxiv.org/pdf/1110.5197)
- Chung & Bellotti (2021) find the same positive relation in 2018 FX, equity, and commodity data. — [arXiv PDF](https://arxiv.org/pdf/2101.07410v1)
- Bhattacharya, Holden & Jacobsen (2012): round-number imbalances are best explained by undercutting of limit-order clusters. — [HKUST summary](https://bm.hkust.edu.hk/bizinsight/2017/03/penny-wise-dollar-foolish)
- VWAP: vendor and education sources say VWAP lines "often act as support and resistance." They give no sample or test. — [TradeStation note](https://cdn.tradestation.com/uploads/Intraday-VWAP-Indicator-with-RadarScreen.pdf); [StockCharts ChartSchool](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/volume-weighted-average-price-vwap)

### Inferences
- The mechanism supports levels that other traders can see and act on: round numbers, recent swing highs and lows, and widely published levels. Visible order clustering, not geometry, gives a level its effect.
- If S/R reflects resting depth, then live order-book data is a more direct measure than inferred chart levels. Chart levels are a proxy.
- The stop-loss result predicts that support breaks accelerate. This agrees with the BLL/STW evidence that acting on the break historically worked better than fading it.
- VWAP and volume-profile support claims should be treated as untested hypotheses.

### Gaps
- I found no peer-reviewed study of VWAP, anchored VWAP, or volume-profile "high-volume nodes" as support. The search found only vendor or practitioner material.
- I did not confirm the Kavajecz & Odders-White sample (exchange, years) from the full text.

## 8. Combining value and momentum/technical timing for entries into undervalued stocks

### Takeaway
Value and momentum combine well because their returns are negatively correlated. The momentum used is 12-month relative strength, not a support-level signal. Some studies show that fundamental and technical information are complements. I found no peer-reviewed test of support-level entries into value stocks specifically.

### Cited Findings
- Asness, Moskowitz & Pedersen (2013, JF): value and momentum premia appear in eight markets and asset classes. Value and momentum are negatively correlated within and across asset classes. — [AMP 2013 PDF](https://pages.stern.nyu.edu/~lpederse/papers/ValMomEverywhere.pdf)
- AMP samples end in July 2011. US and UK stocks start in January 1972. Other asset classes start between 1972 and 1982. — [AMP 2013 PDF](https://pages.stern.nyu.edu/~lpederse/papers/ValMomEverywhere.pdf)
- A 50/50 value-momentum combination across all asset classes has an annual Sharpe ratio of 1.45. This is about three times the US equity premium Sharpe ratio. The combination is "much closer to the efficient frontier than either strategy alone." — [AMP 2013 PDF](https://pages.stern.nyu.edu/~lpederse/papers/ValMomEverywhere.pdf)
- An equal-weighted value-momentum combination is immune to liquidity risk in AMP's tests. — [AMP 2013 PDF](https://pages.stern.nyu.edu/~lpederse/papers/ValMomEverywhere.pdf)
- Bettman, Sault & Schultz (2009, Accounting and Finance 49(1)) propose a valuation model that combines fundamental and technical variables. It treats them as complements. — [EconBiz](https://www.econbiz.de/Record/fundamental-and-technical-analysis-substitutes-or-complements/10005659111)
- The working-paper version reports that combined models do better than either approach alone. — [working paper PDF](https://c.mql5.com/forextsd/forum/211/Fundamental%20and%20Technical%20Analysis%20-%20Substitutes%20or%20Complements.pdf)
- Neely et al. (2014): combining technical indicators with macroeconomic variables improves equity-premium forecasts compared with either alone. — [EconPapers](https://econpapers.repec.org/RePEc:inm:ormnsc:v:60:y:2014:i:7:p:1772-1791)
- Savin, Weller & Zvingelis (2007): a head-and-shoulders signal adds value as an overlay on the market portfolio, but not alone. — [EconPapers](https://econpapers.repec.org/RePEc:oup:jfinec:v:5:y::i:2:p:243-265)
- George & Hwang (2004): price relative to the 52-week high is a strong technical-style return predictor in US stocks. — [JF abstract mirror](https://academicnewsletter.sufe.edu.cn/info/361244)

### Inferences
- The best-supported "timing" overlay for a value portfolio is cross-sectional momentum or nearness to the 52-week high. Both are slow, rank-based signals with large peer-reviewed samples. Support-level bounces do not have this support.
- A value stock that sits near its 52-week low and "on support" is a low-momentum, far-from-high stock. Both the AMP and George & Hwang literatures predict weaker returns for such stocks. A value screen plus a momentum or 52-week-high filter has better evidence than a value screen plus a support-touch entry.

Cross-question verdict for an engineer (inferences from all eight sections):
- Some evidence (gross, mostly short-horizon or index-level): bounce rates at visible levels beat random levels by about 4–5 points intraday (FX), rising with prior touches and decaying within hours to days. Order clustering at round numbers is real. Index-level MA timing has out-of-sample value, mainly in recessions. Nearness to the 52-week high and 12-month momentum have strong cross-sectional evidence.
- Weak, mixed, or decayed: TRB and MA rules on single indices after 1986. Head-and-shoulders as a stand-alone strategy. Double bottoms on NYSE/AMEX stocks.
- No or negative evidence: Bollinger Bands after costs. Fibonacci ratios as special levels. Analyst strength labels and consensus levels. VWAP and volume-profile support. MA-pullback entries in single stocks (untested in this source set). Buying near the 52-week low as "support."
- Required controls for any support rule: random-level baseline, a fixed bounce definition, a data-snooping correction (Reality Check, SPA, or FDR), holdout data after the design period, transaction costs and slippage, and factor controls (momentum, value, short-term reversal).

### Gaps
- I found no peer-reviewed study that tests support-level or pullback entry timing within a value-stock universe against immediate entry.
- I did not extract AMP's US-stock-only value-momentum correlation or the US-stock combination Sharpe ratio.
- I did not reach Bettman et al.'s published results or sample period. The paper explains prices with valuation models and may not test trading returns.
