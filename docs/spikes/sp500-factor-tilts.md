# Do momentum and low-volatility tilts beat the S&P 500?

**No.** Six long-only tilts, each holding the 50 or 100 S&P 500 members with the strongest 12–1 momentum, the lowest volatility, or the best mix of both, rebalanced monthly from one account after 5 bp a side, all failed to beat SPY on 2015–2026 data. SPY compounded at 13.2% a year with a Sharpe ratio of 0.67. The 50-stock momentum book came closest, at 12.4% with 30% more volatility. The low-volatility and combined books compounded at 9.0–10.0% without a better Sharpe ratio, and no book's edge over SPY or over the equal-weight members was distinguishable from zero. On 1970–2014 the same rules showed the textbook pattern, with momentum ahead and low volatility smoother, but none passed the same test there either. Checking the books against today's constituents only would have shown momentum beating SPY after 2015.

![Growth of $1 for the six tilts and the equal-weight members on 1970–2014, and with SPY on 2015–2026, after costs.](../../pages/research/sp500-factor-tilts/equity.png)

## The answer

Every portfolio held the members of the S&P 500 on each month-end, equally weighted, and traded at the next session's close. January 2, 2015 through December 2, 2026, after 5 bp of traded value per side. [Download every arm and cost (CSV)](../../pages/research/sp500-factor-tilts/holdout.csv)

| Portfolio | CAGR | Volatility | Sharpe | Max drawdown | Turnover a year | Return vs SPY | IR vs SPY (95% interval) | Return vs equal weight | IR vs equal weight (95% interval) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SPY | 13.2% | 17.6% | 0.67 | 33.7% | | | | | |
| Equal-weight members | 10.9% | 18.1% | 0.55 | 39.8% | 83% | −1.9% | −0.29 (−0.85 to 0.27) | | |
| Momentum, 50 stocks | 12.4% | 22.8% | 0.54 | 35.9% | 770% | +0.4% | 0.03 (−0.46 to 0.52) | +2.3% | 0.15 (−0.33 to 0.68) |
| Momentum, 100 stocks | 11.4% | 19.6% | 0.54 | 35.1% | 643% | −1.2% | −0.14 (−0.69 to 0.45) | +0.7% | 0.07 (−0.41 to 0.59) |
| Low volatility, 50 stocks | 9.2% | 14.6% | 0.53 | 35.2% | 280% | −4.1% | −0.31 (−0.88 to 0.25) | −2.1% | −0.18 (−0.74 to 0.38) |
| Low volatility, 100 stocks | 10.0% | 14.4% | 0.59 | 34.8% | 222% | −3.3% | −0.30 (−0.86 to 0.24) | −1.4% | −0.14 (−0.71 to 0.43) |
| Combined, 50 stocks | 9.0% | 15.6% | 0.49 | 34.5% | 610% | −4.1% | −0.37 (−0.94 to 0.19) | −2.2% | −0.19 (−0.77 to 0.38) |
| Combined, 100 stocks | 9.8% | 15.3% | 0.55 | 34.8% | 467% | −3.4% | −0.35 (−0.90 to 0.22) | −1.5% | −0.16 (−0.68 to 0.44) |

"Return vs" is the annualized mean of the daily difference; IR is that difference's mean divided by its standard deviation, × √252. Turnover counts buys and sells, so replacing the whole book once is 200%. Sharpe is measured over the T-bill.

- **No tilt beat the index.** Hansen's SPA test, which accounts for having tried six books, gave a p-value of 0.78 against SPY and 0.53 against the equal-weight members. Every Sharpe ratio, 0.49 to 0.59, was below SPY's, and no Sharpe difference or IR interval lay above zero. All three verdicts of the [frozen protocol](../sp500-factor-tilts-protocol.md) failed.
- **Equal weighting cost 1.9 points a year on its own.** Every tilt here is equally weighted, so this is part of each one's gap to SPY. The largest stocks led the index after 2015; on 1995–2014 the equal-weight members had beaten SPY by 2.3 points a year.
- **Momentum matched SPY's average daily return, not its growth.** The 50-stock book's daily returns averaged 0.4 points a year more than SPY's, but its 22.8% volatility cost more than that in compounding, so it ended at $4.03 per dollar against SPY's $4.37. It traded about a third of its value each way every month. Even without costs it compounded at 12.8%, below SPY.
- **Low volatility kept its risk promise and lost the return.** Its books ran at 14.4–14.6% volatility with betas of 0.57 to 0.64 against SPY, but their worst drawdowns, about 35% in March 2020, were as deep as SPY's. In calendar 2022 they lost 2–3% while SPY fell 18.2%; in 2023 they gained under 1% while SPY gained 26.2%.

## Before 2015

The same rules on February 2, 1970 through December 31, 2014, with every price after 2014 cut before anything was computed. SPY's figures cover 1995–2014, the years the archive has it. [Download (CSV)](../../pages/research/sp500-factor-tilts/development.csv)

| Portfolio | CAGR | Volatility | Sharpe | Max drawdown | Return vs equal weight | IR vs equal weight (95% interval) | Sharpe minus equal weight's (95% interval) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Equal-weight members | 12.9% | 17.2% | 0.50 | 60.2% | | | |
| Momentum, 50 stocks | 15.7% | 20.8% | 0.56 | 58.9% | +3.1% | 0.29 (−0.03 to 0.61) | +0.07 (−0.11 to 0.24) |
| Momentum, 100 stocks | 15.1% | 18.5% | 0.58 | 55.6% | +2.2% | 0.28 (−0.06 to 0.65) | +0.08 (−0.06 to 0.23) |
| Low volatility, 50 stocks | 12.3% | 11.6% | 0.62 | 42.2% | −1.3% | −0.14 (−0.45 to 0.19) | +0.13 (−0.05 to 0.32) |
| Low volatility, 100 stocks | 12.8% | 12.3% | 0.63 | 41.0% | −0.8% | −0.11 (−0.41 to 0.22) | +0.13 (−0.01 to 0.27) |
| Combined, 50 stocks | 13.5% | 13.4% | 0.63 | 38.6% | −0.1% | −0.01 (−0.34 to 0.33) | +0.14 (−0.03 to 0.32) |
| Combined, 100 stocks | 13.5% | 13.6% | 0.63 | 42.9% | −0.0% | −0.00 (−0.32 to 0.33) | +0.13 (0.00 to 0.28) |
| SPY, 1995–2014 | 9.7% | 19.7% | 0.44 | 55.2% | | | |

- **Momentum led but did not pass.** The 50-stock book beat the equal-weight members by 3.1 points a year over 45 years, and the lower end of its IR interval was −0.03. The SPA p-value across the six books was 0.14. The lead came from the 1970s (+6.2 points a year) and the 1990s (+9.9); momentum lost 4.3 points a year in the 2000s, which include its 2009 crash, and was flat in 2010–2014. [Download every period (CSV)](../../pages/research/sp500-factor-tilts/periods.csv)
- **Low volatility gave the same return with a third less risk.** The low-volatility and combined books had Sharpe ratios of 0.62–0.63 against 0.50 and drawdowns of 39–43% against 60%. Against SPY on 1995–2014, the two 100-stock books' Sharpe advantages of +0.23 and +0.25 had intervals above zero (0.01 to 0.47 and 0.04 to 0.46). That descriptive edge is what the holdout tested, and it did not hold: after 2015 their Sharpe ratios trailed SPY's by 0.08 and 0.12.

## By period

Low volatility worked until 2019 and failed after it; momentum did the reverse. Each period is a slice of the holdout replay. [Calendar-year returns (CSV)](../../pages/research/sp500-factor-tilts/yearly.csv) · [Monthly returns, 1970–2026 (CSV)](../../pages/research/sp500-factor-tilts/monthly.csv)

| Portfolio | CAGR 2015–2019 | Sharpe 2015–2019 | CAGR 2020–2026 | Sharpe 2020–2026 |
|---|---:|---:|---:|---:|
| SPY | 11.6% | 0.81 | 14.3% | 0.63 |
| Equal-weight members | 9.8% | 0.68 | 11.8% | 0.50 |
| Momentum, 50 stocks | 8.5% | 0.53 | 15.3% | 0.56 |
| Momentum, 100 stocks | 9.6% | 0.63 | 12.7% | 0.52 |
| Low volatility, 50 stocks | 11.5% | 0.97 | 7.6% | 0.35 |
| Low volatility, 100 stocks | 12.3% | 1.04 | 8.4% | 0.40 |
| Combined, 50 stocks | 10.1% | 0.75 | 8.1% | 0.37 |
| Combined, 100 stocks | 10.8% | 0.82 | 9.1% | 0.43 |

## Survivorship, delistings and data errors

| Book | Sample | CAGR, members on each date | CAGR, today's members only | Sharpe, members on each date | Sharpe, today's members only |
|---|---|---:|---:|---:|---:|
| Momentum, 50 stocks | 1970–2014 | 15.7% | 15.4% | 0.56 | 0.62 |
| Low volatility, 50 stocks | 1970–2014 | 12.3% | 13.5% | 0.62 | 0.64 |
| Combined, 50 stocks | 1970–2014 | 13.5% | 14.1% | 0.63 | 0.65 |
| Momentum, 50 stocks | 2015–2026 | 12.4% | 14.0% | 0.54 | 0.60 |
| Low volatility, 50 stocks | 2015–2026 | 9.2% | 9.5% | 0.53 | 0.55 |
| Combined, 50 stocks | 2015–2026 | 9.0% | 9.4% | 0.49 | 0.52 |

- **A backtest on today's constituents would have reversed the momentum verdict.** Picking only from the 503 stocks in the index on December 2, 2026 raised the 50-stock momentum book to 14.0% a year after 2015, above SPY's 13.2%. Before 2015 it raised every book's Sharpe ratio. [Download (CSV)](../../pages/research/sp500-factor-tilts/survivorship.csv)
- **Delisting returns are missing, and the bound is loose.** After a stock's last price the engine sold it at that price. That happened to 25 positions of the 50-stock momentum book after 2015 and 198 before. Most S&P 500 delistings are acquisitions, which end at the deal price. If every one of them had instead lost a further 30%, the average delisting loss [Shumway (1997)](https://doi.org/10.1111/j.1540-6261.1997.tb03818.x) found for failing stocks, the book would lose at most 1.3 points a year after 2015 and 2.7 before, about as much as its edge over equal weight. The low-volatility books' bounds were 0.5–0.8 points.
- **Extreme moves changed no book by more than 0.33 points a year.** The check sums each book's return on held stock-days that moved above +100% or below −60%. The largest were Moderna's +177% on August 19, 2026, on 36 times the previous week's average volume, which added 0.33 points a year to the 50-stock momentum book after 2015; and 3Com's −80% on July 28, 2000, which cost the same book 2.0% that day. That drop coincides with 3Com's distribution of its Palm shares, which the archive's adjusted close does not appear to credit.

## How the study worked

The [frozen protocol](../sp500-factor-tilts-protocol.md) fixed every rule, cost, statistic and verdict and was committed before any return was computed; the study code was committed before the development stage ran. Nothing was tuned.

- **Data.** The S&P 500 archive with historical membership used by the [weekly selection study](weekly-indicators.md), checked against the same SHA-256 hashes: daily rosters from 1970 and adjusted closes from 1968 through December 2, 2026, delisted stocks included. Its adjusted closes include dividends. SPY comes from the same archive, from 1995. The T-bill rate is Yahoo Finance's ^IRX, frozen with its hash in [`summary.json`](../../pages/research/sp500-factor-tilts/summary.json).
- **Signals.** Momentum is the return from 252 to 21 sessions before the month-end ([Jegadeesh and Titman 1993](https://doi.org/10.1111/j.1540-6261.1993.tb04702.x)). Volatility is the standard deviation of the last 252 daily returns, with at least 200 observed, the window the [S&P 500 Low Volatility Index](https://www.spglobal.com/spdji/en/documents/education/education-low-volatility-a-practitioners-guide.pdf) uses ([Ang, Hodrick, Xing and Zhang 2006](https://doi.org/10.1111/j.1540-6261.2006.00836.x); [Baker, Bradley and Wurgler 2011](https://doi.org/10.2469/faj.v67.n1.4)). The combined score averages the two percentile ranks. A stock must be a member with a close on the month-end; the ranked books also need both signals.
- **Execution.** The repository's shared-capital [portfolio engine](../../backtest/engine.py) replays each book from cash. A month-end decision trades at the next session's close, on adjusted closes, because many delisted stocks have no opening prices before 2010. Every decision re-sizes every position to its equal weight, with fractional shares, and pays 5 bp of traded value per side; 0, 10 and 20 bp are in the CSVs. Stocks that leave the index are sold at the next month-end.
- **Statistics.** IR and Sharpe-difference intervals come from 2,000 stationary-bootstrap draws (`backtest.validation`), and the SPA test from the `arch` package with 1,000 draws. Before any replay, every book was re-run on panels truncated at 8 decision dates, and no decision changed.
- **One rerun.** After the holdout ran, SPY's own rows were added to the two results tables and both stages were run again. Every other row and file came out byte-identical.

## Reproduce

Use Python 3.13 and the archive from the [weekly selection study](weekly-indicators.md#reproduce); the command rejects a hash mismatch. Each stage takes one to two minutes on a laptop, and the holdout stage refuses to run before the development stage or twice.

```sh
uv run --no-project --python 3.13 --with-requirements experiments/factor_tilts/requirements.txt \
  python -m experiments.factor_tilts.study development --archive data/sp500-source --fetch
uv run --no-project --python 3.13 --with-requirements experiments/factor_tilts/requirements.txt \
  python -m experiments.factor_tilts.study holdout --archive data/sp500-source
uv run --no-project --python 3.13 --with-requirements experiments/factor_tilts/requirements.txt \
  python -m unittest discover -s experiments/factor_tilts -t .
```

Results go to `data/factor-tilts/`. `holdout.csv` and `development.csv` have one row per book and cost, with the statistics against SPY (`spy_` columns) and the equal-weight members (`ew_`); `periods.csv`, `yearly.csv` and `monthly.csv` split the 5 bp returns; `survivorship.csv` has the today's-members books; `summary.json` has the SPA tests, the verdicts and the input hashes. ^IRX is fetched again with `--fetch`, so compare its hash before comparing numbers.

## Coverage and limits

- **Equal weights only.** The archive has no shares outstanding, so the books cannot be weighted by market value as SPY is. A cap-weighted version would separate the signals from equal weighting, but it needs another data source and a fresh sample: this holdout is used up.
- **No profitability.** The archive has no fundamentals, and nothing links its delisted stocks to a fundamentals source.
- **Flat costs.** 5 bp a side is realistic for S&P 500 stocks today. Commissions were fixed until 1975 and spreads were wider for decades after, so the development returns are optimistic, most of all for momentum's 770% a year.
- **Archive quality.** The archive uses vendor ticker aliases rather than stable identifiers, carries no delisting returns, and may miss spin-off credits such as 3Com's. Fills are at the close on adjusted prices, with no market impact.
- **The factors were not new to this repository.** The [indicator review](indicator-evidence.md) had already computed the long-short momentum and low-beta factors after 2015, and the [weekly selection study](weekly-indicators.md) had compared weekly momentum picks with the equal-weight members. The protocol lists what was known.
- **Taxes and fees.** Momentum's turnover realizes short-term gains every year. SPY's 0.0945% expense ratio is in its price; the books pay no management fee.

## Sources

- S&P 500 historical dataset [release](https://github.com/Johnbrick123/sp500-data/releases/tag/data): prices and historical membership, through December 2, 2026
- Yahoo Finance: 13-week T-bill (^IRX)
- Hansen (2005), [A Test for Superior Predictive Ability](https://doi.org/10.1198/073500105000000063)
- This repository: [indicator review](indicator-evidence.md), [weekly selection](weekly-indicators.md), [TD9 scan](td9-scan.md), [portfolio engine](../../backtest/)
