# Which trading indicators still work after 2015?

**Few, and none by much. The best performer of 2015–2026 was simply holding the stock market: US stocks earned 11.9% a year over T-bills with a Sharpe ratio of 0.77, about twice their 1963–2014 Sharpe of 0.40.** Against that bar, the signals that kept a positive return were slow, economically motivated tilts: momentum, profitability and quality, low beta and low share issuance. Most earned a Sharpe ratio of 0.2 to 0.4 before costs, about half of what they earned before 2015. Trend following paid in one year, 2022. Value, size, short-term reversal, classic chart rules, calendar effects and almost every market-timing indicator stopped working or reversed. This review combines factor returns computed here from the published datasets with the academic literature and this repository's own tests.

![Sharpe ratios of 20 published factors in 1963–2014, 2015–2026 and 2020–2026, before costs.](../../pages/research/indicator-evidence/sharpe_by_period.png)

## The answer

"Works" means a positive return after 2015, out of sample for the paper that proposed it. Factor returns are long-short and before costs unless the row says otherwise.

| Signal | Verdict | Evidence since 2015 |
|---|---|---|
| Owning the market | Works best | US Sharpe 0.77 in 2015–2026, 0.40 in 1963–2014 |
| Cross-sectional momentum (12-month winners minus losers) | Weakened, still positive | Sharpe 0.22 US, 0.37 developed ex-US, gross; crash-prone |
| Profitability and quality | Weakened; US quality flat since 2020 | RMW 0.24 US, 0.43 ex-US; QMJ 0.42 global, 0.00 US in 2020–2026 |
| Low beta (betting against beta) | Strongest long-short, fading | Global BAB Sharpe 0.83 (t 2.85); US 0.42, 0.10 since 2020 |
| Net share issuance, external financing | Still positive | 4 of 12 published issuance signals have t above 2 since 2015 |
| Short-horizon mean reversion on index ETFs (RSI(2), IBS) | Weak but positive net | This repo: net Sharpe 0.68 and 0.62 in 2015–2026, in the market 12–19% of the time |
| Trend following (time-series momentum) | Insurance only | All-futures Sharpe 0.24 vs 1.31 before; one good year, 2022 |
| Bitcoin above its 50-day average | Positive, thin evidence | This repo: Sharpe 1.35 in 2015–2026, 83% drawdown in the asset |
| Value (book-to-market) | Failed | US HML Sharpe −0.05 in 2015–2026, 51% drawdown |
| Size, investment, long-term reversal | Failed | Sharpe −0.22, −0.10, −0.17 |
| 1-month reversal (stocks) | Failed | Sharpe −0.03, then −0.39 in 2020–2026 |
| Post-earnings drift | Failed in large caps | Gone for large stocks since about 2006 (Martineau 2022) |
| Moving-average, channel and volume rules | Failed | No rule survives data-snooping tests after 1987 |
| Candlesticks, TD Sequential | Failed | No value in tests; TD9 lost to buy-and-hold in 426 of 503 S&P 500 stocks here |
| Turn of the month, pre-holiday, pre-FOMC drift | Failed | Turn of the month gone in the US after 2001; pre-FOMC drift gone after 2011 |
| Valuation, yield curve, credit spreads, sentiment for timing the market | Failed | 84% of 184 published timing strategies lost to buy-and-hold |
| Volatility targeting, variance risk premium timing | Failed | Volatility-managed portfolios lose out of sample |

## Factor returns before and after 2015

Computed here from Ken French's and AQR's monthly factor files. Returns are long-short, rebalanced monthly or annually, before trading costs. The 2015–2026 window runs to September 2026 for the equity factors and May 2026 for trend. [Download every period (CSV)](../../pages/research/indicator-evidence/factors.csv)

| Factor | Sharpe 1963–2014 | Sharpe 2015–2026 | Return a year 2015–2026 | t-statistic | Sharpe 2020–2026 |
|---|---:|---:|---:|---:|---:|
| US market over T-bill | 0.40 | 0.77 | 11.9% | 2.64 | 0.73 |
| US momentum (UMD) | 0.56 | 0.22 | 3.1% | 0.74 | 0.24 |
| Developed ex-US momentum | 0.54 | 0.37 | 4.2% | 1.29 | 0.34 |
| US profitability (RMW) | 0.41 | 0.24 | 2.0% | 0.81 | 0.21 |
| Developed ex-US profitability | 0.83 | 0.43 | 2.3% | 1.48 | 0.20 |
| Global quality (QMJ) | 0.74 | 0.42 | 3.4% | 1.45 | 0.12 |
| US quality (QMJ) | 0.57 | 0.25 | 2.7% | 0.84 | 0.00 |
| Global low beta (BAB) | 0.87 | 0.83 | 5.8% | 2.85 | 0.41 |
| US low beta (BAB) | 0.86 | 0.42 | 3.8% | 1.43 | 0.10 |
| US value (HML) | 0.46 | −0.05 | −0.7% | −0.19 | 0.12 |
| Developed ex-US value | 0.54 | 0.06 | 0.6% | 0.20 | 0.32 |
| US size (SMB) | 0.30 | −0.22 | −2.2% | −0.75 | −0.20 |
| US investment (CMA) | 0.55 | −0.10 | −0.8% | −0.33 | 0.06 |
| US 1-month reversal | 0.54 | −0.03 | −0.3% | −0.10 | −0.39 |
| US 3–5 year reversal | 0.42 | −0.17 | −1.9% | −0.58 | 0.24 |
| Trend, all futures | 1.31 | 0.24 | 3.2% | 0.80 | 0.32 |
| Trend, commodities | 0.86 | 0.15 | 2.3% | 0.50 | 0.52 |
| Trend, bond futures | 0.73 | 0.29 | 8.6% | 0.97 | 0.17 |
| Trend, currencies | 0.73 | 0.10 | 1.9% | 0.35 | 0.01 |
| Trend, equity index futures | 0.76 | −0.02 | −0.6% | −0.07 | −0.11 |

- **Every factor earned less than before, and the market earned more.** A long-short factor with a Sharpe of 0.2 to 0.4 adds little next to a market that returned 0.77 on its own, unless it is uncorrelated with the market and cheap to hold.
- **Among the long-short factors, only global low beta has a t-statistic above 2 after 2015**, and most of that came in 2015–2019 (Sharpe 1.85, then 0.41). Its US version earned almost nothing after 2020. Betting against beta also needs leverage on the low-beta side and heavy shorting, so its net return is lower.
- **Momentum and profitability kept their sign in every region and period.** They are the least damaged of the classic equity factors.
- **Value, size and investment lost money gross**, so they lose more after costs. Value's 51% drawdown ran from 2017 to 2020; it recovered part of that in 2021–2022.
- **Eleven years is short.** A factor with a true Sharpe of 0.5 would show a t-statistic of about 1.7 over this window, so "not significant" does not prove a factor is dead. The fall in Sharpe ratios is the more reliable signal than the fall in significance.

## Published anomalies after publication

Chen and Zimmermann's [Open Source Asset Pricing](https://www.openassetpricing.com/) data rebuilds the long-short portfolios of 212 published stock-return predictors, through December 2025. Computed here, comparing each predictor's original sample with the years after its publication: [Download every predictor (CSV)](../../pages/research/indicator-evidence/anomaly_decay.csv)

| | In the paper's own sample | After publication |
|---|---:|---:|
| Predictors | 209 | 209 |
| Median return a year | 7.2% | 2.8% |
| Median t-statistic | 3.31 | 1.16 |
| Share with t above 1.96 | 89% | 26% |
| Share that earned less afterwards | | 87% |

- **The typical anomaly lost about 60% of its return once published.** [McLean and Pontiff (2016)](https://onlinelibrary.wiley.com/doi/abs/10.1111/jofi.12365) found the same: returns 26% lower out of sample and 58% lower after publication, across 97 predictors.
- **Since 2015, 14% of the 207 predictors with data have a t-statistic above 1.96 and 3% above 3**, the hurdle [Harvey, Liu and Zhu (2016)](https://people.duke.edu/~charvey/Research/Published_Papers/P118_and_the_cross.PDF) set for a new factor. Their median Sharpe ratio fell from 0.50 in 1963–2014 to 0.20.
- **What survived is earnings and financing information, not valuation.** Since 2015, a third or more of the published signals in the earnings-growth, payout, short-interest, momentum and external-financing groups kept a t-statistic above 1.96. In the valuation group, 1 of 17 did, and none in investment, leverage, liquidity, sales growth or long-term reversal. [Download the groups (CSV)](../../pages/research/indicator-evidence/anomaly_categories.csv)
- **These are equal-weighted decile portfolios, heavy in small stocks, before costs.** [Chen and Velikov (2023)](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/945133D5A3ECEEAF466AEE91551FD225/S0022109022000874a.pdf/zeroing-in-on-the-expected-returns-of-anomalies.pdf) estimate that the average anomaly earns about 4 basis points a month after spreads and post-publication decay. [Novy-Marx and Velikov (2016)](https://mysimon.rochester.edu/novy-marx/research/ToAatTC.pdf) find that only strategies turning over less than about half the portfolio a month survive costs.
- **The literature disagrees on how many anomalies were real to begin with.** [Hou, Xue and Zhang (2020)](https://academic.oup.com/rfs/article-abstract/33/5/2019/5236964) find 65% of 452 anomalies fail once microcaps are tamed; [Jensen, Kelly and Pedersen (2023)](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.13249) estimate that most of 153 factors replicate. Both agree that returns shrank after publication.
- **Post-earnings-announcement drift**, once one of the strongest anomalies, has been absent in large stocks since about 2006 ([Martineau 2022](https://cfr.ivo-welch.info/published/papers/martineau2021rest.pdf)).

## Trend following

- **AQR's 12-month time-series momentum factor across futures fell from a Sharpe of 1.31 in 1985–2014 to 0.24 in 2015–2026**, computed above. Equity index and currency trends earned little or nothing; commodity trend was the best leg since 2020, at 0.52.
- **The managed-futures industry shows the same pattern.** The [Barclay CTA Index](https://portal.barclayhedge.com/cgi-bin/indices/displayCtaIndex.cgi?indexCat=Barclay-CTA-Indices&indexName=Barclay-CTA-Index) returned −1.2% in 2016, −3.2% in 2018, +7.1% in 2022, −0.4% in 2023, +3.5% in 2024 and +3.1% in 2025.
- **Its value is in slow bear markets.** [Hurst, Ooi and Pedersen (2017)](https://www.aqr.com/-/media/AQR/Documents/Insights/Journal-Article/AQR-JPM-Fall-2017.pdf) find trend positive in 8 of the 10 worst 60/40 drawdowns since 1880, and 2022 fits that pattern. It does not help in a crash that comes in days, such as March 2020.
- **Whether the original evidence was as strong as reported is disputed.** [Huang, Li, Wang and Zhou (2020)](https://doi.org/10.1016/j.jfineco.2019.08.004) find that most single-asset time-series momentum is not significant and that the pooled result mostly reflects assets with high average returns.
- **This repository found the same on ETFs**: the original Turtle rules had net Sharpe ratios of 0.25 to 0.27 in 2008–2026 and about zero after 2015 ([Turtle study](turtle.md)), and 12-month trend on 8 ETFs fell from 0.80 to 0.17 ([Sharpe scan](sharpe-scan.md)).

## Chart rules and short-horizon patterns

- **Moving-average, channel-breakout and volume rules worked on the Dow before 1987 and not after.** [Sullivan, Timmermann and White (1999)](https://onlinelibrary.wiley.com/doi/10.1111/0022-1082.00163) find the best of 7,846 rules significant in 1897–1986 and insignificant in 1987–1996 after adjusting for data snooping. [Bajgrowicz and Scaillet (2012)](https://ideas.repec.org/a/eee/jfinec/v106y2012i3p473-491.html) find no rule that survives in 1997–2011 once trading costs are counted.
- **Across 41 national stock indices, [Rink (2023)](https://link.springer.com/article/10.1007/s11408-023-00433-2) tests 6,406 rules over up to 66 years.** Predictability "diminishes drastically over time", developed markets are almost unpredictable in recent years, and rules chosen on past performance did no better than buying and holding.
- **Currency chart rules went the same way.** In G11 currencies the average rule portfolio's Sharpe fell from 0.66 before 1999 to 0.06 in 1999–2020, and what remained was time-series momentum ([Hutchinson et al. 2022](https://doi.org/10.1016/j.ribaf.2022.101779)).
- **Short-horizon mean reversion is compensation for providing liquidity**, not a chart pattern, and it is largest in stressed markets ([Nagel 2012](https://static1.squarespace.com/static/5e6033a4ea02d801f37e15bb/t/5f62a87d4402b16923630e9e/1600301182362/Nagel_LiqSupply_9a.pdf)). That is the likely reason RSI(2) and IBS on index ETFs still earned something here, while the monthly reversal factor across stocks went negative.
- **Overnight and intraday returns behave differently.** Momentum's whole premium has historically accrued overnight ([Lou, Polk and Skouras 2019](https://researchonline.lse.ac.uk/id/eprint/87481/7/Polk_Tug%20of%20War.pdf)). Simply holding SPY from close to open lost money after costs here, at a Sharpe of −1.13.
- **The newest documented effect is an end-of-day reversal**: stocks that fell most during the day beat the day's winners in the last 30 minutes ([Baltussen, Da and Soebhag 2024](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5039009), 1993–2019). A [pre-registered replication](https://arxiv.org/abs/2611.09286) found about 3 basis points a day in 2023–2026 outside the most heavily traded S&P 500 stocks but only 0.74 on the full index, before costs.
- **Calendar effects:** the turn-of-the-month effect disappeared in the US after 2001, when trading costs fell ([Han, Han and Tian 2025](https://doi.org/10.1016/j.frl.2024.106461)); the pre-FOMC drift fell from 49 basis points before 2011 to an insignificant few after ([Kurov, Wolfe and Gilbert 2021](https://doi.org/10.1016/j.frl.2020.101781)). "Sell in May" holds across countries and over long histories ([Zhang and Jacobsen 2021](https://doi.org/10.1016/j.jimonfin.2020.102268)) but is too weak to rely on in a single decade.
- **Candlestick patterns** showed no value against random price paths on Dow stocks ([Marshall, Young and Rose 2006](https://econpapers.repec.org/article/eeejbfina/v_3a30_3ay_3a2006_3ai_3a8_3ap_3a2303-2323.htm)). TD Sequential has no peer-reviewed test; [this repository's TD9 study](sp500-td9.md) found its best variant beat buy-and-hold in 77 of 503 S&P 500 stocks.

## Timing the market

- **[Goyal, Welch and Zafirov (2024)](https://doi.org/10.1093/rfs/hhae044) re-test 46 published predictors of the stock market's return with data to 2021.** 13 of the 29 newer ones lost even their in-sample significance, and 84% of 184 timing strategies built on them lost to buy-and-hold. The authors conclude they would not tilt their own portfolios on these signals with much enthusiasm.
- **The few with out-of-sample forecasting power** are bank credit standards, aggregate short interest, investment-to-capital and fourth-quarter consumption growth; they help a mean-variance investor's certainty-equivalent return, not a buy-or-sell rule.
- **Valuation (CAPE) timing** left the Sharpe ratio unchanged in 1958–2015 ([Asness, Ilmanen and Maloney 2017](https://images.aqr.com/-/media/AQR/Documents/Insights/White-Papers/Market-Timing-Sin-a-Little.pdf)); its signal mostly kept investors underweight in a rising market.
- **Volatility-managed portfolios** ([Moreira and Muir 2017](https://doi.org/10.1111/jofi.12513)) did worse than unmanaged ones out of sample in most of 103 cases ([Cederburg et al. 2020](https://doi.org/10.1016/j.jfineco.2020.04.015)).
- **The yield curve** (10-year minus 2-year Treasury) stayed inverted from July 2022 to September 2024, and no recession followed through 2026. [This repository's macro study](macro-regime.md) found that no credit, sentiment, breadth or macro indicator timed SPY or QQQ after 2020.

## What this means for building a strategy

1. **Measure against buy-and-hold first.** After 2015 the market's own Sharpe ratio, about 0.7, beat every single factor and timing rule tested here. A signal that trades in and out of the market has to beat that net of costs.
2. **Prefer slow, cheap, economically grounded tilts.** Momentum, profitability and quality, low beta and low issuance kept positive returns because they rebalance monthly or less and compensate for risk or behaviour that does not disappear when published. Expect Sharpe ratios of 0.2 to 0.4 each before costs, and combine them.
3. **Treat price-pattern indicators as dead until shown otherwise.** Moving averages, breakouts, RSI levels, MACD, candlesticks and TD counts on liquid markets have not survived out-of-sample tests since the late 1980s, and cheap trading removed what was left.
4. **Use trend following as insurance, not as a return source.** It paid in 2008 and 2022 and lost or stalled in most other years.
5. **Expect any published edge to lose about 60% of its return.** Size positions on the post-publication estimate, not the paper's.

The [S&P 500 tilt study](sp500-factor-tilts.md) ran the price-based half of the next test: monthly momentum and low-volatility tilts within the historical S&P 500, net of costs, against SPY. None beat SPY on 2015–2026. Profitability needs point-in-time fundamentals the repository does not hold. The [newer-strategies study](new-strategies.md) then scored six rules on data their papers did not use: ether's 50-day trend passed, month-end Treasuries came within one bootstrap draw, and the rest failed. The [stock-strategies study](stock-strategies.md) did the same for four stock rules, none of which passed; volatility-scaled momentum came closest.

## How the numbers were computed

The factor and anomaly tables come from one script that downloads the source files, freezes them with SHA-256 hashes, and computes annualized mean, volatility, Sharpe ratio (monthly mean ÷ standard deviation × √12), simple t-statistic and maximum drawdown for each period. Post-publication returns start in the year after the paper's journal year. Everything else is from the cited papers and from this repository's studies, linked where used.

To reproduce, from the repository root:

```sh
pip install -r experiments/indicator_review/requirements.txt
python -m experiments.indicator_review.factors --fetch
```

Inputs go to `data/indicator-review/raw/` and results to `data/indicator-review/run/`. The providers rebuild their histories when they update, so compare the hashes in [`summary.json`](../../pages/research/indicator-evidence/summary.json) before comparing numbers.

## Coverage and limits

- **All factor returns are before costs**, financing and short-borrow fees. Long-short factors also need shorting that many accounts cannot do.
- **Eleven years of data cannot separate a weakened factor from a dead one** at these Sharpe ratios; the 95% interval on a Sharpe ratio over the window is roughly ±0.6.
- **The anomaly data is equal-weighted and small-stock heavy.** Value-weighted versions earn less ([Jensen, Kelly and Pedersen 2023](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.13249)).
- **This review covers US and developed markets, futures and bitcoin.** It does not cover emerging-market stocks, options strategies beyond volatility timing, or machine-learning models built on many signals at once.
- **Literature summaries were checked against the papers' abstracts or published versions; numbers computed here were checked against a second, independent calculation** of the Ken French and AQR files.

## Sources

Data:

- Kenneth R. French, [Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html): US and developed five factors, momentum, short- and long-term reversal
- AQR, [Datasets](https://www.aqr.com/Insights/Datasets): Time Series Momentum, Quality Minus Junk, Betting Against Beta
- Chen and Zimmermann, [Open Source Asset Pricing](https://www.openassetpricing.com/), data release 2026.10
- BarclayHedge, [Barclay CTA Index](https://portal.barclayhedge.com/cgi-bin/indices/displayCtaIndex.cgi?indexCat=Barclay-CTA-Indices&indexName=Barclay-CTA-Index)

Papers are linked where cited. This repository's studies: [Turtle rules](turtle.md), [Sharpe scan](sharpe-scan.md), [macro timing](macro-regime.md), [TD9](sp500-td9.md), [weekly selection](weekly-indicators.md).
