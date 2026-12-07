# Can an optimizer find a TD9 rule that beats buy-and-hold?

**No.** The 9-bar TD9 strategy was turned into ten parameters, including a switch to re-size a plain stock position on a schedule, and searched with an optimizer on 1995–2018 data at a portfolio beta between 0.8 and 1.2. The best TD9 rule beat the best rule with no signal by 0.008 in training Sortino (1.244 against 1.236). It then lost to that signal-free rule on the half of the stocks the search did not use (1.195 against 1.202) and on 2019–2026 (1.31 against 1.35). After allowing for 300 trials, the probability that the winners’ Sharpe beats chance was 0.47–0.76, short of the usual 0.95. A first search without the re-sizing switch looked better on 2019–2026, but a plain 80% position re-sized yearly matched it on 1995–2018, which is why re-sizing was added.

## The parameters

Every strategy from the [9-bar study](sp500-td9-timed.md) is a point in this space. Long, short, long-short, step aside, buy-and-hold and four signal-free stock positions were seeded into the search as its first 14 trials.

| Kind | Parameter | Range | Meaning |
|---|---|---|---|
| 0/1 | Weekly bars | 0 or 1 | 0 = daily bars, 1 = weekly bars |
| 0/1 | Trade buy signals | 0 or 1 | Act on TD9 buy signals |
| 0/1 | Trade sell signals | 0 or 1 | Act on TD9 sell signals |
| 0/1 | Re-size on a schedule | 0 or 1 | Reset the position to its target every few weeks, so it does not drift with the price |
| Bars | Hold after a buy signal | 1–26 | How long the buy-signal position lasts |
| Bars | Hold after a sell signal | 1–26 | How long the sell-signal position lasts |
| Weeks | Weeks between re-sizings | 1–52 | Only when re-sizing is on |
| Size | Position between trades | 0 to 1.5× equity | 0 is cash, 1 is fully in the stock |
| Size | Position after a buy signal | 0 to 3× | Above 1× borrows |
| Size | Position after a sell signal | −3 to 1× | Below 0 is a short |

A TD9 buy signal is nine bars in a row that each close below the close four bars earlier; a sell signal is nine in a row above it. Positions change at the next bar’s open and are sized from the account’s equity at that moment. Without re-sizing, a position is not adjusted while held, so its share of the account drifts with the price. Borrowing costs 5% a year; each fill pays a $1 fee and $0.01 slippage per share.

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

## What the optimizer chose

| Objective | Bars | Buy signals | Sell signals | Between trades | Re-sizing |
|---|---|---|---|---|---|
| Sortino | Weekly | Hold 0.60× for 19 weeks | Ignored | 0.85× | Off |
| Alpha | Weekly | Hold 0.60× for 19 weeks | Ignored | 0.85× | Off |
| Weighted | Weekly | Ignored | Hold 0.95× for 11 weeks | 0.85× | Off |

The Sortino and alpha searches froze the same trial. It holds 85% of the stock and cuts to 60% for 19 weeks after nine weeks of falling closes. The weighted winner holds 85% and resets the position to 95% after nine weeks of rising closes. Either way, the trades mostly re-size an 85% position now and then. Below the winners, the training ranking was crowded with signal-free positions: of the trials that met the constraints, 101 of 111 in the Sortino search used no signal at all, and the best of them held 85% of the stock, re-sized every 49 weeks.

## Results

On 2019–2026, all stocks:

| Strategy | CAGR | Sharpe | Sortino | Alpha per year | Beta | Max drawdown |
|---|---:|---:|---:|---:|---:|---:|
| Sortino and alpha winner | 16.09% | 0.93 | 1.31 | +0.23% | 0.82 | 31.94% |
| Weighted winner | 16.51% | 0.94 | 1.32 | +0.27% | 0.84 | 33.36% |
| Best signal-free setting in training: 85% stock, re-sized every 49 weeks | 16.88% | 0.96 | 1.35 | +0.66% | 0.84 | 32.38% |
| Buy-and-hold | 18.45% | 0.92 | 1.29 | −0.12% | 0.97 | 36.91% |
| 80% stock, never re-sized | 16.07% | 0.91 | 1.29 | −0.17% | 0.84 | 31.39% |
| 80% stock, re-sized yearly | 15.72% | 0.96 | 1.35 | +0.59% | 0.78 | 30.51% |

Sortino on 1995–2018, on the stocks the search used (half A) and the ones it did not (half B):

| Strategy | Half A | Half B | 2019–2026, all stocks |
|---|---:|---:|---:|
| Sortino and alpha winner | 1.244 | 1.195 | 1.311 |
| Weighted winner | 1.241 | 1.216 | 1.320 |
| 85% stock, re-sized every 49 weeks | 1.236 | 1.202 | 1.352 |
| Buy-and-hold | 1.210 | 1.189 | 1.294 |
| 80% stock, re-sized yearly | 1.249 | 1.221 | 1.349 |

- **The signal adds nothing a schedule does not.** The Sortino winner’s training edge over the best signal-free setting was 0.008. It trailed that setting on half B and on 2019–2026, in Sortino, Sharpe, CAGR and alpha.
- **The deflated Sharpe tests were not passed.** The probability that the winner’s Sharpe beats the best of 300 unskilled trials was 0.50 (Sortino), 0.47 (alpha) and 0.76 (weighted).
- **80% re-sized yearly scored highest on both halves**, but its training beta of 0.78 fell just below the 0.8 limit, so the search could not pick it.
- **The neighbour check shows a flat surface.** Moving one parameter of the Sortino winner left 6 of 11 neighbours within the limits, with a median training Sortino of 1.237 against the winner’s 1.244.

## The first search

The first search had no re-sizing switch and seeded only the 9-bar strategies. Every objective then chose weekly rules that ignored buy signals and trimmed after sell signals. The Sortino winner held 90% of the stock and cut to 65% for 13 weeks after a sell signal. On 2019–2026 it had a Sortino of 1.40, Sharpe 0.98 and alpha +1.11% a year. But the plain 80% position re-sized yearly, added as a control after the winners were known, scored higher on 1995–2018 on both halves of the stocks (1.249 and 1.221 against 1.241 and 1.187). Selling after rallies works partly as a crude re-sizing, so re-sizing was added to the parameter space and the searches were run again. The first search’s 2019–2026 results were therefore seen before the second search was designed. Its reports are linked below.

Its constrained runs first used a 40% drawdown limit. No trial met it at a beta of 0.8 or more, because the closest came in at 40.3%, so the limit was raised to 45%, just under the total-return benchmark’s 48% over the same years. Versions before the first search also printed 2019–2026 results while the method was being fixed; they averaged the stock accounts’ returns daily, which let nearly wiped-out leveraged accounts dominate, and had no beta limit.

The weekly long rule from the 9-bar study (buy on a weekly buy signal, sell 9 weeks later, cash otherwise) had the best 2019–2026 Sortino of any setting evaluated there, 1.85, but a beta of 0.10 and a CAGR of 3.42%. The beta limit keeps it out of both searches.

## Columns

| Column | What it means |
|---|---|
| Kind, Parameter, Range, Meaning | A strategy parameter, the values the search could give it, and what it controls. 0/1 parameters switch a feature off or on; sizes are multiples of the account’s equity. |
| Objective, What it maximizes, Extra limit | The score each search maximized on half A over 1995–2018, and its limits beyond the beta band and wipe-out cap that all three share. |
| Bars, Buy signals, Sell signals, Between trades, Re-sizing | The winner’s choices: daily or weekly bars; the position and hold after each kind of signal (“Ignored” means no trade); the position the rest of the time; whether it also resets the position on a schedule. |
| Strategy | The row’s rule. Winners are named by objective; “80% stock, re-sized yearly” holds 80% of the account in the stock and resets it to 80% every 52 weeks, with no signal; “never re-sized” lets the 80% drift with the price. |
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
| First search, Sortino | [Report](../../pages/research/sp500-td9-optimizer/first-search/sortino/report.html) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/sortino/trials.csv) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/sortino/evaluation.csv) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/sortino/stability.csv) | [JSON](../../pages/research/sp500-td9-optimizer/first-search/sortino/summary.json) |
| First search, alpha | [Report](../../pages/research/sp500-td9-optimizer/first-search/alpha/report.html) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/alpha/trials.csv) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/alpha/evaluation.csv) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/alpha/stability.csv) | [JSON](../../pages/research/sp500-td9-optimizer/first-search/alpha/summary.json) |
| First search, weighted | [Report](../../pages/research/sp500-td9-optimizer/first-search/weighted/report.html) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/weighted/trials.csv) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/weighted/evaluation.csv) | [CSV](../../pages/research/sp500-td9-optimizer/first-search/weighted/stability.csv) | [JSON](../../pages/research/sp500-td9-optimizer/first-search/weighted/summary.json) |

Rates in the CSV files are decimals: 0.0111 is 1.11%. The first search's reports come from the code before re-sizing was added. The runs with a 40% drawdown limit had no feasible trial and are not published.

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
