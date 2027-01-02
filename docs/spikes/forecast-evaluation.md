# Do TradingAgents forecasts beat chance?

**Not so far. None of six measures of the 532 forecasts that had ended by December 31, 2026 differs clearly from chance.** A portfolio that traded every rating made 18.5% after costs from June 1 while SPY lost 3.4%, but it was net short in a falling market: its alpha against SPY has a t-statistic of 1.0, and about 2 is needed to rule out luck. Forecasts come from the AI reports on [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/). The evaluation runs again every day; the [Evaluation page](https://altairworld.com/evaluation) shows the latest result and its [data file](https://bichengwang.github.io/quant-research/research/forecast-evaluation/latest.json) is public. On the first of each month a [monthly report](../../pages/research/forecast-evaluation/monthly/index.html) records how the month went.

## Results

Ended forecasts through December 31, 2026. The range is for the difference from chance.

| Measure | Forecasts | Result | By chance | 95% range of the difference |
|---|---:|---:|---:|---:|
| Return from following the ratings | 315 | 3.4% | 0% | −2.3% to 9.2% |
| Buy ratings minus sell ratings | 315 | −4.5% | 0% | −17.4% to 8.3% |
| Ratings on the right side of the market | 315 | 54.9% | 56.1% | −5.7 to 3.4 points |
| Rank correlation of targets and returns (IC) | 390 | 0.03 | 0 | −0.16 to 0.21 |
| Price targets reached | 358 | 66.8% | 64.4% | −6.3 to 11.1 points |
| Target accuracy over assuming no change | 515 | 3.3% | 0% | −8.1% to 14.6% |

The portfolio and three funds from the open of June 1 to the close of December 31, 2026:

| Investment | Total return | Volatility | Sharpe ratio | Largest drop |
|---|---:|---:|---:|---:|
| Ratings portfolio, after costs | 18.5% | 30.5% | 1.09 | 13.9% |
| SPY | −3.4% | 17.3% | −0.25 | 11.6% |
| QQQ | −9.8% | 27.9% | −0.48 | 19.9% |
| SOXX | −27.6% | 63.9% | −0.53 | 43.4% |

- **Most ratings were sells.** On average the portfolio was 36% net short, and its beta to SPY was −1.3 because the stocks it shorted move more than the market.
- **Buys did not do better than sells.** That gap is what separates picking stocks from being short while prices fall.

## How the portfolio trades

It is the book of [the model comparison](altair-tradingagents.md), fed with one rating per stock and date.

| Step | Rule |
|---|---|
| Signal | The side more than half of the models took on a stock and date: long for Buy or Overweight, short for Sell or Underweight. Otherwise no position. The page also shows each model's own book. |
| Entry | The first market open after the analysis date and after the last of those reports started. |
| Size | At each open, every position is reset to an equal share of equity, at most 5%. The rest stays in cash. |
| Exit | At the open after a newer rating closes or flips it, or at the close of its 21st session. |
| Costs | 10 basis points of every traded dollar. Borrowing stock is free, and cash earns nothing. |
| Funds | Bought at the portfolio's first open and held. All prices include dividends. |

The portfolio trades every rating when it was published, including those whose horizon is still open. Trading only ended forecasts would use knowledge of which ones have ended.

## How ended forecasts are scored

- **When a forecast ends.** At the longest length of time it states: "4-6 weeks" ends after six weeks. Forecasts that name only an event, such as the next earnings report, are left out.
- **Returns against the market.** Each day's return less the stock's beta times SPY's, added up from the first close after the report. Beta uses the 126 sessions before the report and is pulled a third of the way to 1. Sector moves remain.
- **Right side of the market.** Chance is what the same mix of buys and sells would score without knowing which stocks did better (Pesaran and Timmermann, 1992).
- **Rank IC.** Targets and later returns are ranked within each analysis date with at least five tickers, per unit of risk.
- **Targets reached.** A daily close after the report meets the target before the forecast ends. Chance is how often a price with no trend and the stock's past volatility would get there. Targets above and below the start weigh the same, so a falling market cannot flatter low ones.
- **Target accuracy.** One minus the squared target error over the squared price change, per unit of risk. Below zero, assuming no change was closer.
- **Ranges.** Errors are clustered by ticker and month and read against a t distribution. Fewer than 20 forecasts, five tickers or five months gives no range. Readings are corrected for the number of results tested together (Holm).
- **Bad data.** A starting price more than 5% from every close in the five sessions up to the report, a target over three times above or below the price, and a report written more than three days after its date are not used.

## Checks

- On random ratings and targets with the real returns, the return, spread, hit-rate and IC tests found skill in 1% to 4% of 400 runs, within the 5% allowed.
- The chance formula for targets predicted 57% at 12,014 earlier dates on the same stocks; 56% were reached.
- [`verify.py`](../../experiments/altair_tradingagents/verify.py)'s separate share-and-cash replay matched the portfolio and every model's book on every day.

## Limits

- **Nothing before May 31, 2026.** That is the day the first report was run. Running today's models on earlier dates would not test them: they may already know what happened.
- **Short forecasts end first.** 2,661 forecasts were still open, mostly those of three months or longer.
- **One market.** The period is seven months in which most of these stocks fell.
- **Models covered different stocks and dates,** so their results are not a ranking. The [model comparison](altair-tradingagents.md) pairs them on shared calls.

## Reproduce

```bash
python3 -m experiments.forecast_evaluation.evaluate --output data/forecast-evaluation/latest.json
python3 -m experiments.forecast_evaluation.monthly --month 2026-11 --output-dir data/forecast-evaluation/monthly
python3 -m unittest tests.experiments.test_forecast_evaluation
```

`--end YYYY-MM-DD` sets the last price date. The report index always holds the newest forecasts, and Yahoo revises prices, so a later run moves results slightly.

The forecasts are AI-generated research published for testing and information only; this study is not financial or investment advice.
