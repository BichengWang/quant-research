# Does a 9-bar TD9 trade beat buy-and-hold on S&P 500 stocks?

**No, in any of the three directions, even after leveraging toward a beta of 1.0.** Holding for 9 bars after each TD9 setup was tested long after buy setups, short after sell setups, and both together, on 503 current S&P 500 stocks through December 2, 2026. Every version had a median CAGR far below buy-and-hold’s 11.5%. The long versions were invested less than a tenth of the time. Short trades lost because stocks kept rising after sell setups, and 4 daily and 22 weekly short accounts lost all their equity. Raising each rule toward the market risk of buy-and-hold, with at most 3× leverage and borrowing at 5% a year, did not close the gap. At the 3× cap the long rules reached a beta of only 0.3–0.4, and 92 daily and 167 weekly accounts were wiped out. Adding stock alongside each rule left every median CAGR below leveraged buy-and-hold. The one signal with a measurable edge was the weekly buy setup: the 9 weeks after it beat the same stock’s average 9-week return by 2.56 percentage points on average. That figure comes from today’s survivors, so it overstates the edge.

## Results across tickers

Each rule replays every stock from $100,000 in cash over its own history. Every column except the last two is a median across stocks. CAGR, alpha and drawdown are percentages; alpha is annualized, so +0.26% means 0.26 percentage points a year above what the rule’s beta explains. Sortino divides the average daily return by its downside deviation (daily returns below zero) and annualizes it like Sharpe. An account that lost all its equity counts as a −100% CAGR and 100% drawdown; its Sharpe, Sortino, alpha and beta are left out. [Download per-ticker metrics (CSV)](../../pages/research/sp500-td9-timed/metrics.csv); the CSV stores rates as decimals, so 0.0026 is 0.26%.

| Bars | Rule | CAGR | Sharpe | Sortino | Alpha per year | Beta | Max drawdown | Beat buy-and-hold | Wiped out |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Daily | Long: buy setup → long 9 bars | 0.62% | 0.12 | 0.17 | −0.94% | 0.13 | 45.56% | 11 / 501 | 0 |
| Daily | Short: sell setup → short 9 bars, buy back | −2.35% | −0.15 | −0.22 | +0.24% | −0.11 | 62.44% | 8 / 496 | 4 |
| Daily | Long-short: both legs | −1.92% | −0.02 | −0.03 | −0.73% | 0.02 | 67.60% | 11 / 497 | 4 |
| Daily | Step aside: hold; sell setup → out 9 bars | 11.17% | 0.51 | 0.74 | −0.03% | 0.89 | 69.08% | 115 / 502 | 0 |
| Daily | Buy-and-hold in the same engine | 11.49% | 0.53 | 0.77 | −0.22% | 0.92 | 66.02% | 21 / 503 | 0 |
| Weekly | Long: buy setup → long 9 bars | 1.62% | 0.21 | 0.33 | +0.26% | 0.12 | 38.20% | 20 / 499 | 0 |
| Weekly | Short: sell setup → short 9 bars, buy back | −3.03% | −0.16 | −0.23 | +0.29% | −0.13 | 67.12% | 6 / 478 | 22 |
| Weekly | Long-short: both legs | −1.79% | 0.01 | 0.02 | +0.66% | −0.01 | 67.22% | 10 / 480 | 22 |
| Weekly | Step aside: hold; sell setup → out 9 bars | 10.71% | 0.49 | 0.73 | −0.14% | 0.86 | 68.46% | 90 / 502 | 0 |
| Weekly | Buy-and-hold in the same engine | 11.46% | 0.53 | 0.77 | −0.22% | 0.92 | 66.02% | 21 / 502 | 0 |

The benchmark is each stock’s total return with dividends reinvested. The engine leaves dividends in cash and pays fees, so its own buy-and-hold beat the benchmark in only 21 stocks and has a beta of 0.92. “Step aside” is the long-only reading of “sell on a sell setup and buy back 9 bars later”. It beat the engine’s buy-and-hold in 224 of 502 stocks on daily bars and 187 of 502 on weekly bars.

## What each signal did over the next 9 bars

This table isolates the signal from compounding and position sizing. Each event is the open-to-open return over the 9 bars after a setup, on adjusted prices and before costs. Excess subtracts the same stock’s average return over every 9-bar window. A favorable sign means positive for buy setups and negative for sell setups.

| Setup | Events | Share of bars held | Mean return | Mean excess | Hit rate | Stocks with favorable excess | Years with favorable excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| Daily buy | 34,655 | 9.32% | +0.68% | +0.02% | 54.8% | 49% | 20 / 32 |
| Daily sell | 52,654 | 14.15% | +0.42% | −0.25% | 45.6% | 70% | 21 / 32 |
| Weekly buy | 5,720 | 7.44% | +5.80% | +2.56% | 62.9% | 66% | 22 / 32 |
| Weekly sell | 13,349 | 17.36% | +2.64% | −0.56% | 40.7% | 63% | 18 / 32 |

- **Daily buy setups had no edge.** The 9 days after one returned about what any 9 days did.
- **Sell setups did come before weaker stretches, but not before declines.** After a sell setup, stocks still rose 0.42% over 9 days and 2.64% over 9 weeks on average. Shorting them paid the stock’s upward drift, and on weekly bars some short positions doubled against the account within 9 weeks.
- **Weekly buy setups led the strongest stretches.** The edge held in 66% of stocks and 22 of 32 years, but this test only includes companies that are in the index today. A stock that fell nine weeks running and never recovered is less likely to be on today’s roster, so these returns are biased upward.

## At a beta of 1.0 with at most 3× leverage and 5% borrowing

The rules above carry far less market risk than buy-and-hold, so they were rerun toward each stock’s own beta of 1.0 in two ways. Both use the stock’s beta from the unlevered replay above. That beta is measured on the same history it is applied to, which flatters these results. No position may exceed 3 times the account’s equity, long or short.

- **Levered:** multiply every exposure by 1 ÷ beta, up to 3×. A long rule with a beta of 0.13 would need 7.5× to reach a beta of 1.0, so the cap held it at 3× and a median beta of 0.3–0.4. This only works for rules with a positive beta, so the short rules are left out.
- **Stock overlay:** hold (1 − beta) of the stock at all times and add the rule on top. The long rule then holds 0.87 of equity in the stock between trades and 1.87 during a trade; the short rule holds 1.11 and drops to 0.11 during a short. No overlay came near the 3× cap.

Exposure above 100% is a margin loan at 5% a year, charged per calendar day. Positions are sized when they change and are not rebalanced while held, so leverage drifts during a trade. Idle cash earns nothing. The benchmark row levers buy-and-hold the same way; on its own it has a beta of 0.92 because the engine leaves dividends in cash.

| Bars | Rule | Leverage or added stock | CAGR | Sharpe | Sortino | Alpha per year | Beta | Max drawdown | Beat buy-and-hold | Wiped out |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Daily | Buy-and-hold, levered | 1.09× | 11.87% | 0.53 | 0.79 | −0.07% | 0.96 | 68.69% | 42 / 503 | 11 |
| Daily | Long, levered | 3.00× (cap) | −3.93% | 0.17 | 0.28 | −0.69% | 0.41 | 92.98% | 17 / 503 | 92 |
| Daily | Step aside, levered | 1.13× | 11.17% | 0.50 | 0.74 | −0.39% | 1.02 | 76.35% | 138 / 503 | 18 |
| Daily | Long + stock overlay | +0.87 | 10.57% | 0.48 | 0.71 | −0.96% | 1.01 | 77.21% | 118 / 503 | 14 |
| Daily | Short + stock overlay | +1.11 | 11.50% | 0.50 | 0.75 | −0.33% | 1.02 | 75.37% | 141 / 503 | 12 |
| Daily | Long-short + stock overlay | +0.98 | 9.57% | 0.46 | 0.68 | −0.92% | 1.00 | 80.19% | 93 / 503 | 18 |
| Daily | Step aside + stock overlay | +0.11 | 11.50% | 0.50 | 0.75 | −0.36% | 1.02 | 75.59% | 144 / 503 | 15 |
| Weekly | Buy-and-hold, levered | 1.09× | 11.87% | 0.53 | 0.78 | −0.07% | 0.96 | 68.72% | 42 / 503 | 11 |
| Weekly | Long, levered | 3.00× (cap) | −0.28% | 0.28 | 0.50 | +4.20% | 0.32 | 89.82% | 34 / 503 | 167 |
| Weekly | Step aside, levered | 1.17× | 10.82% | 0.50 | 0.74 | 0.00% | 1.04 | 79.22% | 130 / 503 | 60 |
| Weekly | Long + stock overlay | +0.88 | 11.79% | 0.53 | 0.80 | +0.61% | 1.00 | 75.82% | 212 / 503 | 40 |
| Weekly | Short + stock overlay | +1.13 | 11.30% | 0.50 | 0.74 | −0.02% | 1.01 | 75.48% | 136 / 503 | 31 |
| Weekly | Long-short + stock overlay | +1.01 | 10.90% | 0.49 | 0.75 | +0.74% | 1.00 | 79.10% | 167 / 503 | 43 |
| Weekly | Step aside + stock overlay | +0.14 | 11.35% | 0.50 | 0.75 | −0.06% | 1.03 | 77.61% | 135 / 503 | 52 |

Leverage is the median largest exposure; added stock is the median of 1 − beta.

- **The capped long rules fell short of beta 1.0 and still blew up.** At 3× during a trade, a drop of about a third erased the account: 92 daily and 167 weekly accounts. The weekly version’s +4.20% alpha comes from the 330 accounts that were scored; its median CAGR, counting the wiped-out accounts, was −0.28%.
- **The weekly buy overlay came closest.** Its median Sortino edged past levered buy-and-hold (0.80 against 0.78), its Sharpe nearly matched (0.525 against 0.534), its median alpha was +0.61% a year, and it beat its stock’s total return in 212 stocks against 42. Its median CAGR was still lower (11.79% against 11.87%), its drawdowns were deeper, and 40 accounts were wiped out against 11. Sharpe and Sortino leave those 40 out, and most of the alpha comes from the survivor-biased buy-setup returns described above.
- **Every daily rule and every short rule did worse than levered buy-and-hold** on CAGR, Sharpe and Sortino.

## How the test worked

A TD9 setup compares each adjusted close with the close four bars earlier. Nine consecutive lower closes complete a buy setup; nine higher closes complete a sell setup. Each rule acts at the next bar’s first session open and reverts at the open 9 bars after that, so every position lasts exactly 9 bars. Weekly bars are calendar weeks. A new setup during a hold restarts the 9 bars, and an opposite setup flips the position.

Long positions use all available cash. Shorts sell shares worth the account’s equity, receive the sale proceeds as cash and pay dividends on the ex-date. Short borrow fees and recalls are not modeled. Fills include a $1 fee and $0.01 adverse slippage per split-adjusted share. Sharpe assumes a 0% risk-free rate; alpha is annualized against the same stock’s total-return buy-and-hold.

To reproduce, run `python3 -m experiments.td9_timed.study <snapshot> --output <dir>` from the repository root ([`experiments/td9_timed/`](../../experiments/td9_timed/)). `--hold` changes the 9-bar hold, `--target-beta` the beta of the rescaled replays, `--max-leverage` the cap (default 3) and `--borrow-apr` the loan rate (default 0.05). The same rules run on single tickers or a frozen universe with `python3 -m quant_research run` or `batch` and `--hold 9 --on-buy-pct 100 --on-sell-pct -100`; exposures above 100% borrow at `--borrow-apr`.

## Coverage and limits

- **Unscored accounts.** A position that lost the account’s equity stopped the replay and is counted as wiped out. Without leverage that happened only to shorts: 4 daily and 22 weekly accounts in both the short and long-short rules. The weekly losses included AMZN, AMD, NFLX, PLTR and SMCI. Stocks whose unlevered replay was unscored or wiped out have no beta and are unscored at a beta of 1.0. **VYLR** had too little history for weekly setups. **MNST**’s daily long replay stopped in November 1996, when its split-adjusted open fell below the $0.01 slippage.
- **Survivorship.** This replays the December 2, 2026 roster backward. It excludes former constituents, so the stocks here are the ones that did well enough to stay in the index.
- **Unequal histories.** Each stock uses its own available history, with the earliest starting in January 1995. 74 securities have gaps; setup counts reset across them.
- **Clustered events.** Setups bunch up in market-wide selloffs and rallies, so the event counts overstate how many independent observations there are. The year column is a rough check on that.

## Sources

- [State Street SPY holdings](https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy) and [S&P DJI’s TECH effective-date notice](https://press.spglobal.com/2026-12-01-Rocket-Companies-Set-to-Join-S-P-500) for the roster
- [S&P 500 historical dataset release](https://github.com/Johnbrick123/sp500-data/releases/tag/data) for price history and the SPY session calendar
- [Does TD9 beat buy-and-hold on S&P 500 stocks?](sp500-td9.md), the ratio-sizing study on the same snapshot
