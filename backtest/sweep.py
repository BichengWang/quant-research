"""Replay many strategies on one panel, in parallel, for the checks in `backtest.validation`."""

import os
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from typing import Mapping

import pandas as pd

from .data import Panel
from .engine import Execution, run
from .strategies import Strategy

_job: dict = {}


def grid(kind, **options) -> dict[str, Strategy]:
    """Every combination of `options` as `kind(**combination)`, keyed by the settings that vary.

    A list is a set of values to try; anything else is passed as is. A grid with nothing to vary has
    one entry, keyed by the empty string.
    """
    choices = {k: v if isinstance(v, list) else [v] for k, v in options.items()}
    varying = [k for k, v in choices.items() if len(v) > 1]
    out = {}
    for values in product(*choices.values()):
        settings = dict(zip(choices, values))
        out[", ".join(f"{k}={settings[k]}" for k in varying)] = kind(**settings)
    return out


def _start(panel, execution, start, end, benchmark):
    _job.update(panel=panel, execution=execution, start=start, end=end, benchmark=benchmark)


def _replay(item):
    name, strategy = item
    panel = _job["panel"]
    result = run(panel, strategy.weights(panel), _job["execution"], start=_job["start"], end=_job["end"],
                 benchmark=_job["benchmark"])
    return name, result.returns, result.summary()


def sweep(panel: Panel, strategies: Mapping[str, Strategy], execution: Execution = Execution(), *,
          start=None, end=None, benchmark: str | pd.Series | None = None, workers: int | None = None
          ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily returns (sessions × strategies) and one summary row per strategy.

    Each worker process receives the panel once. A replay whose account was wiped out returns 0 on
    the sessions after it. `workers=1` runs in this process.
    """
    items = list(strategies.items())
    workers = min(workers or os.cpu_count() or 1, len(items))
    if workers <= 1:
        _start(panel, execution, start, end, benchmark)
        try:
            results = list(map(_replay, items))
        finally:
            _job.clear()
    else:
        with ProcessPoolExecutor(workers, initializer=_start,
                                 initargs=(panel, execution, start, end, benchmark)) as pool:
            results = list(pool.map(_replay, items, chunksize=max(1, len(items) // (4 * workers))))
    returns = pd.DataFrame({name: r for name, r, _ in results})
    returns = returns.fillna(0.0)
    summaries = pd.DataFrame([dict(strategy=name, **s) for name, _, s in results]).set_index("strategy")
    return returns, summaries
