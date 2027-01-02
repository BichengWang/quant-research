# What does trading the TradingAgents forecasts return?

**A strategy that trades every published forecast made 6.7% after costs from June 1 to December 31, 2026, with 5.5% yearly volatility and a 2.7% largest drop. SPY lost 3.4%.** That is not yet clearly more than luck: its Sharpe ratio is 2.0 with a 95% range of −0.5 to 4.3, and its alpha against SPY has a t-statistic of 1.4, where about 2 is needed. Shorts made all of the profit and longs lost money. Forecasts come from the AI reports on [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/). Everything runs again each day after the close: the [Evaluation page](https://altairworld.com/evaluation) shows the latest result, its [data file](https://bichengwang.github.io/quant-research/research/forecast-evaluation/report.json) is public, and a [monthly report](../../pages/research/forecast-evaluation/monthly/index.html) is added on the first.

## Four steps

Each step is one module of [`experiments/forecast_evaluation/`](../../experiments/forecast_evaluation/). It uses only prices and what the step before it hands on.

| Step | Module | Hands on |
|---|---|---|
| 1. Forecast | `forecasts.py` | Each report as direction, expected return, horizon and the day it became public |
| 2. Trade | `strategy.py` | A target weight per stock and session |
| 3. Evaluate | `evaluation.py` | Daily returns and positions after costs, every trade, and the realized return of each ended forecast |
| 4. Report | `metrics.py`, `report.py`, `monthly.py` | Statistics, the website's data file and the monthly page |

## Strategy

The rules were written into a [protocol](../forecast-evaluation-protocol.md) before the strategy was run, and nothing was tuned.

| Rule | Definition |
|---|---|
| Direction | Long for Buy and Overweight, short for Sell and Underweight, flat for Hold |
| Size | 5% of equity × min(1, expected return ÷ expected risk). Expected return is ln(target ÷ price). Expected risk is the stock's daily volatility over 63 sessions × √(sessions in the horizon) |
| Entry | The first open after the report was written |
| Exit | The next open after the horizon ends, a close reaches the target, or the same model publishes a newer report on the stock |
| Several models | The average of all models with a live forecast on the stock, Hold counting as zero |
| Limit | Long plus short at most 100% of equity |
| Costs | 10 basis points of every traded dollar and 1% a year on shorted stock. Cash earns nothing |

The code is [`strategy.py`](../../experiments/forecast_evaluation/strategy.py). Every result names the version it used: `report.json`, the Evaluation page and the monthly reports give that file's SHA-256 hash and a link to the commit that last changed it. `shasum -a 256 experiments/forecast_evaluation/strategy.py` prints the same hash.

Of 3,424 reports, 276 could not be traded: 190 had a target on the other side of the price from the rating, 56 gave no length of time, 28 had a misread price or no usable target, one had no rating, and one was written too late.

The public index leaves out the rating, target or horizon of 222 reports. Where the report's own final decision states them, they are read from there and kept in [`report_decisions.json`](../../experiments/forecast_evaluation/report_decisions.json). A report without a price uses the last close it could have seen.

## Results

From the open of June 1 to the close of December 31, 2026, 149 sessions:

| Investment | Total return | Volatility | Sharpe | Sortino | Largest drop |
|---|---:|---:|---:|---:|---:|
| Forecast strategy, after costs | 6.7% | 5.5% | 2.03 | 3.70 | 2.7% |
| SPY | −3.4% | 17.4% | −0.25 | −0.35 | 11.6% |
| QQQ | −9.8% | 28.0% | −0.48 | −0.67 | 19.9% |
| SOXX | −27.6% | 64.1% | −0.53 | −0.73 | 43.4% |

| Strategy statistic | Value |
|---|---:|
| Alpha against SPY, a year | 11.1% |
| t-statistic of alpha | 1.45 |
| Beta to SPY | 0.00 |
| Average of the worst 5% of days | −0.6% |
| Long plus short, average | 43% of equity |
| Long less short, average | 4% of equity |
| Traded value a year ÷ equity | 12.0 |
| Trading costs paid | 0.7% of equity |

It gained in five of seven months.

### Money at work by month

| Month | Return | Volatility | Invested, long plus short | Stocks held |
|---|---:|---:|---:|---:|
| June | −1.8% | 3.2% | 24% | 18 |
| July | 2.4% | 3.8% | 21% | 21 |
| August | 0.5% | 2.4% | 19% | 20 |
| September | −0.5% | 3.0% | 21% | 22 |
| October | 3.2% | 7.5% | 70% | 60 |
| November | 0.8% | 9.0% | 72% | 59 |
| December | 2.0% | 5.6% | 74% | 64 |

The line is flatter until late September because less was invested, not because the forecasts were steadier. Most reports in July and August covered 14 tickers; from September 28 they covered about 60. More stocks at up to 5% each puts more money at work, so gains and losses grow with it. Most of the evidence therefore comes from the last three months.

### Where the profit came from

| Side | Positions | Profit, share of equity | Mean return per position | Average gain ÷ average loss | Sessions held |
|---|---:|---:|---:|---:|---:|
| Long | 103 | −1.9% | −0.5% | 0.69 | 30 |
| Short | 135 | 8.5% | 6.3% | 1.52 | 19 |

No stock decided it: the largest gain, ARM, was 1.0% of equity, and the largest loss, POOL, 0.8%.

### Profit by ticker group

Each ticker is in one group, so the groups add up to the whole strategy. The lists are in [`metrics.py`](../../experiments/forecast_evaluation/metrics.py); "Other" is every ticker not listed.

| Group | Tickers | Positions | Profit, share of equity | From longs | From shorts | Sharpe | t of alpha |
|---|---:|---:|---:|---:|---:|---:|---:|
| Index | 4 | 21 | 0.5% | 0.2% | 0.4% | 1.53 | 1.76 |
| AI | 20 | 90 | 5.1% | −0.2% | 5.3% | 1.91 | 1.61 |
| Big | 8 | 29 | −0.3% | −0.4% | 0.1% | −0.35 | −0.21 |
| Alpha | 8 | 26 | 0.4% | −0.1% | 0.5% | 0.40 | 0.49 |
| Candidates | 20 | 40 | 0.5% | −0.1% | 0.6% | 0.58 | 0.40 |
| Other | 20 | 32 | 0.4% | −1.2% | 1.6% | 0.25 | 0.27 |

AI stocks made 5.1 of the 6.7 points of profit, all of it from shorts.

### One rule changed

| Change | Total return | Volatility | Sharpe | t of alpha |
|---|---:|---:|---:|---:|
| The strategy | 6.7% | 5.5% | 2.03 | 1.45 |
| No costs | 7.5% | 5.4% | 2.29 | 1.62 |
| Double costs | 5.9% | 5.5% | 1.80 | 1.30 |
| One session late | 6.9% | 5.1% | 2.23 | 1.52 |
| Every position at full size | 16.3% | 12.3% | 2.14 | 1.66 |

Sizing by expected return has not helped so far: full-size positions had a slightly higher Sharpe ratio, a small gap next to its uncertainty.

## The forecasts themselves

Forecasts whose full horizon had passed by December 31, 2026:

| Expected return | Forecasts | Mean expected | Mean realized | Against the market |
|---|---:|---:|---:|---:|
| Below −10% | 94 | −17.4% | −24.0% | −8.9% |
| −10% to −5% | 115 | −7.1% | −16.9% | −5.5% |
| −5% to 0% | 149 | −2.5% | −8.8% | −1.3% |
| 0% to 5% | 198 | 0.9% | −7.0% | −2.8% |
| 5% to 10% | 32 | 7.4% | −13.0% | −2.9% |
| 10% or more | 30 | 16.3% | −16.4% | −7.9% |

| Statistic | Forecasts | Value | 95% range | t |
|---|---:|---:|---:|---:|
| Market-adjusted return in the rating's direction | 345 | 4.3% | −2.5% to 11.2% | 1.49 |
| Buys' market-adjusted return less sells' | 345 | −4.3% | −17.5% to 8.9% | −0.77 |
| Rank correlation of expected and realized return (IC) | 479 | −0.00 | −0.17 to 0.16 | −0.03 |
| Realized return per 1% of expected return | 618 | 0.58% | −0.01% to 1.17% | 2.33 |
| Forecast error saved against assuming no change | 603 | −0.2% | −12.7% to 12.3% | −0.04 |

The most negative forecasts were followed by the largest falls, but the most positive ones were followed by falls too, which is why longs lost money.

### Forecasts by ticker group

| Group | Forecasts | Mean expected | Mean realized | Market-adjusted, in the rating's direction | t | Forecast error saved |
|---|---:|---:|---:|---:|---:|---:|
| Index | 185 | −1.6% | −7.5% | −0.3% | — | 4.6% |
| AI | 159 | −5.6% | −29.8% | 9.9% | 1.31 | 15.8% |
| Big | 95 | −0.3% | 1.4% | −1.6% | −0.67 | −12.5% |
| Alpha | 33 | 0.1% | −16.3% | 2.1% | — | 9.2% |
| Candidates | 57 | −0.4% | −5.4% | 0.9% | — | −63.2% |
| Other | 89 | −8.0% | −10.8% | 4.9% | 1.00 | 1.1% |

No group's forecasts are clearly better than luck yet. A dash means too few tickers or months for a t-statistic.

## Definitions

- **Against the market.** Each day's return less the stock's beta times SPY's, added up from the first close after the report. Beta uses the 126 sessions before the report and is pulled a third of the way to 1. Sector moves remain.
- **Rank IC.** Expected and market-adjusted returns are ranked within each analysis date with at least five tickers, per unit of risk.
- **Forecast error saved.** One minus the squared target error over the squared price change, per unit of risk. Below zero, assuming no change was closer.
- **When a forecast ends.** At the longest length of time it states: "4-6 weeks" ends after six weeks.
- **Ranges.** Forecast errors are clustered by ticker and month; fewer than 20 forecasts, five tickers or five months gives no range. The Sharpe range is a block bootstrap of daily returns, and the t-statistic of alpha uses Newey-West errors.
- **Profit per position.** Daily profit ÷ the day's starting equity, added up. A position's return divides that by its average weight.
- **Bad data.** A report price more than 5% from every close in the five sessions up to it, or a target over three times above or below the price, counts as misread.

## Checks

- Cutting the price history at 150 dates and recomputing left every earlier target weight unchanged, so no decision used later prices or reports.
- Profit by stock and by trade adds up to the account's daily returns. Trading runs in the repository's tested shared-cash engine, [`backtest/engine.py`](../../backtest/engine.py).

## Correction

Until January 2, 2027 this study used only the public index and dropped the reports it lists incompletely, mostly from June. It gave a return of 7.9%, a Sharpe ratio of 2.41 and an alpha t-statistic of 1.87. The strategy itself did not change.

## Limits

- **Seven months of one market.** Most of these stocks fell, which suits a book whose profit came from shorts.
- **Not a blind test.** Simpler books on the same ratings had been run on these months before the rules were fixed.
- **Nothing before May 31, 2026.** That is the day the first report was run. Running today's models on earlier dates would not test them: they may already know what happened.
- **Short forecasts end first.** 2,719 forecasts were still open, mostly those of three months or longer. The strategy trades them; the forecast tables leave them out.
- **Models covered different stocks and dates,** so their results are not a ranking. The [model comparison](altair-tradingagents.md) pairs them on shared calls.

## Reproduce

```bash
run="uv run --no-project --python 3.13 --with-requirements experiments/forecast_evaluation/requirements.txt python -m"
$run experiments.forecast_evaluation.pipeline --output data/forecast-evaluation/report.json --steps data/forecast-evaluation/steps
$run experiments.forecast_evaluation.monthly --month 2026-11 --output-dir data/forecast-evaluation/monthly
$run unittest tests.experiments.test_forecast_evaluation
```

`--steps` saves each step's output as CSV, and `--end YYYY-MM-DD` sets the last price date. The report index always holds the newest forecasts, and Yahoo revises prices, so a later run moves results slightly.

The forecasts are AI-generated research published for testing and information only; this study is not financial or investment advice.
