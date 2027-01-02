# Trading protocol for the TradingAgents forecasts

Written January 2, 2027, before this strategy was run. Simpler books that used only the ratings had already been run on the same months, so this fixes the rules but is not a blind test. Later changes go in a dated section at the end.

## The pipeline

Each step is one module of [`experiments/forecast_evaluation/`](../experiments/forecast_evaluation/) and uses only the output of the step before it and prices.

| Step | Module | In | Out |
|---|---|---|---|
| 1. Forecast | `forecasts.py` | Public report index | Clean forecasts: direction, expected return, horizon, and when each became public |
| 2. Trade | `strategy.py` | Forecasts, past prices | A target weight per stock and session |
| 3. Evaluate | `evaluation.py` | Target weights, prices | Daily returns and positions after costs, closed trades, and each ended forecast's realized return |
| 4. Report | `metrics.py`, `report.py` | Evaluation | Statistics, the data file for the website, and the monthly report |

## Strategy

| Rule | Definition |
|---|---|
| Direction | Long for Buy and Overweight, short for Sell and Underweight, flat for Hold |
| Expected return | ln(price target ÷ price in the report) |
| Size | 5% of equity × min(1, \|expected return\| ÷ expected risk). Expected risk is the stock's daily volatility over the last 63 sessions × √(sessions in the horizon) |
| Entry | The first open after the report was written |
| Exit | The first open after one of: the horizon ends, a close reaches the target, or the same model publishes a newer report on the stock |
| Horizon | The longest length of time the report states |
| No trade | No rating, target or stated horizon; a target on the other side of the price from the rating; or a price or target that was misread. Such a report still replaces the model's older one |
| Several models | A stock's weight is the average over all models with a live forecast on it, Hold counting as zero |
| Limit | Long plus short at most 100% of equity; above that all weights shrink together |
| Trading | Positions are re-sized when a target weight changes and the gap is at least 0.5% of equity |
| Costs | 10 basis points of every traded dollar and a 1% yearly fee on shorted stock. Cash earns nothing |

Nothing is tuned. The 5%, 63 sessions, 10 basis points and 0.5% come from this repository's earlier studies or are round numbers.

## What is reported

Results are amounts, never counts of right and wrong calls.

- **The strategy:** total and yearly return, volatility, Sharpe with a bootstrap interval, Sortino, drawdown, alpha and beta against SPY with a t-statistic, skew, tail losses, exposure, turnover and cost, beside holding SPY, QQQ and SOXX.
- **Its sources:** profit from longs and shorts, by stock, and per trade.
- **Its robustness:** without costs, with double costs, one session late, and with every position at full size instead of sized by expected return.
- **The forecasts:** expected against realized returns, their rank correlation, forecast error against assuming no change, and market-adjusted return by rating and by holding time.

## Change on January 2, 2027: complete the forecasts

Made after the first results had been seen. The strategy, `strategy.py`, is unchanged.

- **What was wrong.** The public index leaves out the rating, target or horizon of 222 reports, mostly from June, and most of those reports state them in their final decision. Step 1 read only the index, so the strategy skipped them.
- **Change.** Step 1 now reads those fields from the report. A report that gives no price uses the last close on or before its analysis date instead of being skipped.
- **Effect.** The total return through December 31, 2026 fell from 7.9% to 6.7%, the Sharpe ratio from 2.41 to 2.03, and the t-statistic of alpha from 1.87 to 1.45.
