# Can an optimizer find a TD9 rule that beats buy-and-hold?

**Not convincingly.** The 9-bar TD9 strategy was turned into eight parameters and searched with an optimizer on 1995–2018 data, at a portfolio beta between 0.8 and 1.2. All three objectives picked the same kind of rule: weekly bars, ignore buy signals, hold most of the stock, and cut the position for a few months after each sell signal. On 2019–2026, which the search never scored, those rules beat buy-and-hold on Sharpe (0.93–0.98 against 0.92) and Sortino (1.31–1.40 against 1.29), with lower return (16.0–16.7% against 18.5% a year) and smaller drawdowns. A plain 80% stock position re-sized once a year, with no TD9 signal at all, did as well on 1995–2018. It also matched the rules on the half of the stocks the search did not use, and came close on 2019–2026. Most of the improvement is that re-sizing, not the signal.

## The parameters

Every strategy from the [9-bar study](sp500-td9-timed.md) is a point in this space. Long, short, long-short, step aside and buy-and-hold were seeded into the search as its first trials.

| Kind | Parameter | Range | Meaning |
|---|---|---|---|
| 0/1 | Weekly bars | 0 or 1 | 0 = daily bars, 1 = weekly bars |
| 0/1 | Trade buy signals | 0 or 1 | Act on TD9 buy signals |
| 0/1 | Trade sell signals | 0 or 1 | Act on TD9 sell signals |
| Bars | Hold after a buy signal | 1–26 | How long the buy-signal position lasts |
| Bars | Hold after a sell signal | 1–26 | How long the sell-signal position lasts |
| Size | Position between trades | 0 to 1.5× equity | 0 is cash, 1 is fully in the stock |
| Size | Position after a buy signal | 0 to 3× | Above 1× borrows |
| Size | Position after a sell signal | −3 to 1× | Below 0 is a short |

A TD9 buy signal is nine bars in a row that each close below the close four bars earlier; a sell signal is nine in a row above it. Positions change at the next bar’s open, are sized from the account’s equity at that moment, and are not adjusted while held. Borrowing costs 5% a year; each fill pays a $1 fee and $0.01 slippage per share.

## How the search worked

- **Portfolio.** Each of the 503 current S&P 500 stocks gets its own account with the same starting capital, and the portfolio is the sum of the accounts, never rebalanced. The benchmark holds each stock’s total return the same way. Alpha and beta are measured against it, and alpha is shown in percent per year.
- **Training data.** The search sees 1995 through December 31, 2018, and a seeded random half of the stocks (half A, 240 stocks with enough history). Each trial replays all of them, about one second per trial on 10 processes.
- **Optimizer.** [Optuna](https://optuna.org/)’s TPE sampler models which parameter values score well and proposes the next trial; it handles the 0/1, whole-number and continuous parameters together. 300 trials, seed 7.
- **Constraints, for every objective.** Portfolio beta between 0.8 and 1.2, and at most 1% of the stock accounts wiped out. Without the beta limit, every objective chose a 5% stock position: Sharpe and Sortino barely change when you hold less of the stock, while the drawdown shrinks.
- **Checks after the winner was frozen.** The winner was written to disk first. It was then replayed on the other half of the stocks (half B) over 1995–2018, and on all stocks over January 2, 2019 to December 2, 2026. The winner’s Sharpe was deflated for 300 trials ([Bailey and López de Prado](https://doi.org/10.3905/jpm.2014.40.5.094)), and each parameter was nudged to see whether the result sits on a spike.

| Objective | What it maximizes | Extra limit |
|---|---|---|
| Sortino | Portfolio Sortino | Drawdown at most 45% |
| Alpha | Portfolio alpha per year | Drawdown at most 45% |
| Weighted | CAGR + Sharpe + Sortino + alpha − 2 × drawdown − wiped-out share, each divided by buy-and-hold’s value (alpha by its CAGR); buy-and-hold scores 1 | — |

The constrained runs first used a 40% drawdown limit. No trial met it at a beta of 0.8 or more, because the closest came in at 40.3%. The limit was raised to 45%, just under the total-return benchmark’s 48% over the same years. Earlier versions of the search also printed 2019–2026 results while the method was being fixed. Those versions averaged the stock accounts’ returns daily, which let nearly wiped-out leveraged accounts dominate, and had no beta limit. So the holdout was seen before the final method was settled.

## What the optimizer chose

| Objective | Bars | Buy signals | Sell signals | Between trades |
|---|---|---|---|---|
| Sortino | Weekly | Ignored | Hold 0.65× for 13 weeks | 0.90× |
| Alpha | Weekly | Ignored | Hold −0.15× (small short) for 7 weeks | 1.00× |
| Weighted | Weekly | Ignored | Hold 0.90× for 24 weeks | 0.80× |

All three hold most of the stock and reduce the position after nine weeks of rising closes. None trades buy signals: at a beta of 0.8 or more, adding to positions after a fall did not help. None uses leverage.

## Results

On 2019–2026, all stocks, compared with buy-and-hold and with plain stock positions that use no signal:

| Strategy | CAGR | Sharpe | Sortino | Alpha per year | Beta | Max drawdown |
|---|---:|---:|---:|---:|---:|---:|
| Sortino winner | 16.66% | 0.98 | 1.40 | +1.11% | 0.80 | 29.84% |
| Alpha winner | 16.50% | 0.96 | 1.38 | +1.07% | 0.79 | 31.21% |
| Weighted winner | 15.95% | 0.93 | 1.31 | +0.16% | 0.82 | 32.44% |
| Buy-and-hold | 18.45% | 0.92 | 1.29 | −0.12% | 0.97 | 36.91% |
| 80% stock, never re-sized | 16.07% | 0.91 | 1.29 | −0.17% | 0.84 | 31.39% |
| 80% stock, re-sized yearly | 15.72% | 0.96 | 1.35 | +0.59% | 0.78 | 30.51% |
| 90% stock, re-sized yearly | 17.40% | 0.94 | 1.33 | +0.33% | 0.88 | 33.99% |
| 80% stock, re-sized quarterly | 15.59% | 0.96 | 1.35 | +0.58% | 0.77 | 30.71% |

Sortino on 1995–2018, on the stocks the search used (half A) and the ones it did not (half B):

| Strategy | Half A | Half B | 2019–2026, all stocks |
|---|---:|---:|---:|
| Sortino winner | 1.241 | 1.187 | 1.401 |
| Alpha winner | 1.241 | 1.054 | 1.385 |
| Weighted winner | 1.246 | 1.220 | 1.311 |
| Buy-and-hold | 1.210 | 1.189 | 1.294 |
| 80% stock, re-sized yearly | 1.249 | 1.221 | 1.350 |

- **The rebalancing control explains most of it.** “Re-sized yearly” resets the stock position to 80% of the account each year, which trims after rallies just as the winners do after sell signals. On 1995–2018 it had a higher Sortino than every winner on both halves of the stocks. On 2019–2026 the Sortino and alpha winners came out ahead of it (Sortino 1.38–1.40 against 1.35), a gap within the spread between the halves.
- **The alpha winner did not carry over to other stocks.** Its alpha was +0.76% a year on half A and −0.42% on half B, and only 4 of 11 neighbouring settings met the constraints.
- **The deflated Sharpe tests were not passed.** After allowing for 300 trials, the probability that each winner’s Sharpe beats chance was 0.83 (Sortino), 0.87 (alpha) and 0.88 (weighted), short of the usual 0.95.
- **The Sortino winner is stable in its holds.** Moving the 13-week hold by up to 2 weeks changed its training Sortino by at most 0.004; three of four 0.25× size changes moved its beta or drawdown outside the limits.

The weekly long rule from the 9-bar study (buy on a weekly buy signal, sell 9 weeks later, cash otherwise) had the best 2019–2026 Sortino of any setting evaluated there, 1.85, but a beta of 0.10 and a CAGR of 3.42%. The beta limit kept it out of the search results.

## Columns

| Column | What it means |
|---|---|
| Kind, Parameter, Range, Meaning | A strategy parameter, the values the search could give it, and what it controls. 0/1 parameters switch a feature off or on; sizes are multiples of the account’s equity. |
| Objective, What it maximizes, Extra limit | The score each search maximized on half A over 1995–2018, and its limits beyond the beta band and wipe-out cap that all three share. |
| Bars, Buy signals, Sell signals, Between trades | The winner’s choices: daily or weekly bars; the position and hold after each kind of signal (“Ignored” means no trade); the position the rest of the time. |
| Strategy | The row’s rule. Winners are named by objective; “80% stock, re-sized yearly” holds 80% of the account in the stock and resets it to 80% every 52 weeks, with no signal. |
| CAGR | Compound annual growth rate of the portfolio: (ending value ÷ starting value) ^ (1 ÷ years) − 1. |
| Sharpe | Mean daily portfolio return ÷ standard deviation of daily returns × √252, with a 0% risk-free rate. |
| Sortino | Mean daily return ÷ downside deviation × √252. Downside deviation is the root mean square of daily returns with gains counted as zero, so only losses count as risk. |
| Alpha per year | Annual return that beta does not explain: 252 × (mean daily return − beta × mean benchmark return), in percent. The benchmark is buy-and-hold of the same stocks with dividends reinvested, held the same way as the portfolio. |
| Beta | Covariance of the portfolio’s daily returns with the benchmark’s ÷ the benchmark’s variance. 1 moves one for one with it; 0.8 moves 80% as much. |
| Max drawdown | Largest fall in portfolio value from a running peak, as a share of that peak. |
| Half A, Half B | Sortino over 1995–2018 on the random half of the stocks the search used (A) and on the other half (B). |
| 2019–2026, all stocks | Sortino from January 2, 2019 to December 2, 2026 on every stock, which the search never scored. |

Each run’s full report has the same statistics for every setting checked, the neighbour check, the best 20 trials and a definition of every column.

## Reports and downloads

| Objective | Full report | Every trial | Checks on half B and 2019–2026 | Neighbour check | Summary |
|---|---|---|---|---|---|
| Sortino | [Report](../../pages/research/sp500-td9-optimizer/sortino/report.html) | [CSV](../../pages/research/sp500-td9-optimizer/sortino/trials.csv) | [CSV](../../pages/research/sp500-td9-optimizer/sortino/evaluation.csv) | [CSV](../../pages/research/sp500-td9-optimizer/sortino/stability.csv) | [JSON](../../pages/research/sp500-td9-optimizer/sortino/summary.json) |
| Alpha | [Report](../../pages/research/sp500-td9-optimizer/alpha/report.html) | [CSV](../../pages/research/sp500-td9-optimizer/alpha/trials.csv) | [CSV](../../pages/research/sp500-td9-optimizer/alpha/evaluation.csv) | [CSV](../../pages/research/sp500-td9-optimizer/alpha/stability.csv) | [JSON](../../pages/research/sp500-td9-optimizer/alpha/summary.json) |
| Weighted | [Report](../../pages/research/sp500-td9-optimizer/weighted/report.html) | [CSV](../../pages/research/sp500-td9-optimizer/weighted/trials.csv) | [CSV](../../pages/research/sp500-td9-optimizer/weighted/evaluation.csv) | [CSV](../../pages/research/sp500-td9-optimizer/weighted/stability.csv) | [JSON](../../pages/research/sp500-td9-optimizer/weighted/summary.json) |

Rates in the CSV files are decimals: 0.0111 is 1.11%. The first attempts with a 40% drawdown limit had no feasible trial; they are not published.

## Reproduce

```sh
python3 -m pip install -r optimizer/requirements.txt
python3 -m optimizer timed <snapshot> --output-dir <dir> --objective constrained --maximize sortino \
  --max-drawdown 0.45 --trials 300 --seed 7
python3 -m optimizer timed <snapshot> --output-dir <dir> --objective constrained --maximize alpha \
  --max-drawdown 0.45 --trials 300 --seed 7
python3 -m optimizer timed <snapshot> --output-dir <dir> --objective weighted --trials 300 --seed 7
```

Each run takes 5–9 minutes on 10 cores and writes `report.html` beside its CSV files; `python3 -m optimizer report <dir> --site-root ../../../` renders it for the site. The code is in [`optimizer/timed.py`](../../optimizer/timed.py) and [`optimizer/timed_report.py`](../../optimizer/timed_report.py).

## Limits

- **Survivorship.** The roster is the stocks in the S&P 500 on December 2, 2026, replayed backward, including over 2019–2026. Stocks that fell out of the index are missing.
- **No shared cash.** Each stock has its own account; the portfolio adds them up without moving money between them.
- **Controls added after the search.** The re-sized positions were not part of the parameter space. They were added to the evaluation after the winners were known, as the plainest rule that trims after rallies; rerunning the searches with them reproduced every trial exactly.
- **Seen holdout.** As noted above, 2019–2026 results from earlier versions of the method were visible before the final runs.

## Sources

- [State Street SPY holdings](https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy) and [S&P DJI’s TECH effective-date notice](https://press.spglobal.com/2026-12-01-Rocket-Companies-Set-to-Join-S-P-500) for the roster
- [S&P 500 historical dataset release](https://github.com/Johnbrick123/sp500-data/releases/tag/data) for price history and the SPY session calendar
- [Optuna](https://optuna.org/) for the TPE sampler
