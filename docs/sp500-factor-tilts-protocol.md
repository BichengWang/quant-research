# Momentum and low-volatility tilts in the S&P 500: frozen protocol

**Question.** Do slow, long-only momentum and low-volatility tilts inside the S&P 500, as it stood on each date, beat holding the index after trading costs? The [indicator review](spikes/indicator-evidence.md) found that momentum and low beta were among the few published signals with a positive return after 2015, as long-short factors across all US stocks and before costs. This study tests the version an index investor could hold: 50 or 100 S&P 500 members, rebalanced monthly, from one account with costs. It replicates the rules on 1970–2014 and judges them on 2015–2026. Every rule, parameter, cost and verdict below was fixed on December 19, 2026, before any return was computed.

Profitability, the other signal the review favoured, is left out: the archive has no fundamentals and no identifiers that would link delisted members to a fundamentals source, and using current tickers only would bring back the survivorship bias this design avoids.

## What was known before the run

- The [indicator review](spikes/indicator-evidence.md) computed US long-short factor Sharpe ratios for 2015–2026: momentum 0.22, low beta 0.42 (0.10 since 2020), before costs, across all US stocks.
- The [weekly selection study](spikes/weekly-indicators.md) found that a weekly top-decile 12–1 momentum pick among S&P 500 members averaged 12.78 bp a week more than the equal-weight members in 2022–2026 and 2.18 bp a week less in 2010–2021, gross and on adjusted-close marks.

So the holdout is untouched for these portfolios, but not for the factors behind them.

## Decisions fixed before measuring outcomes

- **Inputs.** The S&P 500 archive with historical membership used by the [weekly selection study](spikes/weekly-indicators.md), checked against the same SHA-256 hashes: adjusted closes from January 2, 1968 and daily rosters from January 2, 1970, through December 2, 2026. Its adjusted closes include dividends. SPY's adjusted closes come from the same archive, which has them from January 3, 1995. The 13-week T-bill (^IRX) comes from Yahoo Finance from January 1968, frozen to a CSV whose SHA-256 hash goes into the results.
- **Sessions and members.** The sessions are every date on which the archive has a price. A stock is a member on a session if it is on the last roster dated on or before it.
- **Samples.** Development: decisions from January 30, 1970, replayed from cash from February 2, 1970 through December 31, 2014. The development stage cuts every price at December 31, 2014 before computing anything and writes its results and settings to `frozen.json`. Holdout: a replay from cash from January 2, 2015 through December 2, 2026, starting with the decision made at the close of December 31, 2014. The holdout stage refuses to run without `frozen.json` and checks that its settings are unchanged.
- **Decisions.** At the close of the last session of each month.
- **Eligibility.** Every arm picks from the members with a close on the decision session. The ranked arms also need a 12–1 momentum and a volatility:
  - *Momentum*: the close 21 sessions before the decision divided by the close 252 sessions before it, minus 1. Each of the two closes may be the last close in the 5 sessions up to that point.
  - *Volatility*: the standard deviation of the stock's daily returns over the 252 sessions ending at the decision, with at least 200 returns observed. A return counts only between two consecutive sessions that both have a close.
- **Arms.** Long only, equal weight, fully invested.
  - `ew`: every eligible member (the equal-weight index).
  - `mom50`, `mom100`: the 50 or 100 members with the highest momentum ([Jegadeesh and Titman 1993](https://doi.org/10.1111/j.1540-6261.1993.tb04702.x)).
  - `lowvol50`, `lowvol100`: the 50 or 100 with the lowest volatility ([Ang, Hodrick, Xing and Zhang 2006](https://doi.org/10.1111/j.1540-6261.2006.00836.x); [Baker, Bradley and Wurgler 2011](https://doi.org/10.2469/faj.v67.n1.4)). The S&P 500 Low Volatility Index uses the same 252-session window.
  - `combo50`, `combo100`: the 50 or 100 with the highest average of the momentum percentile rank and the inverted volatility percentile rank, both ranked among the eligible members.
  
  Ties go to the alphabetically first ticker. The six ranked arms are the family that the multiple-testing check covers.
- **Execution.** The backtest engine in [`backtest/`](../backtest/) replays one account per arm. Each decision trades at the close of the next session; the panel's open, close and adjusted close are all the archive's adjusted close and dividends are zero, because many delisted stocks have no opening prices before 2010 and the adjusted close already contains dividends. Every decision re-sizes every position to its target weight, with fractional shares. Costs: 5 bp of traded value per side. A stock without a close on the trading session keeps its position until the next decision that can trade it. After a stock's last close, the engine sells it at that close on the next session; there is no further delisting return. Stocks that leave the index stay held until the next decision.
- **Benchmarks.** SPY's total return (adjusted close) from the same close as the arm's first trade, the primary benchmark wherever it exists (1995 on); and the `ew` arm, which pays the same costs.
- **Statistics.** On daily returns over each sample:
  - CAGR, annualized volatility, max drawdown, annual turnover (traded value ÷ equity summed over the year; a full switch counts 200%) and the mean number of holdings.
  - Sharpe: mean ÷ standard deviation of daily returns over the T-bill (^IRX ÷ 100 ÷ 252, carried forward) × √252.
  - Against a benchmark: the active return (arm minus benchmark, daily), its annualized mean and tracking error, and the information ratio (IR) with a 95% stationary-bootstrap interval (`backtest.validation.sharpe_interval`: 2,000 draws, seed 0, Politis–White block length). The Sharpe difference with a 95% interval from a paired stationary bootstrap of both series (2,000 draws, seed 0, block length from the difference). CAPM alpha and beta from an ordinary least-squares fit of the arm's excess return on the benchmark's, alpha × 252.
  - Hansen's SPA test (`backtest.validation.spa`: 1,000 draws, seed 0) of the six ranked arms' daily returns against a benchmark's.
- **Causality check.** Before any replay, `backtest.validation.lookahead` re-runs every arm on the panel truncated at 8 decision days and the stage stops if any decision changes.

## Verdicts

On the holdout, at 5 bp a side:

1. **A tilt beats the index** if the SPA p-value (consistent) of the six ranked arms against SPY is below 0.05. An arm beats SPY if its IR interval against SPY is above zero.
2. **An arm improves risk-adjusted return** if its Sharpe-difference interval against SPY is above zero.
3. **An arm picks better stocks than the index holds** if its IR interval against `ew` is above zero; the SPA test against `ew` is reported beside it.

On development data, an arm replicates if its IR interval against `ew` is above zero over 1970–2014. SPY only exists from 1995, so the development comparison with it covers 1995–2014 and is descriptive.

## Descriptive, not verdicts

- The same arms at 0, 10 and 20 bp a side.
- The holdout split into 2015–2019 and 2020–2026, development by decade, and calendar-year returns of every arm.
- *Survivorship*: the three 50-stock arms restricted to stocks on the final roster (December 2, 2026), to show how much a current-constituent backtest would overstate them.
- *Delisting exposure*: the positions the engine closed after a stock's last price, their number and value. If each had lost a further 30% ([Shumway 1997](https://doi.org/10.1111/j.1540-6261.1997.tb03818.x)), the annual return lost would be at most their summed value × 0.3 ÷ equity ÷ years.
- *Data errors*: the return each arm earned on stock-days with a daily move above +100% or below −60% while held.

## Execution and proof

1. `experiments/factor_tilts/study.py` and `test_study.py`. Tests cover membership as of the decision date, the eligibility rules, rank ties, the combined rank, next-session execution, decisions unchanged by later prices, and the development stage reading no price after 2014.
2. `python -m experiments.factor_tilts.study development` writes `frozen.json` and the development results; `python -m experiments.factor_tilts.study holdout` refuses to run without it. Each runs once. The result is published whether or not any arm passes, without retuning.
