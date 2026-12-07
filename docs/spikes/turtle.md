# Do the original Turtle rules still work on ETFs?

**No.** The original Turtle rules were run as written on 23 ETFs from January 2008 to December 2026, with the universe, rules, costs and verdict fixed before the run ([protocol](../turtle-protocol.md)). After costs, neither system had a Sharpe ratio distinguishable from zero: System 1 scored 0.25 and System 2 0.27, both with 95% intervals running from below zero to about 0.68. Holding SPY scored 0.55. At the rules' 1% risk per unit, the accounts averaged 13 to 16 times their equity in gross exposure. System 2 grew $1 million to $49 million by January 2015, then lost more than 99.9% of that peak, ending at about $5,000. Both systems made most of their money before 2015 and gave it back afterwards.

![Growth of $1 for each system, both systems together, SPY and an equal-weight basket of the 23 ETFs, January 2008 to December 2026, on a log scale.](../../pages/research/turtle/equity.png)

## Results

Sharpe ratios use daily returns over the 13-week T-bill, annualized with √252, after 5 bp per side. The interval is a 95% circular block bootstrap with 21-session blocks. CAGR is total return, T-bill included. Gross exposure is the value of all positions, long plus short, as a multiple of equity. [Download every case (CSV)](../../pages/research/turtle/metrics.csv)

| Strategy | Sharpe 2008–2026 | 95% interval | Sharpe 2015–2026 | CAGR | Volatility | Max drawdown | Average gross exposure |
|---|---:|---:|---:|---:|---:|---:|---:|
| System 1: 20-day breakout, 10-day exit | 0.25 | −0.19 to 0.68 | 0.07 | −26.1% | 108% | >99.9% | 15.8× |
| System 2: 55-day breakout, 20-day exit | 0.27 | −0.15 to 0.68 | −0.11 | −24.3% | 107% | >99.9% | 13.3× |
| Both systems, half the capital each | 0.23 | −0.17 to 0.64 | −0.12 | −25.1% | 103% | >99.9% | 13.5× |
| SPY held throughout | 0.55 | 0.15 to 0.98 | 0.66 | 10.9% | 20% | 52.3% | 1.0× |
| Equal-weight basket of the 23 ETFs | 0.22 | −0.22 to 0.67 | 0.29 | 3.3% | 11% | 35.1% | 1.0× |

- **The protocol's verdict is no for all three.** A system needed a 95% interval above zero to count as working. None had one, and none had a Sharpe ratio above SPY's.
- **The rules' leverage turned a small edge into ruin.** One unit risks 1% of the account per N, the average daily range, and the rules allow up to 12 units long and 12 short. A unit in a currency or bond fund was typically worth 1.4 to 2.1 times the account, and up to 5 times. System 1 ran at 108% annual volatility. At that volatility a Sharpe ratio of 0.25 earns about 27% a year over the T-bill before compounding, and volatility drag, about σ²/2, takes 58%.
- **The sizing rule raised leverage in losing years.** Units are sized from the year's opening equity, cut 20% for each 10% the account is below it. The cuts end at a 90% loss. In 2025 System 1's account fell 98% from its January level while still sizing units on 13% of it, and its exposure reached 188 times what it had left.
- **Costs took about 0.2 off every Sharpe ratio.** Before costs the three systems scored 0.47, 0.45 and 0.44, each with an interval just above zero. At 5 bp per side, trading cost 31% of equity a year in System 1 and 19% in System 2.
- **The edge was concentrated before 2015.** Trades closed before 2015 averaged +0.15 R in System 1 and +0.44 R in System 2, where R is the loss at the first unit's 2N stop. Trades closed from 2015 on averaged −0.05 R and −0.01 R.

## Robustness

Sharpe ratios over 2008–2026, with CAGR in brackets. The lower-risk rows were added after the frozen run had lost almost all of its capital, to separate the signal from the leverage; they are not part of the verdict.

| Case | System 1 | System 2 | Both systems |
|---|---:|---:|---:|
| As run: stop orders, 5 bp per side, 1% risk per unit | 0.25 (−26.1%) | 0.27 (−24.3%) | 0.23 (−25.1%) |
| No costs | 0.47 (−0.7%) | 0.45 (−5.1%) | 0.44 (−2.5%) |
| 10 bp per side | −0.10 (account lost) | 0.11 (−39.8%) | 0.06 (−42.0%) |
| Triggers on the close, filled at the next open | 0.21 (−28.0%) | 0.19 (−27.9%) | 0.16 (−27.9%) |
| 0.5% risk per unit | 0.12 (−7.5%) | 0.20 (−4.4%) | 0.16 (−5.8%) |
| 0.25% risk per unit | 0.08 (−1.3%) | 0.17 (+1.4%) | 0.12 (+0.2%) |

- **At 10 bp per side System 1 lost its whole account**, on November 25, 2025.
- **Acting on the close did not change the answer.** It also removes the one assumption a daily bar forces: 5.7% of trades entered or added a unit in a session whose range also reached the new stop, and the main run counts those as stopped out.
- **A quarter of the risk kept the account alive but earned nothing.** Both systems at 0.25% per unit averaged 4.3× gross exposure, had a 78% maximum drawdown, and ended at $1.04 million from $1 million. SPY ended at $7.0 million.

## By year

Total return by calendar year, after costs. 2026 runs to December 4. [Download every year (CSV)](../../pages/research/turtle/yearly.csv)

| Year | System 1 | System 2 | Both | Both at 0.25% risk | SPY | Basket |
|---|---:|---:|---:|---:|---:|---:|
| 2008 | −20% | +212% | +96% | +36% | −37% | −17% |
| 2009 | −40% | 0% | −9% | −3% | +26% | +16% |
| 2010 | +81% | +24% | +31% | +23% | +15% | +13% |
| 2011 | −39% | −58% | −54% | −14% | +2% | −1% |
| 2012 | +47% | +44% | +45% | +14% | +16% | +6% |
| 2013 | +32% | +154% | +124% | +27% | +32% | +1% |
| 2014 | +78% | +407% | +359% | +70% | +13% | −4% |
| 2015 | −29% | −63% | −61% | −11% | +1% | −9% |
| 2016 | −85% | −62% | −65% | −24% | +12% | +6% |
| 2017 | −78% | −91% | −91% | −37% | +22% | +9% |
| 2018 | +137% | +107% | +110% | +23% | −5% | −5% |
| 2019 | −48% | +29% | +20% | +1% | +31% | +13% |
| 2020 | +132% | +3% | +10% | +15% | +18% | +6% |
| 2021 | −74% | −55% | −57% | −14% | +29% | +10% |
| 2022 | +133% | +38% | +44% | +29% | −18% | −8% |
| 2023 | −65% | −49% | −50% | −13% | +26% | +5% |
| 2024 | +76% | −60% | −50% | −3% | +25% | +6% |
| 2025 | −93% | −76% | −80% | −31% | +18% | +17% |
| 2026 | +1% | −83% | −75% | −23% | +8% | +5% |

The rules gained in 2008 and 2022, when SPY fell, as trend following is known to. Both systems together turned $1 million into $15.9 million over 2008–2014, then lost 98.7% of it in 2015–2017.

## Trades

Results per closed trade, in R: a trade's profit after costs divided by the loss at the first unit's 2N stop. R does not depend on account size, so early and late trades count the same. Win rate counts trades with a profit after costs. [Download the summary (JSON)](../../pages/research/turtle/summary.json)

| Complex | System 1 trades | Win rate | Mean R | System 2 trades | Win rate | Mean R |
|---|---:|---:|---:|---:|---:|---:|
| Equities | 777 | 24% | −0.25 | 466 | 23% | +0.05 |
| Rates | 495 | 26% | +0.18 | 323 | 22% | +0.34 |
| Metals | 221 | 27% | +0.61 | 139 | 17% | +0.10 |
| Energy | 353 | 28% | +0.31 | 212 | 22% | +0.83 |
| Agriculture | 128 | 20% | −0.24 | 82 | 21% | +0.14 |
| Currencies | 670 | 22% | −0.09 | 393 | 18% | −0.34 |
| All | 2,644 | 24% | +0.02 | 1,615 | 21% | +0.13 |

- **The profile is classic trend following.** About one trade in four or five made money, and the average win was 3.0 (System 1) to 3.8 (System 2) times the average loss.
- **Longs carried the result; shorts lost.** Long trades averaged +0.18 R in System 1 and +0.42 R in System 2, short trades −0.16 R and −0.18 R. Sixteen of the 23 ETFs rose over the period, and the short side of the rules paid for that.
- **Currencies lost in both systems.** Like the bond funds, the currency funds move little each day, so their units were among the largest. On January 15, 2015, when the Swiss central bank dropped its euro floor, the franc fund gapped 17% through a short position's stop and that trade lost 20 R.

## How the test worked

The [protocol](../turtle-protocol.md) fixed the universe, rules, costs and verdict before the run, following Curtis Faith's *The Original Turtle Trading Rules*. The 23 ETFs stand in for the Turtles' futures: US and international equity, real estate, Treasuries, credit, precious metals, energy, agriculture and six currencies. Prices are adjusted for distributions, so long positions earn them and short positions pay them.

- **N** is the 20-day Wilder average of the daily true range. A unit is 1% of the sizing account divided by N, in shares.
- **System 1** buys a break above the prior 20-day high (shorts a break below the 20-day low) and exits at the opposite 10-day channel. It skips a breakout when the previous one in that ETF, taken or not, would have made money, and then waits for a 55-day breakout instead.
- **System 2** trades every 55-day breakout and exits at the opposite 20-day channel.
- **Both** add a unit every ½N in the trade's favour up to 4 units, and move every stop to 2N behind the latest fill. Portfolio limits allow 6 units in one direction per sector, 10 per group of sectors and 12 in total.
- **Orders** are stops that fill at the trigger price, or at the open when the market gaps through it. Cash earns the T-bill and borrowing pays it, so positions earn their return over the T-bill, as futures do. There is no margin limit.

Each run starts with $1 million on January 2, 2008, the first year all 23 ETFs had enough history. The benchmarks hold SPY, or the 23 ETFs in equal weights rebalanced daily, with no costs.

To reproduce, run from the repository root with the research requirements (`experiments/market_state/requirements.txt`) installed:

```sh
python -m experiments.turtle.study --fetch
python -m unittest experiments.turtle.test_study
```

`--fetch` downloads the Yahoo bars into `data/turtle/raw/`; later runs without it read those files. Yahoo revises its history, so compare the input hashes in [`summary.json`](../../pages/research/turtle/summary.json) before comparing results. Output goes to `data/turtle/run/`, including every trade and each strategy's daily equity.

## Coverage and limits

- **ETFs are not the Turtles' futures.** Commodity ETFs such as USO and UNG lose value when they roll their futures, so their trends differ from a back-adjusted futures series. Unit sizes would not shrink in futures: a currency or Treasury contract moves about as much relative to its value as the fund that tracks it, so its units are as large.
- **The leverage is not available to most accounts.** Average gross exposure of 13× and peaks above 50× need futures or portfolio margin. The run charges no margin interest above the T-bill and no short borrow fees, so real costs would be higher.
- **One market history.** Nineteen years and 23 correlated ETFs give wide intervals: the Sharpe ratios above could each be off by about 0.4.
- **Rule details the sources leave open** were fixed in the protocol: what counts as a winning breakout for the System 1 skip rule, the order of orders inside a daily bar, and processing ETFs in table order when limits bind.
- **Ruin.** The protocol did not say what happens if an account reaches zero. The run stops trading it at that session and counts the account as worth zero from then on. Only System 1 at 10 bp per side reached zero.

## Sources

- Curtis Faith, *The Original Turtle Trading Rules* (2003)
- Curtis Faith, *Way of the Turtle* (McGraw-Hill, 2007)
- Yahoo Finance daily bars for the 23 ETFs and the 13-week T-bill (^IRX)
