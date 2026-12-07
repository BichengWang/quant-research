"""Choose a sizing pair on training data, then score it on a later holdout."""

from collections.abc import Mapping, Sequence
from datetime import date
from itertools import product
from statistics import fmean

from quant_research.engine import Execution, backtest
from quant_research.market import Bar
from quant_research.td9 import Sizing, signals_at_open

BUY_GRID = (0.20, 0.40, 0.60, 0.80, 1.00)
SELL_GRID = (0.10, 0.25, 0.50, 0.75, 1.00)


def optimize(
    markets: Mapping[str, Sequence[Bar]], train_start: date, train_end: date,
    holdout_start: date, holdout_end: date, execution: Execution,
):
    if not markets:
        raise ValueError("at least one ticker is required")
    if not train_start < train_end < holdout_start < holdout_end:
        raise ValueError("training and holdout must be separate, chronological date ranges")

    signals = {symbol: signals_at_open(bars, "weekly") for symbol, bars in markets.items()}

    def evaluate(sizing, start, end):
        return {symbol: backtest(bars, signals[symbol], start, end, sizing, execution)
                for symbol, bars in markets.items()}

    ranking = []
    for buy, sell in product(BUY_GRID, SELL_GRID):
        sizing = Sizing(buy, sell)
        training = evaluate(sizing, train_start, train_end)
        score = min(row.calmar for row in training.values())
        average_cagr = fmean(row.cagr or 0 for row in training.values())
        worst_drawdown = max(row.max_drawdown for row in training.values())
        ranking.append((score, average_cagr, -worst_drawdown, sizing, training))
    ranking.sort(key=lambda row: row[:3], reverse=True)
    chosen = ranking[0][3]

    # These comparisons are fixed, not selected or ranked using holdout returns.
    comparisons = dict.fromkeys((chosen, Sizing(0.75, 0.25), Sizing(0.50, 0.50)))
    holdout = [(sizing, evaluate(sizing, holdout_start, holdout_end)) for sizing in comparisons]
    return chosen, ranking, holdout
