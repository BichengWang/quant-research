# What does trading the TradingAgents forecasts return?

**A strategy that trades every published forecast made 7.9% after costs from June 1 to December 31, 2026, with 5.4% yearly volatility and a 2.7% largest drop. SPY lost 3.4%.** Its Sharpe ratio is 2.4, with a 95% range of 0.2 to 4.5. It was almost market-neutral, and its alpha against SPY has a t-statistic of 1.9; about 2 is needed to rule out luck. Shorts made all of the profit and longs lost money. Forecasts come from the AI reports on [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/). Everything runs again each day after the close: the [Evaluation page](https://altairworld.com/evaluation) shows the latest result, its [data file](https://bichengwang.github.io/quant-research/research/forecast-evaluation/report.json) is public, and a [monthly report](../../pages/research/forecast-evaluation/monthly/index.html) is added on the first.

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

Of 3,424 reports, 442 could not be traded: 188 had a target on the other side of the price from the rating, 147 had no rating, 60 gave no length of time, 46 had a missing or misread price or target, and one was written too late.

## Results

From the open of June 1 to the close of December 31, 2026, 149 sessions:

| Investment | Total return | Volatility | Sharpe | Sortino | Largest drop |
|---|---:|---:|---:|---:|---:|
| Forecast strategy, after costs | 7.9% | 5.4% | 2.41 | 4.31 | 2.7% |
| SPY | −3.4% | 17.4% | −0.25 | −0.35 | 11.6% |
| QQQ | −9.8% | 28.0% | −0.48 | −0.67 | 19.9% |
| SOXX | −27.6% | 64.1% | −0.53 | −0.73 | 43.4% |

| Strategy statistic | Value |
|---|---:|
| Alpha against SPY, a year | 12.6% |
| t-statistic of alpha | 1.87 |
| Beta to SPY | −0.08 |
| Average of the worst 5% of days | −0.7% |
| Long plus short, average | 37% of equity |
| Long less short, average | −2% of equity |
| Traded value a year ÷ equity | 11.9 |
| Trading costs paid | 0.7% of equity |

It gained in all seven months, from 0.05% in September to 2.8% in October.

### Where the profit came from

| Side | Positions | Profit, share of equity | Mean return per position | Average gain ÷ average loss | Sessions held |
|---|---:|---:|---:|---:|---:|
| Long | 98 | −1.7% | −0.4% | 0.64 | 25 |
| Short | 136 | 9.5% | 6.4% | 1.46 | 18 |

No stock decided it: the largest gain, NBIS, was 1.0% of equity, and the largest loss, POOL, 0.8%.

### Profit by ticker group

Each ticker is in one group, so the groups add up to the whole strategy. The lists are in [`metrics.py`](../../experiments/forecast_evaluation/metrics.py); "Other" is every ticker not listed.

| Group | Tickers | Positions | Profit, share of equity | From longs | From shorts | Sharpe | t of alpha |
|---|---:|---:|---:|---:|---:|---:|---:|
| Index | 4 | 20 | 0.4% | 0.1% | 0.4% | 1.31 | 1.46 |
| AI | 20 | 88 | 6.1% | −0.4% | 6.4% | 2.06 | 1.97 |
| Big | 8 | 33 | 0.6% | 0.4% | 0.2% | 0.90 | 0.65 |
| Alpha | 8 | 27 | 0.4% | −0.2% | 0.5% | 0.39 | 0.46 |
| Candidates | 20 | 40 | 0.5% | −0.2% | 0.6% | 0.49 | 0.30 |
| Other | 15 | 26 | −0.2% | −1.5% | 1.3% | −0.10 | −0.04 |

AI stocks made 6.1 of the 7.8 points of profit, all of it from shorts.

### One rule changed

| Change | Total return | Volatility | Sharpe | t of alpha |
|---|---:|---:|---:|---:|
| The strategy | 7.9% | 5.4% | 2.41 | 1.87 |
| No costs | 8.8% | 5.4% | 2.68 | 2.07 |
| Double costs | 7.0% | 5.4% | 2.14 | 1.68 |
| One session late | 8.7% | 5.0% | 2.87 | 2.01 |
| Every position at full size | 15.7% | 12.2% | 2.08 | 1.87 |

Sizing by expected return improved the Sharpe ratio from 2.08 to 2.41, a small gain next to its uncertainty.

## The forecasts themselves

Forecasts whose full horizon had passed by December 31, 2026:

| Expected return | Forecasts | Mean expected | Mean realized | Against the market |
|---|---:|---:|---:|---:|
| Below −10% | 69 | −16.9% | −21.7% | −8.9% |
| −10% to −5% | 100 | −7.0% | −14.7% | −4.0% |
| −5% to 0% | 140 | −2.6% | −8.8% | −1.5% |
| 0% to 5% | 178 | 0.7% | −6.3% | −3.0% |
| 5% to 10% | 24 | 7.5% | −11.0% | −0.5% |
| 10% or more | 15 | 12.9% | −7.8% | −3.7% |

| Statistic | Forecasts | Value | 95% range | t |
|---|---:|---:|---:|---:|
| Market-adjusted return in the rating's direction | 315 | 3.4% | −2.3% to 9.2% | 1.41 |
| Buys' market-adjusted return less sells' | 315 | −4.5% | −17.4% to 8.3% | −0.83 |
| Rank correlation of expected and realized return (IC) | 390 | 0.03 | −0.16 to 0.21 | 0.34 |
| Realized return per 1% of expected return | 526 | 0.74% | 0.01% to 1.46% | 2.40 |
| Forecast error saved against assuming no change | 512 | 3.3% | −8.1% to 14.7% | 0.68 |

The most negative forecasts were followed by the largest falls. Positive forecasts were not followed by gains, which is why longs lost money.

### Forecasts by ticker group

| Group | Forecasts | Mean expected | Mean realized | Market-adjusted, in the rating's direction | t | Forecast error saved |
|---|---:|---:|---:|---:|---:|---:|
| Index | 173 | −1.6% | −6.6% | −0.6% | — | 5.0% |
| AI | 123 | −4.9% | −26.6% | 8.0% | 1.09 | 17.5% |
| Big | 79 | −1.3% | 2.8% | −1.5% | −0.58 | −5.6% |
| Alpha | 29 | −1.9% | −14.9% | 3.0% | — | 15.5% |
| Candidates | 49 | −2.1% | −2.4% | 0.6% | — | −56.2% |
| Other | 73 | −8.0% | −13.1% | 5.3% | 1.05 | 10.0% |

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

## Limits

- **Seven months of one market.** Most of these stocks fell, which suits a book whose profit came from shorts.
- **Not a blind test.** Simpler books on the same ratings had been run on these months before the rules were fixed.
- **Nothing before May 31, 2026.** That is the day the first report was run. Running today's models on earlier dates would not test them: they may already know what happened.
- **Short forecasts end first.** 2,643 forecasts were still open, mostly those of three months or longer. The strategy trades them; the forecast tables leave them out.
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
