# Can published daily strategies reach a Sharpe ratio of 2?

**No. None of eight published rules, and no fixed mix of them, reached a net Sharpe ratio of 2 on January 2015 – December 2026 data.** Each rule ran with its literature parameters, chosen before any return was computed ([protocol](../sharpe-scan-protocol.md)). The best was holding bitcoin above its 50-day average, at 1.35 (95% interval 0.70 to 1.95) against 0.93 for holding bitcoin throughout. Its deflated Sharpe ratio was 0.88, below the 0.95 gate. A mix of the other rules, weighted on 1995–2014 data, had a Sharpe of 1.30 there and 0.65 afterwards, about the same as holding SPY (0.67). With weights picked on the 2015–2026 data itself, the best long-only mix reached 1.55. Only a mix that could also short some rules, fitted to the same data, passed 2 (2.26).

![Growth of $1 in each rule's net return over the T-bill, January 2015 to December 2026, on a log scale. The thick black line is the fixed mix.](../../pages/research/sharpe-scan/holdout.png)

## Holdout Sharpe ratios

Sharpe ratios use daily returns over the 13-week T-bill, annualized with √252, after the costs in the protocol. Development is 1995–2014 (or from the rule's first possible trade). The interval is a 95% circular block bootstrap with 21-session blocks. The deflated Sharpe ratio is the probability that the true Sharpe is above zero after allowing for nine trials. To pass, a rule needed a holdout Sharpe of at least 2, an interval above 1, a deflated Sharpe above 0.95 and a positive Sharpe when traded one session late. [Download every case (CSV)](../../pages/research/sharpe-scan/metrics.csv)

| Rule | Development | Holdout | 95% interval | Deflated | Before costs | 2× costs | One session late | Passed |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `overnight_spy`: SPY from close to next open | −1.16 | −1.13 | −1.60 to −0.65 | 0.00 | 0.64 | −2.89 | −1.13 | No |
| `ibs_etf`: SPY, QQQ, IWM, DIA after IBS < 0.2 | 0.78 | 0.62 | 0.16 to 1.06 | 0.07 | 0.79 | 0.44 | 0.53 | No |
| `rsi2_spy`: Connors RSI(2) on SPY | 0.82 | 0.68 | 0.25 to 1.21 | 0.12 | 0.74 | 0.63 | 0.46 | No |
| `tom_spy`: turn of the month | 0.45 | 0.31 | −0.20 to 0.81 | 0.01 | 0.37 | 0.24 | 0.37 | No |
| `vrp_svxy`: SVXY when VIX < VIX3M | 0.94 | 0.41 | −0.11 to 1.00 | 0.02 | 0.43 | 0.40 | 0.31 | No |
| `tsmom_etf`: 12-month trend on 8 ETFs | 0.80 | 0.17 | −0.35 to 0.75 | 0.00 | 0.18 | 0.16 | 0.08 | No |
| `btc_trend`: bitcoin above its 50-day average | −0.37 | 1.35 | 0.70 to 1.95 | 0.88 | 1.39 | 1.31 | 1.36 | No |
| `reversal_sp500`: weekly S&P 500 reversal | 0.63 | −0.03 | −0.61 to 0.62 | 0.00 | 0.35 | −0.40 | −0.27 | No |
| `combo`: fixed mix of the rules | 1.30 | 0.65 | 0.19 to 1.17 | 0.10 | 0.88 | 0.42 | 0.47 | No |

- **Every rule with a development history did worse on the holdout.** The mix fell from 1.30 to 0.65, trend following from 0.80 to 0.17, and the weekly reversal from 0.63 to −0.03.
- **Bitcoin's trend rule is the only one near the bar, and its evidence is the weakest.** It had 38 development sessions, so the holdout is its first real test. Its 50-day window is one of five horizons in a paper first posted in February 2018, whose bitcoin data would have covered the holdout's first years. Holding bitcoin throughout had a Sharpe of 0.93 with an 83% drawdown.
- **Costs decided the two highest-turnover rules.** Before costs, buying the close and selling the next open had a Sharpe of 0.64 and the reversal 0.35. Both lost money at 2 and 5 bp a side.
- **Trading one session late hurt the short-term rules most.** IBS dropped from 0.62 to 0.53, RSI(2) from 0.68 to 0.46 and the reversal from −0.03 to −0.27, so much of their edge sits in the first day.

## Return, risk and trading

Holdout figures, net of costs, over the T-bill. Exposure is the average gross position as a share of capital. Turnover is the traded weight per year, counting each side. The break-even cost is the cost per side that would bring the rule's return to zero.

| Rule | Excess return | Volatility | Max drawdown | Exposure | Turnover / year | Break-even cost |
|---|---:|---:|---:|---:|---:|---:|
| `overnight_spy` | −12.9% | 11.4% | 80.9% | 1.00 | 504 | 0.7 bp |
| `ibs_etf` | 5.3% | 8.7% | 11.0% | 0.19 | 75 | 9.1 bp |
| `rsi2_spy` | 4.3% | 6.3% | 11.8% | 0.12 | 18 | 26.6 bp |
| `tom_spy` | 2.2% | 7.4% | 10.7% | 0.19 | 24 | 11.3 bp |
| `vrp_svxy` | 17.1% | 41.4% | 66.3% | 0.92 | 13 | 140.5 bp |
| `tsmom_etf` | 3.7% | 21.4% | 48.8% | 3.21 | 11 | 36.1 bp |
| `btc_trend` | 64.3% | 47.7% | 57.8% | 0.57 | 18 | 357.8 bp |
| `reversal_sp500` | −0.3% | 11.8% | 46.2% | 1.00 | 89 | 4.6 bp |
| `combo` | 6.7% | 10.3% | 19.7% | 0.92 | 77 | 3.8× costs |
| SPY held throughout | 11.7% | 17.6% | 33.8% | 1.00 | 0 | — |
| Bitcoin held throughout | 61.1% | 65.5% | 83.4% | 1.00 | 0 | — |

The SVXY rule's worst day was February 5, 2018 (−32%), when the VIX more than doubled. The VIX closed above VIX3M on February 2, so the one-session lag had the rule out of SVXY for its 83% fall on February 6. Its 66% drawdown came earlier, from mid-2015 to February 2016. Trend following ran at about three times its capital, financed at the T-bill rate, to reach the paper's 40% volatility per ETF.

## By year

Net Sharpe ratio by calendar year on the holdout. A year can have a high Sharpe from a few trades. [Download every year since 1995 (CSV)](../../pages/research/sharpe-scan/yearly.csv)

| Year | overnight | IBS | RSI(2) | Month turn | SVXY | Trend | Bitcoin | Reversal | Mix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2015 | −1.66 | −0.22 | 0.96 | −0.34 | −0.03 | 0.74 | 1.37 | −1.14 | 0.03 |
| 2016 | −2.70 | 1.40 | 0.72 | −0.26 | 1.41 | −1.16 | 1.70 | −1.48 | 0.38 |
| 2017 | −1.72 | 2.18 | 2.31 | 1.36 | 2.29 | 1.77 | 2.77 | −0.52 | 2.62 |
| 2018 | −0.95 | −0.33 | −0.63 | −0.28 | −1.60 | −1.34 | −1.24 | 0.05 | −0.99 |
| 2019 | −1.00 | 0.12 | 0.25 | 0.34 | 1.38 | 0.67 | 1.34 | −0.63 | 0.64 |
| 2020 | −0.16 | 1.54 | 0.77 | 1.31 | 0.15 | −0.35 | 3.04 | 0.77 | 1.72 |
| 2021 | −0.50 | 0.67 | 1.79 | 0.25 | 1.39 | 0.38 | 1.67 | −0.87 | 0.87 |
| 2022 | −2.60 | 0.49 | −0.75 | −0.27 | −0.65 | 0.84 | −2.22 | 1.00 | 0.40 |
| 2023 | −2.54 | 0.36 | 0.44 | 0.89 | 2.00 | −0.38 | 2.44 | −0.12 | 0.98 |
| 2024 | −0.41 | 0.40 | 2.69 | −0.87 | −1.09 | 0.00 | 1.39 | 0.24 | 0.32 |
| 2025 | −1.31 | 0.77 | 1.02 | 0.05 | 0.45 | 1.01 | 0.23 | −0.21 | 0.78 |
| 2026 | −0.91 | 1.07 | 0.85 | 2.33 | −0.37 | 0.19 | 0.61 | 0.23 | 1.11 |

The mix passed 2 only in 2017, a year of unusually low volatility.

## The mix

Six rules had at least two years of development data and a positive development Sharpe. Each was weighted by the inverse of its 1995–2014 volatility, and the mix was scaled to 10% volatility on the same years; the weights were then frozen. The multipliers on each rule's returns were RSI(2) 0.54, turn of the month 0.42, IBS 0.38, reversal 0.30, trend 0.11 and SVXY 0.06. Bitcoin was left out for lack of development history, and the overnight rule for its negative development Sharpe.

The rules were barely related: the median holdout correlation between two of them was 0.13 and the highest 0.37. That is why the mix beat each of its parts on development data. It could not reach 2 on the holdout because the parts weakened after 2014, the reversal and trend rules to almost nothing.

The hindsight figures were added after the run, to bound what mixing could have done. Weights picked on the holdout itself, long only, give 1.55: half RSI(2), a quarter IBS and a sixth bitcoin. Letting some rules go short raises it to 2.26, but that is eight weights fitted to the period they are scored on.

## How the test worked

The [protocol](../sharpe-scan-protocol.md) fixed every rule, parameter, cost and gate before the run, and the results above are from that one run. Each rule sets a weight per instrument at a session's close and holds it to the next close, earning the instrument's return minus the T-bill. Idle cash earns the T-bill, so it adds nothing to excess return. The overnight rule holds SPY from each close to the next open and is charged the full day's T-bill. Bitcoin is booked on calendar days from each UTC close and compounded onto the next US session.

Costs per side: 2 bp for the ETFs, 5 bp for SVXY and S&P 500 stocks, and 10 bp for bitcoin. A trade is charged on the session after it. The one-session-late case delays every close-traded weight by one session. VIX signals always wait a session because the index settles after the ETF close.

The deflated Sharpe ratio follows [Bailey and López de Prado (2014)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551), with the variance of the nine holdout Sharpe ratios as the trial variance; the tests check it against the paper's worked example.

To reproduce, run from the repository root with the research requirements (`experiments/market_state/requirements.txt`) installed:

```sh
python -m experiments.sharpe_scan.study --archive data/sp500-source --fetch
python -m unittest experiments.sharpe_scan.test_study
```

`--fetch` downloads the Yahoo bars into `data/sharpe-scan/raw/`; later runs without it read those files. Yahoo revises its history, so compare the input hashes in [`summary.json`](../../pages/research/sharpe-scan/summary.json) before comparing results. The S&P 500 archive must match the hashes listed in [the candle study](market-state.md#reproduce-the-spike). Output goes to `data/sharpe-scan/run/`, including each rule's daily net return.

## Coverage and limits

- **A 12-year holdout is short for this question.** Over 2,999 sessions, a rule with a true Sharpe of 2 has a standard error of about 0.5, so its estimate could land anywhere from about 1 to 3. Every interval above still ends below 2, bitcoin's at 1.95.
- **Execution is idealized.** Close-traded rules assume a market-on-close fill at the price that set the signal; in practice the order goes in from a quote a few minutes earlier. The one-session-late case bounds how much that matters. Costs are flat per side, with no market impact or short-borrow fees.
- **Short histories.** SVXY started in October 2011 and switched from −1× to −0.5× the short-term VIX futures index in February 2018; the backtest trades the fund as it was. Bitcoin's development sample is 38 sessions.
- **Reversal coverage.** The archive priced 79% of each historical roster on average, so the weekly ranking covers about 400 stocks. A held stock with no later price returns 0 from its last close, which affected 0.02% of position-days.
- **Risk-free rate.** Sharpe ratios here are over the T-bill. The repository's other studies use 0%, which makes a fully invested rule look better.

## Sources

- [Cliff, Cooper and Gulen (2008)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1004081), overnight returns
- [Pagonidis (2014)](https://www.naaim.org/wp-content/uploads/2014/04/00V_Alexander_Pagonidis_The-IBS-Effect-Mean-Reversion-in-Equity-ETFs-1.pdf), internal bar strength
- Connors and Alvarez, *Short Term Trading Strategies That Work* (2008), RSI(2)
- [McConnell and Xu (2008)](https://ideas.repec.org/a/taf/ufajxx/v64y2008i2p49-64.html), turn of the month
- [Simon and Campasano (2014)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2094510), VIX futures basis
- [Moskowitz, Ooi and Pedersen (2012)](https://doi.org/10.1016/j.jfineco.2011.11.003), time-series momentum
- [Detzel, Liu, Strauss, Zhou and Zhu (2021)](https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html), bitcoin moving averages
- [Lehmann (1990)](https://academic.oup.com/qje/article-abstract/105/1/1/1928416), weekly reversal
- [Bailey and López de Prado (2014)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551), deflated Sharpe ratio
- Yahoo Finance daily bars and the S&P 500 archive described in [the candle study](market-state.md#reproduce-the-spike)
