# Does bitcoin's 50-day trend rule work on other coins?

**No, not on this evidence.** Holding a coin only while it closes above its 50-day average earned a net Sharpe ratio of 1.15 on bitcoin from August 2018 to November 2026. The same rule on the 20 most traded other coins of each month, including those that later collapsed or were delisted, earned 0.52, with a 95% interval from −0.25 to 1.24. It lost far less than holding those coins, but the difference missed the test once three questions were accounted for, and next to the bitcoin rule it added nothing: its alpha was −10% a year. Every rule was fixed before any return was computed ([protocol](../crypto-trend-protocol.md)).

![Growth of $1 over T-bills after costs, August 2018 to November 2026, on a log scale: the bitcoin rule ends at $27, the rule on other coins at $3.00 and holding those coins at $0.12.](../../pages/research/crypto-trend/trend.png)

## The answer

The rule passed its test on [ether](new-strategies.md), after the highest Sharpe ratio of the [published rules tried on bitcoin and funds](sharpe-scan.md). Bitcoin and ether are the two largest coins, picked with hindsight, so this study asks whether it works on the rest of the market as it stood on each date. Intervals and p-values come from 10,000 block-bootstrap draws; Holm's method adjusts for the three tests.

| Test | Statistic | Value | 95% interval | p | Holm p | 2× costs | One day late | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Does the rule earn money on these coins? | Sharpe | 0.52 | −0.25 to 1.24 | 0.095 | 0.19 | 0.40 | 0.52 | Not shown |
| Does it beat holding the same coins? | Sharpe minus holding's | 0.37 | −0.07 to 0.79 | 0.050 | 0.15 | 0.26 | 0.37 | Not shown |
| Does it add to the bitcoin rule? | Alpha a year on the bitcoin rule | −9.9% | −34.9% to 15.9% | 0.79 | 0.79 | −14.0% | −6.9% | Not shown |

- **The best-known crash was not the problem.** The rule had been out of LUNA since April 26, 2022, two weeks before the coin went to zero. It simply worked on fewer than half of the coins: it earned a positive Sharpe ratio on 39% of the 196 coins it could trade and beat holding on 47% of them.
- **The good years were early.** 2021 returned 265% over T-bills. The rule then lost 51% in 2022, 25% in 2025 and 9% in 2026, years in which the bitcoin rule lost 50% and gained 2% and 13%.
- **It did protect capital, at a price.** Holding the coins lost 20% a year with a 97% drawdown. The rule gained 17% a year with a 70% drawdown and was invested 44% of the time. It trades its capital 28 times a year, which costs about 5.6% a year at 20 basis points a side.
- **The results on bitcoin and ether stand, with a narrower reading.** They are evidence about those two coins. They do not support running the rule on a basket of others.

## The three books

August 1, 2018 to November 30, 2026, net of costs, with idle cash earning the T-bill. [Download every case (CSV)](../../pages/research/crypto-trend/metrics.csv)

| Book | CAGR | Sharpe | Volatility | Max drawdown | Invested | Turnover a year |
|---|---:|---:|---:|---:|---:|---:|
| The rule on the top 20 other coins | 17.3% | 0.52 | 46% | 70% | 44% | 28× |
| Holding the same coins | −20.4% | 0.15 | 86% | 97% | 100% | 7× |
| The rule on bitcoin | 52.6% | 1.15 | 42% | 57% | 53% | 20× |

Holding shows a positive Sharpe ratio with a negative growth rate because its average daily return is positive while its volatility of 86% costs more than that in compounding.

Return over T-bills by calendar year. [Download every year (CSV)](../../pages/research/crypto-trend/yearly.csv)

| Year | The rule on other coins | Holding them | The rule on bitcoin |
|---|---:|---:|---:|
| 2018, from August | −22% | −64% | −30% |
| 2019 | 22% | −1% | 80% |
| 2020 | 64% | 115% | 313% |
| 2021 | 265% | 210% | 127% |
| 2022 | −51% | −86% | −50% |
| 2023 | 29% | 66% | 132% |
| 2024 | 22% | 11% | 72% |
| 2025 | −25% | −64% | 2% |
| 2026, to November | −9% | −48% | 13% |

## What a backtest on today's coins would have shown

Restricting the monthly ranking to coins still trading on November 30, 2026 raises the rule's Sharpe ratio from 0.52 to 0.62 and its growth from 17% to 23% a year. [Download (CSV)](../../pages/research/crypto-trend/survivorship.csv)

The share of coins on which the rule made money was the same for the 147 still trading (39%) and the 49 whose series ended (39%). A series can end because a coin died or because Binance moved it to a new symbol, as with MATIC and POL, so the second group is not a list of failures. [Download every coin (CSV)](../../pages/research/crypto-trend/coins.csv)

Three positions were still held when their series ended. Had each been worth nothing afterwards, the rule would have earned about 1.8 points a year less.

## How the test worked

- **Data.** Binance's [public archive](https://data.binance.vision/) of daily spot bars for all 794 pairs quoted in USDT, delisted ones included, each file checked against its published hash. The name filters removed 207 pairs before any return was computed: 123 tokenized stocks and funds, 50 leveraged tokens, 28 stablecoins, currencies and gold tokens, and 6 for bitcoin, ether and tokens that track another coin.
- **Universe.** At each month's last close, the 20 coins with the highest dollar volume over 30 days among those with 50 days of history. The first month with at least 10 was July 2018, with 13; there have been 20 since March 2019.
- **Reused symbols.** Binance listed a new coin under LUNAUSDT 18 days after the old one collapsed. Reading that as one series would book an enormous gain that nobody earned. Every series is therefore split at a missing day, and each piece counts as a separate coin.
- **Rule.** At each UTC close, each member above its 50-day average gets an equal share of the account, one twentieth when there are 20 members, and the rest is cash. The average, taken from [Detzel et al. (2021)](https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html), was never tuned.
- **Execution.** The shared [portfolio engine](../../backtest/) fills at the close that set the signal, at 20 basis points a side for these coins and 10 for bitcoin. Trading a day later changed the result by less than 0.01 in Sharpe.
- **Replication.** A second implementation, written from the protocol with its own account loop, matched every daily return to within 1e-10 and every test statistic.

## Reproduce

Use Python 3.13. The download is several thousand small files; the study then takes under a minute.

```sh
uv run --no-project --python 3.13 --with-requirements experiments/crypto_trend/requirements.txt \
  python -m experiments.crypto_trend.study --fetch
uv run --no-project --python 3.13 --with-requirements experiments/crypto_trend/requirements.txt \
  python -m unittest experiments.crypto_trend.test_study
```

Inputs and results go to `data/crypto-trend/`. The hash of every input file is in [`summary.json`](../../pages/research/crypto-trend/summary.json), and each month's members are in [`members.csv`](../../pages/research/crypto-trend/members.csv).

## Coverage and limits

- **Eight years, mostly one factor.** The coins move together, so 196 of them are far from 196 independent tests. A true Sharpe ratio of 0.5 would often fail to clear zero over this window, so the first two results are "not shown", not "shown to be zero".
- **One exchange.** Volume ranks, prices and listings are Binance's. Its listing choices shape the universe.
- **Flat costs.** 20 basis points a side is a guess at fees and spread for liquid coins, with no market impact. At twice that, the rule's Sharpe ratio falls to 0.40.
- **One missing pair.** MONUSDT has weekly but no daily files in the archive, so it could not enter.

## Sources

- [Detzel, Liu, Strauss, Zhou and Zhu (2021)](https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html), moving averages on bitcoin
- [Binance public data](https://data.binance.vision/), daily spot bars; Yahoo Finance, 13-week T-bill (^IRX)
- This repository: [Sharpe scan](sharpe-scan.md), [newer strategies](new-strategies.md), [portfolio engine](../../backtest/)
