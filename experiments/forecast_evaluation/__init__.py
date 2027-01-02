"""Published AI forecasts as a trading strategy: forecast, trade, evaluate, report.

1. `forecasts.py` reads and cleans the forecasts.
2. `strategy.py` turns them into target weights.
3. `evaluation.py` trades the weights and measures ended forecasts.
4. `metrics.py` and `report.py` describe the results; `monthly.py` writes a finished month's page.

`pipeline.py` runs the steps in order. `prices.py` downloads the prices they share.
"""
