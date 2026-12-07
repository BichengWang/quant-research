# Does a 9-bar TD9 trade beat buy-and-hold on S&P 500 stocks?

**No, in any of the three directions.** Three strategies hold a trade for 9 bars after each TD9 signal: one buys on buy signals, one shorts on sell signals, and one does both. They were tested on 503 current S&P 500 stocks through December 2, 2026, on daily and weekly bars. Trading with 100% of equity, every strategy had a median CAGR far below buy-and-hold’s 11.5%, mostly because the long trades were in the market less than a tenth of the time and the short trades lost money. Sized up to the market risk of buy-and-hold (a beta of 1.0, at most 3× leverage, borrowing at 5% a year), every strategy still had a lower median CAGR than buy-and-hold at the same beta. The one signal with a measurable edge was the weekly buy signal: the 9 weeks after it beat the same stock’s average 9-week return by 2.56 percentage points on average. That figure comes from today’s survivors, so it overstates the edge.

## The strategies

A TD9 buy signal is nine bars in a row that each close below the close four bars earlier; a sell signal is nine bars in a row that each close above it. Every trade starts at the next bar’s opening price and ends at the opening price 9 bars later, so it lasts exactly 9 bars. Bars are trading days in the daily test and calendar weeks in the weekly test.

| Strategy | On a buy signal | On a sell signal | Between trades |
|---|---|---|---|
| **Long** | Buy; sell 9 bars later | Ignore | Cash |
| **Short** | Ignore | Sell short; buy back 9 bars later | Cash |
| **Long-short** | Buy; sell 9 bars later | Sell short; buy back 9 bars later | Cash |
| **Buy-and-hold** (benchmark) | Ignore | Ignore | Always 100% in the stock |

A new signal during a trade restarts its 9 bars. In long-short, an opposite signal switches the trade from long to short or back.

Each strategy was run with three position sizes. Beta measures how much a position moves with its stock: 1.0 moves one for one, and a strategy that sits in cash most of the time has a beta near zero. Each stock’s beta comes from its 1× run.

| Size | During a trade | Between trades | Applied to |
|---|---|---|---|
| **1×** | 100% of equity long (or short) | Cash | All four strategies |
| **Scaled to beta 1.0** | 1 ÷ beta × equity, at most 3× | Cash | Long and buy-and-hold. A short has a negative beta, so scaling it up cannot reach +1.0 |
| **Stock + strategy, beta 1.0** | The stock position plus the trade | (1 − beta) × equity in the stock | Long, short and long-short |

For the median stock on daily bars, the sizes work out like this (weekly bars are within 0.03× of these):

| Strategy and size | Between trades | During a long trade | During a short trade |
|---|---:|---:|---:|
| Long, scaled | Cash | 3.00× (1 ÷ 0.13 = 7.5×, capped at 3×) | — |
| Long, stock + strategy | 0.87× | 1.87× | — |
| Short, stock + strategy | 1.11× | — | 0.11× (still net long) |
| Long-short, stock + strategy | 0.98× | 1.98× | −0.02× |
| Buy-and-hold, scaled | 1.09× | — | — |

Anything above 1× is borrowed at 5% a year, charged per calendar day. Positions are sized when a trade opens or closes and are not rebalanced while held. Idle cash earns nothing.

## Results at 1×

Each strategy replays every stock from $100,000 in cash over its own history. The CAGR, Sharpe, Sortino, alpha, beta and drawdown columns are medians across stocks. Alpha is annualized and shown in percent: +0.26% means 0.26 percentage points a year above what the strategy’s beta to its own stock explains. Sortino is like Sharpe but divides by the volatility of losing days only. An account that lost all its equity counts as a −100% CAGR and 100% drawdown and is left out of the Sharpe, Sortino, alpha and beta medians. [Download per-ticker metrics (CSV)](../../pages/research/sp500-td9-timed/metrics.csv); the CSV stores rates as decimals, so 0.0026 is 0.26%.

| Bars | Strategy | CAGR | Sharpe | Sortino | Alpha per year | Beta | Max drawdown | Beat buy-and-hold | Wiped out |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Daily | Long | 0.62% | 0.12 | 0.17 | −0.94% | 0.13 | 45.56% | 11 / 501 | 0 |
| Daily | Short | −2.35% | −0.15 | −0.22 | +0.24% | −0.11 | 62.44% | 8 / 500 | 4 |
| Daily | Long-short | −1.92% | −0.02 | −0.03 | −0.73% | 0.02 | 67.60% | 11 / 501 | 4 |
| Daily | Buy-and-hold | 11.49% | 0.53 | 0.77 | −0.22% | 0.92 | 66.02% | 21 / 503 | 0 |
| Weekly | Long | 1.62% | 0.21 | 0.33 | +0.26% | 0.12 | 38.20% | 20 / 499 | 0 |
| Weekly | Short | −3.03% | −0.16 | −0.23 | +0.29% | −0.13 | 67.12% | 6 / 500 | 22 |
| Weekly | Long-short | −1.79% | 0.01 | 0.02 | +0.66% | −0.01 | 67.22% | 10 / 502 | 22 |
| Weekly | Buy-and-hold | 11.46% | 0.53 | 0.77 | −0.22% | 0.92 | 66.02% | 21 / 502 | 0 |

“Beat buy-and-hold” compares each account’s total return with the stock’s total return with dividends reinvested. The engine’s own buy-and-hold leaves dividends in cash and pays fees, so it beat that benchmark in only 21 stocks and has a beta of 0.92.

- **Long** was in the market 7–9% of the time, so its return was small.
- **Short** lost money: stocks kept rising after sell signals. 4 daily and 22 weekly accounts lost all their equity when a shorted stock roughly doubled within one trade, including AMZN, AMD, NFLX, PLTR and SMCI on weekly bars.
- **Long-short** combined the two and lost money as well.

## Results at a beta of 1.0

| Bars | Strategy | Size | CAGR | Sharpe | Sortino | Alpha per year | Beta | Max drawdown | Beat buy-and-hold | Wiped out |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Daily | Buy-and-hold | Scaled, 1.09× | 11.87% | 0.53 | 0.79 | −0.07% | 0.96 | 68.69% | 42 / 503 | 11 |
| Daily | Long | Scaled, 3× (cap) | −3.93% | 0.17 | 0.28 | −0.69% | 0.41 | 92.98% | 17 / 503 | 92 |
| Daily | Long | Stock + strategy | 10.57% | 0.48 | 0.71 | −0.96% | 1.01 | 77.21% | 118 / 503 | 14 |
| Daily | Short | Stock + strategy | 11.50% | 0.50 | 0.75 | −0.33% | 1.02 | 75.37% | 141 / 503 | 12 |
| Daily | Long-short | Stock + strategy | 9.57% | 0.46 | 0.68 | −0.92% | 1.00 | 80.19% | 93 / 503 | 18 |
| Weekly | Buy-and-hold | Scaled, 1.09× | 11.87% | 0.53 | 0.78 | −0.07% | 0.96 | 68.72% | 42 / 503 | 11 |
| Weekly | Long | Scaled, 3× (cap) | −0.28% | 0.28 | 0.50 | +4.20% | 0.32 | 89.82% | 34 / 503 | 167 |
| Weekly | Long | Stock + strategy | 11.79% | 0.53 | 0.80 | +0.61% | 1.00 | 75.82% | 212 / 503 | 40 |
| Weekly | Short | Stock + strategy | 11.30% | 0.50 | 0.74 | −0.02% | 1.01 | 75.48% | 136 / 503 | 31 |
| Weekly | Long-short | Stock + strategy | 10.90% | 0.49 | 0.75 | +0.74% | 1.00 | 79.10% | 167 / 503 | 43 |

Compare each row with buy-and-hold scaled to the same beta, the first row of its period. Each stock’s beta is measured on the same history it is then used for, which flatters these results.

- **Long, scaled:** reaching a beta of 1.0 would take 7.5–8.6×. At the 3× cap it reached a beta of only 0.3–0.4, and a drop of about a third during a trade erased the account: 92 daily and 167 weekly accounts. The weekly +4.20% alpha comes from the 330 accounts that survived; counting the wiped-out ones, its median CAGR was −0.28%.
- **Long, stock + strategy, weekly bars** came closest. Its median Sortino edged past buy-and-hold’s (0.80 against 0.78) and its Sharpe nearly matched (0.525 against 0.534). Its median alpha was +0.61% a year, and it beat its stock’s total return in 212 stocks against 42. Its median CAGR was still lower (11.79% against 11.87%), its drawdowns were deeper, and 40 accounts were wiped out against 11. Most of the alpha comes from the survivor-biased buy-signal returns below.
- **Every daily strategy and every short strategy** did worse than buy-and-hold at the same beta on CAGR, Sharpe and Sortino.

## What each signal did over the next 9 bars

This table isolates the signal from position sizing. Each event is the open-to-open return over the 9 bars after a signal, on adjusted prices and before costs. Excess subtracts the same stock’s average return over every 9-bar window. A favorable sign means positive after buy signals and negative after sell signals.

| Signal | Events | Share of bars in a trade | Mean return | Mean excess | Hit rate | Stocks with favorable excess | Years with favorable excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| Daily buy | 34,655 | 9.32% | +0.68% | +0.02% | 54.8% | 49% | 20 / 32 |
| Daily sell | 52,654 | 14.15% | +0.42% | −0.25% | 45.6% | 70% | 21 / 32 |
| Weekly buy | 5,720 | 7.44% | +5.80% | +2.56% | 62.9% | 66% | 22 / 32 |
| Weekly sell | 13,349 | 17.36% | +2.64% | −0.56% | 40.7% | 63% | 18 / 32 |

- **Daily buy signals had no edge.** The 9 days after one returned about what any 9 days did.
- **Sell signals came before weaker stretches, but not before declines.** After a sell signal, stocks still rose 0.42% over 9 days and 2.64% over 9 weeks on average, so shorting them lost money.
- **Weekly buy signals led the strongest stretches.** The edge held in 66% of stocks and 22 of 32 years, but this test only includes companies that are in the index today. A stock that fell nine weeks running and never recovered is less likely to be on today’s roster, so these returns are biased upward.

## Columns

| Column | What it means |
|---|---|
| Bars | Daily: each bar is a trading day. Weekly: each bar is a calendar week, and trades fill at the week’s first open. |
| Strategy | Long, short, long-short or buy-and-hold, as defined in the first table. |
| Size | 1×: 100% of equity per trade. Scaled: the trade size multiplied by 1 ÷ the stock’s 1× beta, at most 3×. Stock + strategy: (1 − beta) of the stock held at all times, with the strategy on top. |
| CAGR | Median across stocks of the account’s compound annual growth rate: (ending equity ÷ $100,000) ^ (1 ÷ years) − 1. A wiped-out account counts as −100%. |
| Sharpe | Median of each account’s mean daily return ÷ standard deviation of daily returns × √252, with a 0% risk-free rate. |
| Sortino | Median of each account’s mean daily return ÷ downside deviation × √252. Downside deviation is the root mean square of daily returns with gains counted as zero. |
| Alpha per year | Median of 252 × (mean daily return − beta × the stock’s mean daily total return), in percent: annual return that beta to the same stock does not explain. |
| Beta | Median of the covariance of the account’s daily returns with the stock’s total return ÷ the variance of the stock’s. |
| Max drawdown | Median of each account’s largest fall from a running peak, as a share of that peak. A wiped-out account counts as 100%. |
| Beat buy-and-hold | Accounts whose total return beat the stock’s own total return with dividends reinvested, out of all accounts replayed. |
| Wiped out | Accounts whose position lost all their equity; the replay stops there. |
| Leverage or added stock | Median position as a multiple of equity: during a scaled trade, or the stock held under the strategy. |
| Events | TD9 signals with 9 bars of prices after them. |
| Share of bars in a trade | Events × 9 ÷ all bars: roughly the share of time a strategy acting on that signal holds a position. |
| Mean return | Average open-to-open return over the 9 bars after a signal, before costs. |
| Mean excess | Mean return minus the same stock’s average return over every 9-bar window. |
| Hit rate | Share of events whose 9-bar return was positive after buy signals, or negative after sell signals. |
| Stocks with favorable excess | Share of stocks whose average excess was positive after buy signals, or negative after sell signals. |
| Years with favorable excess | Calendar years whose average excess had the favorable sign, out of years with events. |

## How the test worked

Signals use adjusted closes; trades fill at the opening price with a $1 fee and $0.01 adverse slippage per split-adjusted share. Long trades use all available equity. Shorts sell shares worth the account’s equity, receive the sale proceeds as cash and pay dividends on the ex-date; short borrow fees and recalls are not modeled. Sharpe and Sortino assume a 0% risk-free rate; alpha and beta are measured against the same stock’s total-return buy-and-hold.

To reproduce, run `python3 -m experiments.td9_timed.study <snapshot> --output <dir>` from the repository root ([`experiments/td9_timed/`](../../experiments/td9_timed/)). `--hold` changes the 9-bar hold, `--target-beta` the beta of the resized runs, `--max-leverage` the cap (default 3) and `--borrow-apr` the loan rate (default 0.05). The CSV labels each row by `strategy` (long, short, long-short, buy-and-hold) and `sizing` (1x, scaled, with-stock). The same strategies run on single tickers or a frozen universe with `python3 -m quant_research run` or `batch`: `--hold 9 --on-buy-pct 100` is long, `--hold 9 --on-sell-pct -100` is short, and both flags together are long-short.

## Coverage and limits

- **Unscored accounts.** A position that lost the account’s equity stopped the replay and is counted as wiped out. Stocks whose 1× run was unscored or wiped out have no beta and are unscored at a beta of 1.0. **VYLR** had too little history for weekly signals. **MNST**’s daily long replay stopped in November 1996, when its split-adjusted open fell below the $0.01 slippage.
- **Survivorship.** This replays the December 2, 2026 roster backward. It excludes former constituents, so the stocks here are the ones that did well enough to stay in the index.
- **Unequal histories.** Each stock uses its own available history, with the earliest starting in January 1995. 74 securities have gaps; signal counts reset across them.
- **Clustered events.** Signals bunch up in market-wide selloffs and rallies, so the event counts overstate how many independent observations there are. The year column is a rough check on that.

## Sources

- [State Street SPY holdings](https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy) and [S&P DJI’s TECH effective-date notice](https://press.spglobal.com/2026-12-01-Rocket-Companies-Set-to-Join-S-P-500) for the roster
- [S&P 500 historical dataset release](https://github.com/Johnbrick123/sp500-data/releases/tag/data) for price history and the SPY session calendar
- [Does TD9 beat buy-and-hold on S&P 500 stocks?](sp500-td9.md), the ratio-sizing study on the same snapshot
