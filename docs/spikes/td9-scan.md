# Is there a stable TD9 rule across tickers?

**No.** 162 TD9 rules were searched on 1995–2014 data across 26 ETFs and S&P 500 stocks as they stood in the index on each date, delisted names included. The rules covered daily and weekly bars, buying after buy setups or after sell setups, a 200-day trend filter, TD perfection and five holding periods. None met all five stability tests on that data, and none met more than three. The four plain TD9 rules and the two rules closest to stable were then replayed once on 2015–2026, which the search never saw. Every one had a lower Sharpe ratio than an equal-weight hold of the same universe, and none had an alpha whose 95% interval cleared zero. A ticker's TD9 edge before 2015 did not predict its edge afterwards. Most of the weekly buy setup's edge in the [earlier S&P 500 study](sp500-td9-timed.md) came from leaving delisted stocks out. That weekly buy setup was the last lead, and a pre-registered check on 1928–1994 data found no significant edge in it either.

![Growth of $1 in each frozen rule and its equal-weight benchmark, January 2015 to December 2026, after costs, on a log scale](../../pages/research/td9-scan/holdout.png)

## The search

The rules, gates and costs were fixed in a [protocol](../td9-scan-protocol.md) before any return was computed. A TD9 buy setup is nine bar closes in a row below the close four bars earlier; a sell setup is nine in a row above it. Every rule is long only:

| Choice | Options |
|---|---|
| Bars | Daily, or weekly (the week's last close) |
| Signal | Buy setup (buy the dip), or sell setup (buy the rally) |
| Trend at the signal | Any; up (close above its 200-day or 40-week average); down |
| Perfection (ETFs only) | Any; perfected (bar 8 or 9 reaches beyond bars 6 and 7) |
| Hold | 3, 5, 9, 13 or 21 days; 2, 4, 9 or 13 weeks |

That makes 108 ETF rules and 54 stock rules. Stocks have no perfection option because many delisted stocks in the archive have no highs or lows before 2005.

- **Universes.** 26 ETFs: SPY, QQQ, IWM, DIA, MDY, the nine sector SPDRs, EFA, EEM, EWJ, VNQ, TLT, IEF, LQD, HYG, GLD, SLV, DBC and USO. Stocks: every S&P 500 member on the signal date, from an archive with historical membership, so stocks that later left the index are included.
- **Trading.** Each rule buys at the close of the session after the signal and sells at the close H bars later; a new signal extends the trade. Each rule runs as one shared account per universe. Every open trade gets 1 ÷ max(K, open trades) of the account, with K = 5 for ETFs and K = 20 for stocks, and idle cash earns the T-bill. Costs are 2 bp per side for ETFs and 5 bp for stocks.
- **Benchmarks.** An equal-weight hold of every ETF, or of every current index member, rebalanced daily at no cost.
- **Stable** meant passing all five tests on 1995–2014: alpha against the benchmark with a 95% interval above zero; positive alpha in 1995–2004 and in 2005–2014; a positive edge in at least 60% of tickers; a Sharpe ratio above the benchmark's; and positive alpha for all four neighbouring setups (lag 3 or 5, count 8 or 10).

## Results on 1995–2014

| Test | ETF rules passing (of 108) | Stock rules passing (of 54) |
|---|---:|---:|
| Alpha interval above zero | 3 | 0 |
| Positive alpha in both halves | 28 | 2 |
| Positive edge in at least 60% of tickers | 27 | 8 |
| Sharpe above the benchmark's | 2 | 0 |
| All four neighbouring setups positive | 13 | 0 |
| **All five (stable)** | **0** | **0** |

No rule passed more than three tests. [Download every rule's development statistics (CSV)](../../pages/research/td9-scan/grid.csv).

- **The daily buy setup lost on ETFs.** Holding an ETF for 9 days after nine daily closes in a row below the close four days earlier had an alpha of −4.2% a year (interval −7.3% to −1.2%) and a Sharpe of −0.14. Only 7 of 26 ETFs earned more than their average over those 9 days. QQQ, XLK, IWM, USO and XLY kept falling after the setup.
- **On ETFs the daily sell setup did better than the buy setup.** Buying after nine higher closes, in an uptrend, and holding 13 days had the best development Sharpe, 0.47 against the benchmark's 0.45, and an alpha of +2.3% a year (−0.5% to +4.7%). It missed significance and was flat in 1995–2004, so it was frozen as the ETF near-miss.
- **Stock rules all trailed the equal-weight hold.** The best, a weekly buy setup in an uptrend held 4 weeks, had a development alpha of +1.1% (−0.3% to +2.4%) while invested 8% of the time. It passed one test and was frozen as the stock near-miss.

Because no rule was stable, the near-miss arms were added to the holdout after the development results and before any holdout return was computed. The protocol records this [amendment](../td9-scan-protocol.md#amendment-after-the-development-stage).

## Results on 2015–2026

Six frozen rules, each run once. Returns are after costs and over the T-bill except CAGR. Years with positive alpha count 2015 to 2026. [Download the holdout metrics (CSV)](../../pages/research/td9-scan/holdout.csv)

| Rule | Universe | Sharpe | Benchmark Sharpe | Alpha per year | 95% interval | Years with positive alpha | CAGR | Max drawdown | Exposure | Passed |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Near-miss: daily sell setup, uptrend, hold 13 days | ETFs | 0.21 | 0.60 | −0.9% | −5.3% to +3.0% | 4 / 12 | 3.7% | 16.8% | 0.67 | No |
| Daily buy setup, hold 9 days | ETFs | 0.38 | 0.60 | −0.1% | −4.1% to +4.2% | 5 / 12 | 5.8% | 22.5% | 0.35 | No |
| Weekly buy setup, hold 9 weeks | ETFs | 0.46 | 0.60 | +0.9% | −2.9% to +4.8% | 7 / 12 | 6.2% | 13.8% | 0.29 | No |
| Near-miss: weekly buy setup, uptrend, hold 4 weeks | Stocks | 0.09 | 0.57 | −0.6% | −2.5% to +1.5% | 7 / 12 | 2.4% | 14.9% | 0.09 | No |
| Daily buy setup, hold 9 days | Stocks | 0.30 | 0.57 | −3.4% | −8.9% to +2.4% | 4 / 12 | 6.3% | 44.0% | 0.86 | No |
| Weekly buy setup, hold 9 weeks | Stocks | 0.36 | 0.57 | −3.0% | −7.8% to +2.0% | 5 / 12 | 7.9% | 46.8% | 0.88 | No |
| Equal-weight hold | ETFs | 0.60 | — | — | — | — | 9.6% | 30.3% | 1.00 | — |
| Equal-weight hold | Stocks | 0.57 | — | — | — | — | 11.4% | 40.0% | 1.00 | — |
| SPY | — | 0.67 | — | — | — | — | 13.0% | 33.7% | 1.00 | — |

- **Both near-misses failed.** The ETF rally rule's alpha turned negative, and it was negative in 8 of 12 years. The stock rule's Sharpe fell from 0.55 to 0.09.
- **The weekly buy setup on ETFs came closest.** It kept a small positive alpha when traded a session late (+0.9%) and at twice the costs (+0.9%), but it had a lower Sharpe than the benchmark, its interval included zero and it had positive alpha in only 7 years.
- **Leverage did not close the gap.** Each rule was also scaled to its benchmark's 1995–2014 volatility (at most 3×, borrowing at the T-bill plus 1%). The best holdout CAGR was 7.9%, from the ETF weekly rule at 1.55×, against 9.6% for the ETF benchmark.
- **Deflated Sharpe ratios** were 0.06 to 0.55, far from the 0.95 that would make chance an unlikely explanation. [Yearly alpha (CSV)](../../pages/research/td9-scan/yearly.csv)

## Does a ticker's TD9 edge persist?

A ticker's edge is its average daily excess return while a rule holds it, minus its average on all days, shown in points a year. If TD9 worked better on some tickers, the tickers with the best edge on 1995–2014 should keep the best edge on 2015–2026. Only tickers with at least 5 signals in both periods count. [Download the persistence table (CSV)](../../pages/research/td9-scan/persistence.csv), [per-ticker edges before 2015 (CSV)](../../pages/research/td9-scan/development_edges.csv) and [after (CSV)](../../pages/research/td9-scan/holdout_edges.csv)

| Rule | Tickers | Rank correlation, before vs after | Best third before 2015: edge after | Worst third before 2015: edge after |
|---|---:|---:|---:|---:|
| ETFs, daily buy setup, hold 9 days | 26 | −0.04 | +8.3 | +10.4 |
| ETFs, daily sell setup, uptrend, hold 13 days | 26 | −0.08 | −3.2 | −2.7 |
| ETFs, weekly buy setup, hold 9 weeks | 8 | +0.81 | +33.1 | −6.0 |
| Stocks, daily buy setup, hold 9 days | 432 | +0.07 | +2.4 | −2.9 |
| Stocks, weekly buy setup, hold 9 weeks | 152 | +0.01 | +16.2 | +16.2 |

- **For daily rules and for stocks, the past ranking said nothing.** The rank correlations were between −0.08 and +0.07. On ETFs the daily buy setup reversed: the ETFs where it had worked worst before 2015 did best afterwards, and 17 of 26 ETFs had a positive edge after 2015 against 7 before.
- **The weekly buy setup on ETFs is the one exception, and it is thin.** Its correlation of +0.81 rests on 8 ETFs with at least 5 signals in each period. It fired 2 to 11 times per ETF in each period: SPY had 9 weekly buy setups in 1995–2014 and 2 in 2015–2026. It had a positive edge in both periods on 10 of the 14 US equity ETFs (SPY, QQQ, IWM, MDY, XLF, XLI, XLK, XLU, XLV and XLY). Too few signals to build a rule on, and the pooled weekly rule above still trailed the benchmark.

## Delisted stocks and the weekly buy setup

The [9-bar study](sp500-td9-timed.md) found that the 9 weeks after a weekly buy setup beat a stock's average 9 weeks by 2.56 points, using only stocks in today's index. The archive here includes the stocks that left. Each signal's 9-week return is measured against the equal-weight index over the same weeks. This split was added after the holdout, as a description. [Download (CSV)](../../pages/research/td9-scan/survivorship.csv)

| Stocks | 1995–2014 signals | Mean 9-week excess | 2015–2026 signals | Mean 9-week excess |
|---|---:|---:|---:|---:|
| All index members at the signal | 4,726 | +0.92% | 3,004 | +0.56% |
| Still in the index in December 2026 | 1,947 | +2.14% | 2,286 | +1.40% |
| Left the index later | 2,779 | +0.06% | 718 | −2.13% |

Looking only at today's members more than doubles the edge, because stocks that keep falling tend to leave the index. Counting every member, the median excess was about zero (−0.04% and +0.30%). The daily buy setup's 9-day excess was +0.05% before 2015 and −0.02% after.

## Before 1995

The holdout used up 2015–2026, so the one remaining lead, the plain weekly buy setup held 9 weeks, was checked once on earlier data that no TD9 study here had used: the S&P 500 price index from 1928 to 1992 (before SPY listed) and index members from 1970 to 1994. The four tests and the verdict rule were [fixed before the run](../td9-scan-protocol.md#follow-up-on-pre-1995-data). [Download the results (JSON)](../../pages/research/td9-scan/early.json)

| Test | Sample | Result | Passed |
|---|---|---|---|
| Index signal: 9-week index return after a setup, minus the average 9 weeks | 32 setups, 1929–1992 | +1.30 points (median +2.88, 59% positive); 19% of random entry sets did as well | No (needed under 5%) |
| Index overlay: 2× the index for 9 weeks after a setup, 1× otherwise | 1960–1992 | Alpha +0.9% a year (−0.8% to +2.5%); Sharpe 0.11 against 0.05, on price returns without dividends | No |
| Stock signal: 9-week return after a setup, minus the equal-weight members | 7,201 setups in 971 weeks, 1970–1994 | +0.20% (−0.20% to +0.62%); median −0.12%, 50% positive | No |
| Stock book: the scan's pooled account | 1970–1994 | Alpha +3.9% a year (+0.2% to +7.8%); Sharpe 0.70 against 0.51 | Yes |

The verdict needed both signal tests to pass, and neither did, so the weekly buy setup has no edge on this data either. The pooled stock account did beat its benchmark in 1970–1994, but its alpha was −1.7% a year in 1995–2014 and −3.0% in 2015–2026: one good period out of three. Its 1970–1994 alpha did not come from the setups' average return, which was near zero; it depended on how the trades were weighted over time.

## Columns

| Column | What it means |
|---|---|
| Test, rules passing | How many rules in the grid passed each 1995–2014 stability test. |
| Rule | Bars, signal, filters and hold. A daily rule holds that many sessions; a weekly rule exits at the first session of the week that many weeks after the entry week. |
| Universe | ETFs: the 26 ETFs. Stocks: index members at each signal. |
| Sharpe | Mean daily return over the T-bill ÷ its standard deviation × √252, after costs. |
| Benchmark Sharpe | The same for the equal-weight hold of the universe. |
| Alpha per year | Intercept of a regression of the rule's daily excess return on the benchmark's, × 252. It is the return per year that the rule's exposure to the benchmark does not explain. |
| 95% interval | From 2,000 circular block-bootstrap resamples with 21-session blocks, refitting the regression in each. |
| Years with positive alpha | Calendar years in which the rule's excess return minus beta × the benchmark's was positive, using the 2015–2026 beta. |
| CAGR | Compound annual growth of the account, including T-bill interest on idle cash. |
| Max drawdown | Largest fall in the account from a running peak. |
| Exposure | Average share of the account invested. |
| Passed | Whether the rule passed all five holdout tests: Sharpe above the benchmark's; alpha interval above zero; positive alpha in at least 8 of 12 years; positive alpha one session late; positive alpha at twice the costs. |
| Tickers | Tickers with at least 5 signals in both periods. |
| Rank correlation | Spearman correlation between tickers' edges before and after 2015. |
| Edge | A ticker's mean daily excess return on days the rule holds it, minus its mean on all days it could be held, × 252, in points a year. |
| Signals, mean 9-week excess | Weekly buy setups on stocks, with the stock's 9-week return from entry minus the equal-weight index's over the same sessions. |

## Reproduce

```sh
pip install -r experiments/td9_scan/requirements.txt
python -m experiments.td9_scan.study development --archive <archive-dir> --fetch   # writes frozen.json; runs once
python -m experiments.td9_scan.study holdout --archive <archive-dir>               # runs once
python -m experiments.td9_scan.study survivorship --archive <archive-dir>
python -m experiments.td9_scan.study early --archive <archive-dir> --fetch         # pre-1995 check; runs once
python -m unittest experiments.td9_scan.test_study
```

`<archive-dir>` holds the S&P 500 archive from the [weekly ranking study](weekly-indicators.md), checked against its SHA-256 hashes. `--fetch` freezes the Yahoo inputs under `data/td9-scan/raw/`; `frozen.json` records their hashes, and the holdout stage refuses to run if they changed. The frozen rules are in [`frozen.json`](../../pages/research/td9-scan/frozen.json), and the code in [`experiments/td9_scan/`](../../experiments/td9_scan/).

## Limits

- **Close-only stock trading.** Stocks trade at the close the session after a signal, because the archive lacks opening prices for many delisted stocks. On ETFs, entering at the next session's open instead changed holdout alphas by at most 0.3 points.
- **Delistings.** A stock held past its last price earns nothing after it, so a final delisting return is missing.
- **Benchmarks.** The equal-weight holds rebalance daily at no cost, which flatters them slightly.
- **One amendment.** The near-miss arms were chosen after the development results, though before any holdout return was computed. The survivorship split was added after the holdout. The pre-1995 check was designed after seeing every 1995–2026 result, which is why it tests only the one rule they pointed to.
- **Index without dividends.** Before 1993 the index check uses price returns, which leave out dividends during the overlay's extra exposure. That understates its return by about the dividend yield times its 7% extra exposure, roughly 0.3 points a year.
- **Clustered signals.** Setups bunch up in broad selloffs and rallies, so signal counts overstate the independent evidence.

## Sources

- Yahoo Finance daily bars for the ETFs and the 13-week T-bill (^IRX), through December 4, 2026, and the S&P 500 index (^GSPC) from December 1927
- [S&P 500 historical dataset release](https://github.com/Johnbrick123/sp500-data/releases/tag/data) for stock prices and historical membership, through December 2, 2026
- [Bailey and López de Prado (2014)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551) for the deflated Sharpe ratio
- [Does a 9-bar TD9 trade beat buy-and-hold on S&P 500 stocks?](sp500-td9-timed.md), the survivor-biased study this one extends
