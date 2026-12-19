# Do published stock-market strategies work after their papers?

**No. None of four strategies passed on the years after their papers' samples ended.** Scaling S&P 500 momentum to a steady 12% volatility came closest, with a net Sharpe ratio of 0.36 in 2012–2026 against 0.13 unscaled, but its interval included zero. Switching between a 2× S&P 500 fund and T-bills on the index's 200-day average compounded at 13.8% a year after 2015, against 13.9% for SPY, with a lower Sharpe ratio. Opportunistic insider trades rarely occur in S&P 500 stocks, so that rule held positions in 49 of 213 months and earned 0.12. The dividend-month rule was positive before costs and lost money after them. Every rule was fixed before any of its returns was computed ([protocol](../stock-strategies-protocol.md)).

![Growth of $1 over each strategy's test window after costs: total return for the 2× rule against SPY and holding the 2× fund, and returns over T-bills for the three long-short books, with unscaled momentum in gray.](../../pages/research/stock-strategies/test.png)

## The answer

Each strategy was scored only after its paper's sample ended, net of costs. The test statistic is the Sharpe ratio over T-bills, or for the 2× rule its Sharpe minus SPY's, because that paper claims better risk-adjusted returns than holding the index. The interval is a 95% circular block bootstrap. The p-value, the share of bootstrap draws at or below zero, is adjusted with Holm's method for the four tests. A strategy works if the adjusted p-value is below 0.05 and the statistic stays positive at twice the costs and one session late. [Download every case (CSV)](../../pages/research/stock-strategies/metrics.csv)

| Strategy | Test window | Statistic | Value | 95% interval | Holm p | 2× costs | One session late | Verdict |
|---|---|---|---:|---:|---:|---:|---:|---|
| Momentum scaled to 12% volatility | Jan 2012 – Nov 2026 | Sharpe | 0.36 | −0.11 to 0.83 | 0.24 | 0.33 | 0.34 | Failed |
| Opportunistic insider buys minus sells | Feb 2009 – Oct 2026 | Sharpe | 0.12 | −0.37 to 0.59 | 0.94 | 0.06 | 0.04 | Failed |
| 2× S&P 500 above its 200-day average | Nov 2015 – Nov 2026 | Sharpe minus SPY's | −0.12 | −0.53 to 0.27 | 1.00 | −0.12 | −0.09 | Failed |
| Predicted dividend months minus other payers | Jan 2012 – Nov 2026 | Sharpe | −0.36 | −0.82 to 0.12 | 1.00 | −0.96 | −0.48 | Failed |

- **Risk management doubled momentum's Sharpe ratio, from a low base.** Within the S&P 500, the top-minus-bottom momentum decile earned a Sharpe of 0.13 after costs in 2012–2026, and 0.36 when scaled each month to 12% volatility ([Barroso and Santa-Clara 2015](https://doi.org/10.1016/j.jfineco.2014.11.010)). That matches a public replication on Fama-French momentum (0.17 to 0.36 in 2012–2025), which the protocol listed as known. Its raw p-value was 0.06, and 0.24 after Holm's adjustment. In 2008–2011, inside the paper's sample, scaling cut the loss from a Sharpe of −0.77 to −0.41 through the 2009 momentum crash.
- **The 2× trend rule matched SPY's return with more risk.** It held the 2× fund 82% of the time and compounded at 13.8% a year with a 37% maximum drawdown, against SPY's 13.9% and 34%. The 3× version compounded at 17.7% with a 51% drawdown and the same Sharpe of 0.58. Holding the 2× fund throughout did better than either rule, at 20.8% a year, but fell 59% at its worst. Inside the paper's years, 2006–2015, the rule did beat SPY (Sharpe 0.53 against 0.41) by stepping aside in 2008.
- **Opportunistic insiders rarely buy S&P 500 stocks.** In a typical month, three members had an opportunistic purchase and 77 had an opportunistic sale, so the rule's five-stock minimum per leg kept it in cash in 164 of 213 months. The paper's long-short return was 180 basis points a month with equal weights and 82 with value weights, so its effect was larger in smaller stocks ([Cohen, Malloy and Pomorski 2012](https://doi.org/10.1111/j.1540-6261.2012.01740.x)). Its long leg alone, buying the S&P 500 members with opportunistic insider purchases, had a Sharpe of 0.42 against 0.78 for holding all members equally.
- **The dividend-month premium is smaller than its trading cost in large caps.** Before costs the long-short book had a Sharpe of 0.30; it trades 18 times its capital a year, and at 5 bp a side that turned it to −0.36. The edge would survive only below 2.3 bp a side. It also trailed T-bills in 2007–2011, inside the paper's sample.

## The 2× rule against holding

Test window, November 2015 to November 2026. CAGR includes the T-bill return earned while out of the market; Sharpe ratios are over T-bills. [Download every case (CSV)](../../pages/research/stock-strategies/metrics.csv)

| Book | CAGR | Sharpe | Volatility | Max drawdown | Time in the market |
|---|---:|---:|---:|---:|---:|
| SSO (2×) when the S&P 500 is above its 200-day average | 13.8% | 0.58 | 23.3% | 37.2% | 82% |
| UPRO (3×) under the same rule | 17.7% | 0.58 | 35.0% | 51.3% | 82% |
| SPY held | 13.9% | 0.69 | 17.8% | 33.8% | 100% |
| SSO held | 20.8% | 0.65 | 35.5% | 59.4% | 100% |

In July 2006 – October 2015, inside the paper's sample, the 2× rule compounded at 10.8% with a 39% drawdown, against SPY's 7.6% and 56%, and SSO held at 8.1% and 85%. It was out of the market from December 27, 2007 to June 1, 2009, through most of the index's 57% fall. The sell-offs after 2015 were shorter. In 2018, 2020 and 2025 the rule's last exit came after the index had fallen 8–12% from its high, a loss it bore at twice the size, and it re-entered only after the index had risen 17–36% from its low (February 2019, May 2020, May 2025).

## Long legs against owning the stocks

A long-only investor would buy only the long leg. Each long leg is shown fully invested in its stocks while the rule holds them, over T-bills, against every valid S&P 500 member held equally over the same test window.

| Long leg | Sharpe | CAGR | Volatility | Equal-weight members' Sharpe |
|---|---:|---:|---:|---:|
| Members with opportunistic insider purchases (in the market 23% of the time) | 0.42 | 6.7% | 15.0% | 0.78 |
| Members predicted to pay a dividend next month | 0.70 | 12.8% | 17.0% | 0.72 |
| Top momentum decile, scaled (1.26× capital on average) | 0.73 | 18.6% | 25.6% | 0.72 |

No long leg beat owning the members on Sharpe. The momentum leg's higher return came from its average leverage of 1.26 and its higher volatility.

## By year

Net Sharpe ratio by calendar year on each test window; a dash means the year is outside it, and a blank means the rule held nothing that year. [Download every year (CSV)](../../pages/research/stock-strategies/yearly.csv)

| Year | Scaled momentum | Insider | 2× trend | Dividend month |
|---|---:|---:|---:|---:|
| 2009 | — | 0.46 | — | — |
| 2010 | — | 0.02 | — | — |
| 2011 | — | 0.14 | — | — |
| 2012 | 0.08 | −1.49 | — | −0.73 |
| 2013 | 0.90 | −0.27 | — | −0.01 |
| 2014 | 0.42 | | — | −1.75 |
| 2015 | 1.64 | −0.04 | −5.41 | 1.33 |
| 2016 | −1.46 | 1.30 | 0.98 | −0.65 |
| 2017 | 0.60 | 0.46 | 2.81 | −0.66 |
| 2018 | 0.49 | 1.25 | −0.57 | 1.43 |
| 2019 | 0.05 | 0.51 | 1.19 | −2.04 |
| 2020 | 0.39 | 0.26 | 0.35 | 0.23 |
| 2021 | −0.62 | −0.58 | 1.96 | 0.40 |
| 2022 | 0.72 | −1.08 | −2.35 | 0.04 |
| 2023 | −0.68 | 1.30 | 0.66 | −0.35 |
| 2024 | 1.27 | 0.09 | 1.37 | −0.22 |
| 2025 | −0.04 | −1.09 | 0.70 | −0.91 |
| 2026 | 0.75 | −0.31 | 0.18 | −1.78 |

The 2× rule's 2015 covers November and December only.

Correlations of the test-window daily returns with SPY's excess return were 0.66 for the 2× rule and between −0.08 and 0.12 for the three long-short books. Scaled momentum and the insider book had a correlation of −0.31. [Download the correlations (CSV)](../../pages/research/stock-strategies/correlation.csv)

## Across this repository's stock studies

Owning the market remains the bar no stock rule has cleared here after costs. Long-only momentum and low-volatility books trailed SPY in 2015–2026 ([factor tilts](sp500-factor-tilts.md)); TD9 lost to buy-and-hold in most stocks ([TD9](sp500-td9.md)); weekly reversals and daytime reversals earned nothing ([Sharpe scan](sharpe-scan.md), [newer strategies](new-strategies.md)); and dip-buying with IBS or RSI(2) on index and sector ETFs earned Sharpe ratios of 0.5–0.7 with 12–20% of capital invested on average, level with or below holding the same ETFs. Scaled momentum is the closest to a stock-selection edge so far, at a Sharpe of 0.36 that this test could not separate from zero.

## How the test worked

The [protocol](../stock-strategies-protocol.md) fixed every rule, parameter, cost, window and gate and was committed before any of these returns was computed; the code and its tests were committed before the single run. Nothing was tuned or rerun.

- **Rules.** The 2× rule holds SSO from one close to the next when ^GSPC closed above its 200-day average, else T-bills ([Gayed and Bilello 2016](https://cmtassociation.org/wp-content/uploads/2025/08/2016-gayed-bilello.pdf)). The insider rule classifies each owner at each issuer at the start of a year as routine (a trade in the same calendar month in each of the three previous years) or opportunistic (trades in each of those years, but no such month), then each month buys the S&P 500 members with an opportunistic open-market purchase filed that month and shorts those with an opportunistic sale, needing five stocks per leg. The dividend rule buys members with an ex-dividend date 3, 6, 9 or 12 months before the coming month and shorts the other members that paid in the past year ([Hartzmark and Solomon 2013](https://doi.org/10.1016/j.jfineco.2013.02.015)). The momentum rule ranks members by their return from 12 months to 1 month ago, buys the top decile and shorts the bottom, and scales both legs by 12% ÷ the book's realized volatility over the previous six months.
- **Accounting.** Weights are set at a session's close from data through that close and held to the next close; monthly books trade at each month's last close. Long-short books hold half of capital in each leg and are self-financed. Costs per side are 2 bp for ETFs and 5 bp for stocks, with no short-borrow fee.
- **Data.** Yahoo Finance daily bars for SPY, SSO, UPRO, ^GSPC and ^IRX through November 30, 2026; the SEC's [Insider Transactions Data Sets](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets) for 2006 Q1 to 2026 Q3, 4.37 million open-market purchase and sale rows from original Form 4 filings; and the S&P 500 archive with historical membership used by [the candle study](market-state.md#reproduce-the-spike), with its cash dividends. Every file's SHA-256 hash is in [`summary.json`](../../pages/research/stock-strategies/summary.json).
- **Insider matching.** Filings name their issuer by a free-text symbol. Of 74,089 opportunistic signals in the test window (one per issuer, month and direction), 17,469 matched a member of the S&P 500 on that date, directly or through another symbol the same issuer used, so that filings under FB can match META. Per-month counts are in [`insider_months.csv`](../../pages/research/stock-strategies/insider_months.csv). The momentum ranking covered 99.3% of each roster after 2011.
- **One addition to the protocol.** 1,899 of the 4.37 million trade rows had a transaction date before 2003 or after their filing date, and were dropped as entry errors before classification.

## Reproduce

Use Python 3.13 and the S&P 500 archive from [the candle study](market-state.md#reproduce-the-spike); the command rejects a hash mismatch. The run, including the download of 83 SEC files (about 1.1 GB), took five and a half minutes.

```sh
uv run --no-project --python 3.13 --with-requirements experiments/stock_strategies/requirements.txt \
  python -m experiments.stock_strategies.study --archive data/sp500-source --fetch
uv run --no-project --python 3.13 --with-requirements experiments/stock_strategies/requirements.txt \
  python -m unittest experiments.stock_strategies.test_study
```

`--fetch` downloads the Yahoo bars and any missing SEC files into `data/stock-strategies/raw/`. Results go to `data/stock-strategies/run/`: `metrics.csv`, `yearly.csv`, `correlation.csv`, `insider_months.csv`, `daily_net.csv` and `summary.json` with the gates and input hashes.

## Coverage and limits

- **Large caps only.** The archive prices S&P 500 members, so the insider and dividend rules ran on the stocks where their papers found the smallest effects.
- **Equal weights.** The archive has no shares outstanding, so the books cannot be weighted by market value.
- **Filing timing.** A Form 4 filed after the close on a month's last session carries that session's date, so a few filings count one session early; the one-session-late case bounds this.
- **Short sales.** The long-short books pay no borrow fee; S&P 500 stocks usually borrow cheaply, but not always.
- **Fund details.** SSO and UPRO returns include their fees and financing. The rule trades at the close that set the signal.

## Sources

- [Gayed and Bilello (2016)](https://cmtassociation.org/wp-content/uploads/2025/08/2016-gayed-bilello.pdf), Leverage for the Long Run
- [Cohen, Malloy and Pomorski (2012)](https://doi.org/10.1111/j.1540-6261.2012.01740.x), Decoding Inside Information
- [Hartzmark and Solomon (2013)](https://doi.org/10.1016/j.jfineco.2013.02.015), The Dividend Month Premium
- [Barroso and Santa-Clara (2015)](https://doi.org/10.1016/j.jfineco.2014.11.010), Momentum Has Its Moments
- SEC, [Insider Transactions Data Sets](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets), 2006 Q1 – 2026 Q3
- Yahoo Finance daily bars and the S&P 500 archive described in [the candle study](market-state.md#reproduce-the-spike)
- This repository: [factor tilts](sp500-factor-tilts.md), [newer strategies](new-strategies.md), [Sharpe scan](sharpe-scan.md), [indicator review](indicator-evidence.md)
