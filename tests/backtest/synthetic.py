"""Synthetic multi-symbol prices for the portfolio tests."""

import numpy as np

from quant_research.market import Bar


def walks(days, symbols, seed, *, dividends=False):
    """Random walks with overnight gaps, each symbol more volatile than the last; quarterly dividends when asked."""
    rng = np.random.default_rng(seed)
    out = {}
    for k, symbol in enumerate(symbols):
        price, bars = 40.0 + 10 * k, []
        for i, day in enumerate(days):
            opening = price * (1 + rng.normal(0, 0.005))
            price = opening * (1 + rng.normal(0.0003, 0.01 * (k + 1)))
            bars.append(Bar(day, opening, price, price, 0.2 if dividends and i % 63 == 30 else 0.0))
        out[symbol] = bars
    return out
