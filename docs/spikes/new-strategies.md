# Which newer strategies still work out of sample?

**One of six passed. Holding ether only while it closed above its 50-day average had a net Sharpe ratio of 0.96 from December 2017 to November 2026, against 0.50 for holding ether throughout, and cut the worst drawdown from 94% to 58%.** Holding a 7–10-year Treasury ETF (IEF) over the last three sessions of each month came next: a Sharpe of 0.73 since 2019, while holding IEF lost money. It missed the multiple-testing bar by the narrowest possible margin. A 2025 rule that front-runs 60/40 rebalancing earned a Sharpe of 0.11 after its paper's sample. IBS and RSI(2) on sector ETFs stayed positive but trailed holding the sectors, and the S&P 500 daytime-reversal deciles earned nothing. Each strategy was tested only on data its authors had not used, or on instruments it had never been run on, with every rule fixed before any of its returns was computed ([protocol](../new-strategies-protocol.md)).

![Growth of $1 in excess of T-bills for each strategy over its own test window, after costs, with holding the same instruments in gray for the four timing rules.](../../pages/research/new-strategies/test.png)

## The answer

Sharpe ratios are on daily returns in excess of the 13-week T-bill, net of costs, over each strategy's own test window, which ends on November 30, 2026. The interval is a 95% circular block bootstrap; the p-value is the share of bootstrap draws at or below zero, adjusted with Holm's method for the six tests. A strategy *works* if its adjusted p-value is below 0.05, it stays positive at twice the costs and one session late, and a timing rule beats holding what it trades. It is *promising* if it passes all of that except the adjustment, with its unadjusted interval above zero. [Download every case (CSV)](../../pages/research/new-strategies/metrics.csv)

| Strategy | Test window | Net Sharpe | 95% interval | Holm p | 2× costs | One session late | Holding the same | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Ether above its 50-day average | Dec 2017 – Nov 2026 | 0.96 | 0.20 to 1.60 | 0.042 | 0.93 | 1.02 | 0.50 | Works |
| IEF over each month's last 3 sessions | Jan 2019 – Nov 2026 | 0.73 | 0.10 to 1.36 | 0.050 | 0.53 | 0.51 | −0.23 | Promising |
| RSI(2) on 9 sector ETFs | Jan 2015 – Nov 2026 | 0.52 | 0.05 to 1.09 | 0.058 | 0.45 | 0.51 | 0.63 | Failed |
| IBS on 9 sector ETFs | Jan 2015 – Nov 2026 | 0.48 | −0.06 to 0.95 | 0.11 | 0.26 | 0.46 | 0.63 | Failed |
| Front-running 60/40 rebalancers | Mar 2023 – Nov 2026 | 0.11 | −0.83 to 0.98 | 0.80 | −0.17 | 0.06 | — | Failed |
| S&P 500 daytime-reversal deciles | Jan 2018 – Nov 2026 | −0.02 | −0.63 to 0.63 | 0.80 | −0.20 | −0.06 | — | Failed |

- **Ether's trend rule worked on a coin it was never tested on.** It is the bitcoin rule from [Detzel et al. (2021)](https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html), which had the highest Sharpe in the [Sharpe scan](sharpe-scan.md), carried over unchanged. It held ether about half the time, paid 1.8% a year in costs, and earned a positive Sharpe in eight of nine years; 2022 was the exception (−0.68). Its best years, 2020 and 2021 (2.24 and 1.52), carry much of the total. Ether and bitcoin move together, so this extends the bitcoin result rather than confirming it independently.
- **Month-end Treasuries earned their return in 14% of the sessions.** The rule held IEF for three sessions a month and earned 1.8% a year over T-bills at 2.4% volatility, while holding IEF throughout lost 1.7% a year through the 2020–2023 bond sell-off. Seven of its eight years were positive. Its raw p-value was 0.010, 20 of 2,000 bootstrap draws; Holm's adjustment multiplied it by five to exactly 0.050, and the bar was below 0.05. One draw fewer at or below zero would have passed it.
- **The rebalancing rule replicated, then faded.** On ETFs in the paper's own years it had a gross Sharpe of 0.94, close to the 1.11 the paper reports with futures. After the paper's sample ended it earned 0.40 before costs and 0.11 after, and lost money at twice the costs. 44 months is short: the interval reaches 0.98, so a true Sharpe near the paper's is not ruled out, but nothing here supports it.
- **Liquidity provision on sector ETFs still paid, but less than owning the sectors.** IBS and RSI(2) had 20% and 12% of capital invested on average and earned Sharpe ratios of 0.48 and 0.52, below the 0.63 of holding the nine sectors. In 1999–2014 both beat holding (0.80 and 0.61 against 0.37), which was a period with two bear markets. RSI(2)'s interval stays above zero.
- **Daytime reversals did not predict large-cap returns.** The deciles earned a Sharpe of 0.10 in 2010–2017, inside the paper's own sample, and −0.02 after it. The paper's 0.92% a month came from all US stocks, small ones included.

## Return, risk and trading

Test windows, net of costs, over the T-bill. Exposure is the average gross position as a share of capital. Turnover is the traded weight per year, counting each side. The break-even cost is the cost per side that would erase the return before costs.

| Strategy | Excess return | Volatility | Max drawdown | Exposure | Turnover / year | Break-even cost |
|---|---:|---:|---:|---:|---:|---:|
| Ether above its 50-day average | 55.2% | 57.6% | 57.6% | 0.51 | 18 | 313 bp |
| Ether held throughout | 41.4% | 83.3% | 93.6% | 1.00 | 0 | — |
| IEF over each month's last 3 sessions | 1.8% | 2.4% | 3.1% | 0.14 | 24 | 9.4 bp |
| IEF held throughout | −1.7% | 7.1% | 29.5% | 1.00 | 0 | — |
| RSI(2) on 9 sector ETFs | 2.2% | 4.3% | 12.0% | 0.12 | 16 | 16 bp |
| IBS on 9 sector ETFs | 3.5% | 7.3% | 15.4% | 0.20 | 80 | 6.4 bp |
| 9 sector ETFs held throughout | 10.5% | 16.6% | 36.9% | 1.00 | 0 | — |
| Front-running 60/40 rebalancers | 0.6% | 5.6% | 7.7% | 0.53 | 80 | 2.8 bp |
| S&P 500 daytime-reversal deciles | −0.1% | 5.9% | 23.0% | 1.00 | 21 | 4.5 bp |

Excess returns are arithmetic means of daily returns × 252. Compounded, $1 in ether's rule grew to $31.5 over T-bills (47% a year) and $1 held in ether to $1.78 (7% a year).

The two survivors are barely related to the stock market or to each other. On their test windows, the daily correlation with SPY's excess return was 0.13 for ether's rule and 0.02 for month-end Treasuries, and 0.00 between them. IBS and RSI(2) on sectors had correlations of 0.60 and 0.45 with SPY. [Download the correlations (CSV)](../../pages/research/new-strategies/correlation.csv)

## Before the test windows

The same rules on the years before each test window: the papers' own samples for the rebalancing, month-end Treasury and daytime-reversal rules, and 1999–2014 for the sector rules. These are replication checks, not tests.

| Strategy | Window | Net Sharpe | Before costs | One session late | Holding the same | Paper |
|---|---|---:|---:|---:|---:|---|
| IEF over each month's last 3 sessions | Aug 2002 – Dec 2018 | 0.83 | 1.03 | 0.47 | 0.55 | About 1 (Treasury notes, 1990–2018) |
| Front-running 60/40 rebalancers | Aug 2002 – Mar 17, 2023 | 0.74 | 0.94 | −0.19 | — | 1.11 (futures, 1997–2023) |
| IBS on 9 sector ETFs | Jan 1999 – Dec 2014 | 0.80 | 1.00 | 0.22 | 0.37 | — |
| RSI(2) on 9 sector ETFs | Oct 1999 – Dec 2014 | 0.61 | 0.68 | 0.68 | 0.37 | — |
| S&P 500 daytime-reversal deciles | Jan 2010 – Dec 2017 | 0.10 | 0.41 | 0.04 | — | 0.92% a month, all US stocks |

- **The ETF versions match the papers where they should.** IEF's month-end Sharpe of about 1 before costs and the rebalancing rule's 0.94 are close to the published figures, so the test windows measure the rules as published rather than a broken copy.
- **The rebalancing rule's edge lives in the first session.** Applied one session late it lost money even in the paper's own years, so the rule needs a market-on-close order sized from prices a few minutes before the close.

## By year

Net Sharpe ratio by calendar year in each test window; a dash means the year is outside it. [Download every year (CSV)](../../pages/research/new-strategies/yearly.csv)

| Year | Ether trend | Month-end IEF | RSI(2) sectors | IBS sectors | Rebalancing | Daytime reversal |
|---|---:|---:|---:|---:|---:|---:|
| 2015 | — | — | 0.73 | −0.09 | — | — |
| 2016 | — | — | 1.57 | 1.07 | — | — |
| 2017 | — | — | 2.16 | 1.10 | — | — |
| 2018 | 0.17 | — | −0.93 | −0.99 | — | 0.79 |
| 2019 | 0.49 | 1.64 | 1.10 | −0.20 | — | −0.14 |
| 2020 | 2.24 | 1.85 | −0.16 | 1.91 | — | 0.35 |
| 2021 | 1.52 | 0.11 | 1.44 | 0.74 | — | 0.30 |
| 2022 | −0.68 | 0.97 | −0.25 | 0.49 | — | 0.58 |
| 2023 | 1.23 | 0.08 | 0.41 | −0.29 | 0.79 | −1.47 |
| 2024 | 0.44 | 0.94 | 0.33 | 1.40 | 0.46 | −0.96 |
| 2025 | 1.57 | 1.34 | 1.89 | 0.08 | 0.03 | −1.73 |
| 2026 | 0.77 | −0.60 | 1.66 | 0.71 | −0.67 | 1.20 |

2023 for the rebalancing rule starts on March 20, and 2026 ends on November 30.

## Using the two survivors

- **Ether's trend rule.** At each UTC daily close, hold ether (or a spot ether ETF) if the close is above the average of the last 50 closes, otherwise hold cash. Expect long flat spells and a drawdown above 50% even with the rule. Its Sharpe of 0.96 is below bitcoin's 1.35 under the same rule in 2015–2026. A later test did not find the same edge on [other coins](crypto-trend.md).
- **Month-end Treasuries.** Buy IEF at the close four sessions before the month's last session and sell at the last session's close. The return is about 2% a year over T-bills, uncorrelated with stocks, and it fits a bond or cash sleeve better than a stand-alone account.
- **What not to take from this.** Neither result is a forecast. Each rests on one test window of eight to nine years; one cleared the multiple-testing bar with an adjusted p-value of 0.042 and the other missed it by one bootstrap draw. The next evidence is the months after November 2026.

## How the test worked

The [protocol](../new-strategies-protocol.md) fixed every rule, parameter, cost, window and gate and was committed before any of these returns was computed; the code and its tests were committed before the single run. Nothing was tuned, and nothing was rerun.

- **Why these six.** The [indicator review](indicator-evidence.md) and later studies found that most classic signals faded after 2015, while short-horizon liquidity provision on index ETFs and bitcoin's trend still earned something here. Newer papers attribute predictable returns to institutional flows: month-end rebalancing of balanced funds ([Harvey, Mazzoleni and Melone 2025](https://www.nber.org/papers/w33554)) and month-end demand for Treasuries ([Hartley and Schwarz 2019](https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf)). The FOMC-cycle and Treasury-auction effects were left out because published tests after their samples already found them gone or tiny. The protocol lists what was known in advance about each candidate.
- **Rules.** The rebalancing rule simulates 60/40 SPY/IEF portfolios that rebalance when their equity weight drifts past a band (26 bands from 0% to 2.5%, averaged) or at each month-end. It holds SPY long and IEF short in weight ½ × (−band drift ÷ 1.5% + *M*), where *M* is the sign of the month-end portfolio's drift, reversed, on the month's last five sessions, the sign that drift had four sessions earlier on the next month's first session, and 0 otherwise. The daytime-reversal rule ranks S&P 500 members each month by the share of days with a positive overnight and a negative daytime return, relative to their previous 12 months ([Akbas, Boehmer, Jiang and Koch 2022](https://doi.org/10.1016/j.jfineco.2021.09.019)). IBS buys a ninth of capital in each sector ETF at a close in the bottom fifth of the day's range ([Pagonidis 2014](https://www.naaim.org/wp-content/uploads/2014/04/00V_Alexander_Pagonidis_The-IBS-Effect-Mean-Reversion-in-Equity-ETFs-1.pdf)); RSI(2) buys when the 2-day RSI is below 10 above the 200-day average and sells above the 5-day average (Connors and Alvarez 2008).
- **Accounting.** Weights are set at a session's close from data through that close and held to the next close. Long-only rules earn returns over the T-bill; long-short books are self-financed. Costs per side are 2 bp for ETFs, 5 bp for S&P 500 stocks and 10 bp for ether, with no borrow fee. Ether trades on calendar days from each UTC close, and its returns are compounded onto the next US session.
- **Data.** Yahoo Finance daily bars for SPY, IEF, ETH-USD, ^IRX and the nine original Select Sector SPDRs through November 30, 2026, frozen with SHA-256 hashes in [`summary.json`](../../pages/research/new-strategies/summary.json), and the S&P 500 archive with historical membership used by [the candle study](market-state.md#reproduce-the-spike). The archive is missing 14% to 47% of its opening prices in each year from 1995 to 2007, so the daytime-reversal rule reads from 2008 and ranks from 2009; after 2017 it ranked 99.6% of each month's roster on average.

## Reproduce

Use Python 3.13 and the S&P 500 archive from [the candle study](market-state.md#reproduce-the-spike); the command rejects a hash mismatch. The run takes about ten seconds.

```sh
uv run --no-project --python 3.13 --with-requirements experiments/new_strategies/requirements.txt \
  python -m experiments.new_strategies.study --archive data/sp500-source --fetch
uv run --no-project --python 3.13 --with-requirements experiments/new_strategies/requirements.txt \
  python -m unittest experiments.new_strategies.test_study
```

`--fetch` downloads the Yahoo bars into `data/new-strategies/raw/`; later runs without it read those files. Yahoo revises its history, so compare the input hashes in `summary.json` before comparing numbers. Results go to `data/new-strategies/run/`: `metrics.csv` (every strategy, window and case), `yearly.csv`, `correlation.csv`, `daily_net.csv` and `summary.json` with the gates.

## Coverage and limits

- **Short test windows.** Over 3.7 to 12 years, the 95% intervals above run from ±0.5 to ±0.9 around each Sharpe ratio. The rebalancing rule's 44 months cannot separate a dead edge from a weakened one.
- **Proxies for futures.** The rebalancing and Treasury papers use futures and individual Treasury notes; SPY and IEF stand in for them, with dividends and coupons in their returns.
- **Execution.** Close-traded rules assume a fill at the close that set the signal; the one-session-late case bounds what a delay costs. Costs are flat per side, with no market impact, short-borrow fee or taxes.
- **Ether's history.** Yahoo's ether series starts in November 2017, so the rule has no earlier window. The years include the 2020–2021 boom and the 2022 collapse.
- **Daytime reversals in large caps only.** The paper's universe included small stocks, where the effect may be stronger. Missing opens excluded some delisted names from the ranking.

## Sources

- [Harvey, Mazzoleni and Melone (2025)](https://www.nber.org/papers/w33554), The Unintended Consequences of Rebalancing, version of December 15, 2025
- [Hartley and Schwarz (2019)](https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf), Predictable End-of-Month Treasury Returns
- [Akbas, Boehmer, Jiang and Koch (2022)](https://doi.org/10.1016/j.jfineco.2021.09.019), Overnight Returns, Daytime Reversals, and Future Stock Returns
- [Detzel, Liu, Strauss, Zhou and Zhu (2021)](https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html), bitcoin moving averages
- [Pagonidis (2014)](https://www.naaim.org/wp-content/uploads/2014/04/00V_Alexander_Pagonidis_The-IBS-Effect-Mean-Reversion-in-Equity-ETFs-1.pdf), internal bar strength; Connors and Alvarez, *Short Term Trading Strategies That Work* (2008), RSI(2)
- [Federal Reserve (2026)](https://www.federalreserve.gov/econres/feds/files/2026023pap.pdf) on the FOMC cycle after 2016; [Fleming, Liu and Nguyen (2026)](https://www.newyorkfed.org/research/staff_reports/sr1188) on Treasury auction price pressure
- Yahoo Finance daily bars and the S&P 500 archive described in [the candle study](market-state.md#reproduce-the-spike)
- This repository: [Sharpe scan](sharpe-scan.md), [indicator review](indicator-evidence.md)
