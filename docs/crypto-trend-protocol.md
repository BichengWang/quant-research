# The 50-day trend rule on every liquid coin: frozen protocol

**Question.** Holding a coin only while it closes above its 50-day average earned a net Sharpe ratio of 1.35 on [bitcoin](spikes/sharpe-scan.md) and 0.96 on [ether](spikes/new-strategies.md), the only rule in this repository to pass its test. Those are the two coins that survived best. Does the same rule work on the rest of the market as it stood on each date, including the coins that later collapsed or were delisted? And does it add anything to running it on bitcoin alone? Every rule, cost, statistic and verdict below was fixed on December 28, 2026, before any return of these coins was computed. While the protocol was being reviewed, the daily files of about ten large pairs were opened to check their time stamps and missing days, not their prices.

## What was known before the run

- The rule comes from [Detzel et al. (2021)](https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html), who tested moving averages of 1 to 20 weeks on bitcoin through January 2018. The 50-day window is carried over unchanged from this repository's earlier tests.
- Other coins move with bitcoin, so a positive Sharpe on them is partly the bitcoin result again. The tests below therefore also compare the rule with holding the same coins and with the bitcoin rule itself.
- It is common knowledge that most small coins lost most of their value after 2021. A rule that spends time in cash will beat holding them partly for that reason.

## Decisions fixed before measuring outcomes

- **Inputs.** Binance's public archive ([data.binance.vision](https://data.binance.vision/)): monthly files of daily spot bars for every pair quoted in USDT, delisted pairs included, from August 2017 through November 30, 2026. The archive publishes a SHA-256 checksum for each file; each download is checked against it. A bar's day is the UTC date of its open time (milliseconds through 2024, microseconds from 2025). ^IRX from Yahoo Finance. A manifest of all inputs is hashed into the results.
- **Pairs left out, by name alone.**
  - Bitcoin and ether, which were already tested, and tokens that track them or another coin: WBTC, BETH, WBETH, BNSOL.
  - Stablecoins, fiat and gold: AEUR, AUD, BFUSD, BKRW, BUSD, DAI, EUR, EURI, FDUSD, FRAX, GBP, PAX, PAXG, RLUSD, RWUSD, SUSD, TUSD, U, USD1, USDC, USDE, USDP, USDS, USDSOLD, UST, USTC, XAUT, XUSD.
  - Leveraged tokens: BULL, BEAR, and any name ending in UP, DOWN, BULL or BEAR whose remainder is itself a listed pair.
  - Tokenized stocks and funds: every name ending in B except AMB, ARB, BB, BNB, CKB, DGB, MOB, PHB, SHIB, TRB, VIB and YB.
- **Broken series.** A pair with one or more missing days between two bars is split there, and each piece is treated as a separate coin. Binance reused some symbols after a halt (LUNAUSDT carries both the coin that collapsed in May 2022 and its successor) or resumed after a redenomination, and a return across the gap would not have been earned. A coin held at the end of a piece is sold at that piece's last close.
- **Universe.** At the last UTC close of each month: the coins with a bar that day and at least 50 consecutive daily bars, ranked by quoted volume in USDT summed over the last 30 days. The 20 largest are the members until the next month's last close, or all of them when fewer than 20 qualify; ties go to the alphabetically first symbol. The test starts at the first month-end with at least 10 members.
- **Rule** (`trend`). At each UTC close, a member is held if its close is above the mean of its last 50 closes, that day included. Each held coin gets 1 ÷ (number of members) of the account and the rest stays in cash. Coins that leave the membership are sold at that close. When a member's series ends inside a month, it is sold at its last close and its share stays in cash until the next month-end; the number of members does not change.
- **Execution.** The repository's [portfolio engine](../backtest/) replays one account with fractional shares. Trades fill at the UTC close that set the signal: coins trade around the clock, so the engine is given the previous close as each day's open. Positions drift between decisions; whenever any member's signal changes or the membership changes, every held position is re-sized to its target. Costs are 20 bp of traded value per side, twice what the earlier studies charged for bitcoin and ether.
- **Comparisons.** `hold` keeps every member in equal weight, re-sized at each month-end, with the same costs. `btc_trend` is the same rule on BTCUSDT alone, fully invested when held, traded only when its signal changes, at 10 bp a side. All three start from cash at the first membership's close.
- **Returns.** Daily net returns over the T-bill, with idle cash earning the T-bill: the account's return with idle cash at zero, minus the invested share of the account × the T-bill return. A day fully in cash therefore has an excess return of zero. The T-bill return per day is the latest ^IRX close on or before that day ÷ 100 ÷ 365. Sharpe is mean ÷ standard deviation × √365.
- **Window.** Daily returns from the day after the first membership's close through November 30, 2026.

## Tests

Intervals and one-sided p-values (the share of draws at or below zero) come from 10,000 circular block-bootstrap draws with 30-day blocks and seed 41; series that are compared are resampled together, and the regression is refitted on every draw. Holm's method adjusts the three p-values.

| Test | Statistic | Question |
|---|---|---|
| H1 | Sharpe of `trend` | Does the rule earn money on these coins? |
| H2 | Sharpe of `trend` minus Sharpe of `hold` | Does it beat holding the same coins? |
| H3 | annualized alpha of `trend` on `btc_trend`: 365 × the intercept of a least-squares fit of daily excess returns | Does it add to the bitcoin rule? |

- **The rule generalizes** if H1 and H2 both have adjusted p-values below 0.05, and both statistics stay positive when every book pays twice its costs, and when every trade of every book, membership changes included, happens one day later.
- **It is worth adding to the bitcoin rule** if H3's adjusted p-value is below 0.05 and its alpha stays positive under the same two changes.

Anything else is reported as not shown. Nothing is retuned.

## Descriptive, not verdicts

- CAGR, volatility, maximum drawdown, exposure and turnover of the three books, and Sharpe by calendar year.
- The rule coin by coin: over the days each coin is a member, before costs, with its excess return counted as zero while the rule is out of it, the share of coins where the rule's Sharpe is above zero and above holding, split into coins still trading on November 30, 2026 and coins whose series ended.
- *Survivorship.* The same books when only coins with a bar on November 30, 2026 can enter the ranking, to show how much a backtest on today's list would overstate them.
- *Halts.* If every coin held when its series ended had been worth nothing, the annual return lost.
- The members of each month, and the number of pairs excluded for each reason.

## Execution and proof

1. `experiments/crypto_trend/study.py` and `test_study.py`. Tests cover the name filters, the split at a missing day with a reused symbol, the volume ranking and membership dates, signals and membership unchanged by later prices, fills at the signal's close, the cost arithmetic, a coin that stops trading while held, the paired bootstrap and the Holm adjustment.
2. Run once from the frozen files. Publish the result whatever it is. Any deviation from this protocol is listed in the article.
