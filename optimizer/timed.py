"""Search a parameterized 9-bar TD9 strategy with Optuna; score the frozen winner once on a holdout.

Strategy parameters (θ):

    b_weekly  0/1    bar period: 0 daily, 1 weekly
    b_buy     0/1    trade buy setups
    b_sell    0/1    trade sell setups
    h_buy     int    bars to hold after a buy setup                 (only when b_buy = 1)
    h_sell    int    bars to hold after a sell setup                (only when b_sell = 1)
    x_base    float  position between trades, x equity (0 cash, 1 the stock)
    x_buy     float  position during a buy trade                   (only when b_buy = 1)
    x_sell    float  position during a sell trade, < 0 is a short  (only when b_sell = 1)
    b_rebalance 0/1  re-size the position on a schedule, so it does not drift
    w_rebalance int  weeks between re-sizings                       (only when b_rebalance = 1)

Long, short, long-short, step-aside and buy-and-hold are all points of this space. Every
position is capped at `size_max` times equity; borrowed cash pays `Execution.borrow_apr`.

Method:

* Every stock gets its own account with the same starting capital on its first day, and the
  portfolio is the sum of the accounts, never rebalanced: a day's return is the equity-weighted
  mean of the accounts' returns, so an account near zero equity carries almost no weight. The
  benchmark holds each stock's total return (dividends reinvested) the same way. Alpha and beta
  are measured against it.
* The search sees only the training window and a seeded random half of the stocks ("A").
  The frozen winner is then checked on the other half ("B") over the same window and on every
  stock over the later holdout window, together with the top training settings and baselines.
* Optuna's TPE sampler handles the binary, integer and conditional continuous parameters.
  A constrained objective passes its violations to the sampler, so it learns where the
  feasible region is; the winner is the best feasible trial.
* The winner's training Sharpe is deflated for the number and dispersion of trials (Bailey &
  López de Prado), and its neighbours are replayed to show whether it sits on a spike.
"""

import csv
import hashlib
import json
import multiprocessing
import time
import warnings
from bisect import bisect_left, bisect_right
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from math import e, sqrt
from pathlib import Path
from statistics import NormalDist, fmean, median

import numpy as np

from quant_research.batch import setup_signals
from quant_research.engine import Execution, Mark, exposure_orders, simulate
from quant_research.market import load_csv
from quant_research.snapshot import Calendar, checked_bytes, digest
from quant_research.td9 import Timed

from . import timed_report
from .universe import Split, Universe

EULER_GAMMA = 0.5772156649015329


@dataclass(frozen=True)
class Space:
    hold_max: int = 26
    rebalance_max: int = 52
    base_max: float = 1.5
    size_max: float = 3.0
    sell_min: float = -3.0
    sell_max: float = 1.0
    step: float = 0.05

    def __post_init__(self):
        if self.hold_max < 1 or self.rebalance_max < 1 or not 0 <= self.base_max <= self.size_max:
            raise ValueError("hold_max and rebalance_max must be positive and base_max within [0, size_max]")
        if not -self.size_max <= self.sell_min <= self.sell_max <= self.size_max:
            raise ValueError("sell sizes must lie within ±size_max")


@dataclass(frozen=True)
class Params:
    b_weekly: int = 0
    b_buy: int = 1
    b_sell: int = 0
    h_buy: int = 9
    h_sell: int = 9
    x_base: float = 0.0
    x_buy: float = 1.0
    x_sell: float = -1.0
    b_rebalance: int = 0
    w_rebalance: int = 52

    def __post_init__(self):
        if {self.b_weekly, self.b_buy, self.b_sell, self.b_rebalance} - {0, 1}:
            raise ValueError("binary parameters must be 0 or 1")

    @property
    def period(self) -> str:
        return "weekly" if self.b_weekly else "daily"

    def timed(self) -> Timed:
        return Timed(self.h_buy if self.b_buy else self.h_sell, self.x_base,
                     self.x_buy if self.b_buy else None, self.x_sell if self.b_sell else None, self.h_sell,
                     self.w_rebalance if self.b_rebalance else None)

    def active(self) -> dict:
        """The parameters that change behaviour; disabled legs drop their hold and size."""
        out = {"b_weekly": self.b_weekly, "b_buy": self.b_buy, "b_sell": self.b_sell, "x_base": self.x_base}
        if self.b_buy:
            out.update(h_buy=self.h_buy, x_buy=self.x_buy)
        if self.b_sell:
            out.update(h_sell=self.h_sell, x_sell=self.x_sell)
        out["b_rebalance"] = self.b_rebalance
        if self.b_rebalance:
            out["w_rebalance"] = self.w_rebalance
        return out

    @property
    def label(self) -> str:
        legs = []
        if self.b_buy:
            legs.append(f"buy → {self.x_buy:+.2f}× for {self.h_buy}")
        if self.b_sell:
            legs.append(f"sell → {self.x_sell:+.2f}× for {self.h_sell}")
        resized = f"; re-sized every {self.w_rebalance} weeks" if self.b_rebalance else ""
        return f"{self.period}: {'; '.join(legs) or 'no trades'}; between {self.x_base:.2f}×{resized}"

    @classmethod
    def suggest(cls, trial, space: Space) -> "Params":
        b_weekly = trial.suggest_int("b_weekly", 0, 1)
        b_buy = trial.suggest_int("b_buy", 0, 1)
        b_sell = trial.suggest_int("b_sell", 0, 1)
        x_base = trial.suggest_float("x_base", 0.0, space.base_max, step=space.step)
        params = cls(b_weekly, b_buy, b_sell, x_base=x_base)
        if b_buy:
            params = replace(params, h_buy=trial.suggest_int("h_buy", 1, space.hold_max),
                             x_buy=trial.suggest_float("x_buy", 0.0, space.size_max, step=space.step))
        if b_sell:
            params = replace(params, h_sell=trial.suggest_int("h_sell", 1, space.hold_max),
                             x_sell=trial.suggest_float("x_sell", space.sell_min, space.sell_max, step=space.step))
        if trial.suggest_int("b_rebalance", 0, 1):
            params = replace(params, b_rebalance=1, w_rebalance=trial.suggest_int("w_rebalance", 1, space.rebalance_max))
        return params


BASELINES = {  # strategies from the 9-bar study, on daily and weekly bars
    f"{name} ({'weekly' if weekly else 'daily'})": Params(weekly, *legs)
    for weekly in (0, 1)
    for name, legs in {
        "buy-and-hold": (0, 0, 9, 9, 1.0),
        "long 1x": (1, 0, 9, 9, 0.0, 1.0),
        "short 1x": (0, 1, 9, 9, 0.0, 1.0, -1.0),
        "long-short 1x": (1, 1, 9, 9, 0.0, 1.0, -1.0),
        "step aside": (0, 1, 9, 9, 1.0, 1.0, 0.0),
    }.items()
}


CONTROLS = {  # no signal: a constant stock position, never re-sized or re-sized on a schedule
    "80% stock, never re-sized": Params(1, 0, 0, x_base=0.8),
    "80% stock, re-sized yearly": Params(1, 0, 0, x_base=0.8, b_rebalance=1, w_rebalance=52),
    "90% stock, re-sized yearly": Params(1, 0, 0, x_base=0.9, b_rebalance=1, w_rebalance=52),
    "80% stock, re-sized quarterly": Params(1, 0, 0, x_base=0.8, b_rebalance=1, w_rebalance=13),
}
SEEDS = {**BASELINES, **CONTROLS}  # enqueued as the search's first trials


# --- objectives -----------------------------------------------------------------------------

DEFAULT_WEIGHTS = {"cagr": 1.0, "sharpe": 1.0, "sortino": 1.0, "alpha": 1.0, "max_drawdown": 2.0, "wiped": 1.0}


@dataclass(frozen=True)
class Objective:
    """Both kinds keep the portfolio's beta within [min_beta, max_beta] and at most `max_wiped` of
    the stock accounts wiped out. Sharpe, Sortino and drawdown otherwise reward holding less of
    the stock, which a 0.05× buy-and-hold does as well as any timing rule; at a beta near 1 the
    search compares timing at buy-and-hold's market risk.

    `constrained`: maximize one portfolio metric with drawdown at most `max_drawdown`.
    `weighted`: maximize a weighted sum of portfolio metrics, each divided by buy-and-hold's value
    (alpha by buy-and-hold's CAGR), minus drawdown and the share of wiped-out accounts. With the
    default weights buy-and-hold scores 1 + 1 + 1 + 0 - 2 - 0 = 1."""
    kind: str = "constrained"
    maximize: str = "sortino"
    max_drawdown: float = 0.40
    max_wiped: float = 0.01
    min_beta: float = 0.8
    max_beta: float = 1.2
    weights: dict = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))

    def __post_init__(self):
        if self.kind not in ("constrained", "weighted"):
            raise ValueError("objective must be constrained or weighted")
        if self.maximize not in ("sortino", "sharpe", "alpha", "cagr"):
            raise ValueError("maximize sortino, sharpe, alpha or cagr")
        if set(self.weights) - set(DEFAULT_WEIGHTS):
            raise ValueError(f"weights must be among {', '.join(DEFAULT_WEIGHTS)}")
        if self.min_beta > self.max_beta:
            raise ValueError("min_beta must not exceed max_beta")

    def value(self, m: dict, bench: dict) -> float:
        if self.kind == "constrained":
            return m[self.maximize]
        w = {**dict.fromkeys(DEFAULT_WEIGHTS, 0.0), **self.weights}
        return (w["cagr"] * m["cagr"] / bench["cagr"] + w["sharpe"] * m["sharpe"] / bench["sharpe"]
                + w["sortino"] * m["sortino"] / bench["sortino"] + w["alpha"] * m["alpha"] / bench["cagr"]
                - w["max_drawdown"] * m["max_drawdown"] / bench["max_drawdown"] - w["wiped"] * m["wiped_share"])

    def violations(self, m: dict) -> dict[str, float]:
        """Positive entries are broken constraints; Optuna reads these."""
        beta = m["beta"] if np.isfinite(m["beta"]) else 0.0
        out = {"beta_low": self.min_beta - beta, "beta_high": beta - self.max_beta,
               "wiped": m["wiped_share"] - self.max_wiped}
        if self.kind == "constrained":
            out["max_drawdown"] = m["max_drawdown"] / self.max_drawdown - 1
        return out


# --- portfolio statistics -------------------------------------------------------------------

def series_metrics(r: np.ndarray, b: np.ndarray, first: date, last: date) -> dict:
    """CAGR, Sharpe, Sortino, drawdown, alpha and beta of daily returns `r` against benchmark `b`."""
    equity = np.cumprod(1 + r)
    years = (last - first).days / 365.2425
    total = float(equity[-1] - 1)
    peak = np.maximum.accumulate(np.maximum(equity, 1.0))
    average, volatility = float(r.mean()), float(r.std(ddof=1))
    downside = sqrt(float(np.mean(np.minimum(r, 0.0) ** 2)))
    centered = b - b.mean()
    variance = float(centered @ centered)
    beta = float((r - average) @ centered) / variance if variance else float("nan")
    return {"cagr": (1 + total) ** (1 / years) - 1 if years and total > -1 else -1.0,
            "sharpe": sqrt(252) * average / volatility if volatility else 0.0,
            "sortino": sqrt(252) * average / downside if downside else 0.0,
            "max_drawdown": float(np.max(1 - equity / peak)),
            "alpha": 252 * (average - beta * float(b.mean())) if variance else float("nan"),
            "beta": beta, "days": len(r)}


def deflated_sharpe(r: np.ndarray, trial_sharpes: list[float], n_trials: int) -> dict:
    """Probability that the selected Sharpe beats the best of `n_trials` unskilled trials."""
    sr = float(r.mean() / r.std(ddof=1))
    centered = r - r.mean()
    g3 = float(np.mean(centered ** 3) / np.mean(centered ** 2) ** 1.5)
    g4 = float(np.mean(centered ** 4) / np.mean(centered ** 2) ** 2)
    sharpes = np.array([s for s in trial_sharpes if np.isfinite(s)]) / sqrt(252)
    out = {"n_trials": n_trials, "sharpe": sr * sqrt(252), "skew": g3, "kurtosis": g4, "dsr": None}
    if len(sharpes) < 2 or n_trials < 2:
        return out
    z = NormalDist().inv_cdf
    sr0 = float(np.std(sharpes, ddof=1)) * ((1 - EULER_GAMMA) * z(1 - 1 / n_trials)
                                            + EULER_GAMMA * z(1 - 1 / (n_trials * e)))
    spread = sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr * sr, 1e-12))
    out.update(expected_max_sharpe=sr0 * sqrt(252),
               dsr=NormalDist().cdf((sr - sr0) * sqrt(len(r) - 1) / spread))
    return out


# --- sharded evaluator ----------------------------------------------------------------------

def half(symbol: str, seed: int) -> str:
    return "AB"[hashlib.sha256(f"{seed}:{symbol}".encode()).digest()[-1] & 1]


def carry_in(targets: dict, first_day: date) -> dict:
    """Targets for a replay that opens on `first_day`: start at the exposure then in force."""
    current, later = 0.0, {}
    for day, exposure in targets.items():
        if day <= first_day:
            current = exposure
        else:
            later[day] = exposure
    return {first_day: current, **later}


@dataclass
class Book:
    symbol: str
    half: str
    gapped: bool
    bars: list
    days: list
    signals: dict  # period -> {open date: side}


def replay_stock(book: Book, params: Params, start: date, end: date, calendar: Calendar,
                 execution: Execution, min_sessions: int) -> tuple[dict, list[Mark]] | None:
    """One stock's account over [start, end]; None when it has too little history there."""
    a, b = bisect_left(book.days, start), bisect_right(book.days, end)
    if b - a < min_sessions:
        return None
    first, last = book.days[a], book.days[b - 1]
    targets = carry_in(params.timed().targets(book.bars, book.signals[params.period], params.period), first)
    curve: list[Mark] = []
    row = {"symbol": book.symbol, "half": book.half, "wiped": False, "error": None}
    try:
        summary = simulate(book.bars, exposure_orders(targets, execution), first, last, execution,
                           session_index=calendar.index if book.gapped else None, curve=curve)
        row.update(cagr=summary.cagr, max_drawdown=summary.max_drawdown, orders=summary.orders,
                   beat=summary.total_return > summary.benchmark_return)
    except ValueError as exc:
        if "lost the account" not in str(exc):
            row["error"] = str(exc)
            return row, []
        row.update(wiped=True, cagr=-1.0, max_drawdown=1.0, orders=None, beat=False)
    held = [m for m in curve if m.equity > 0]
    row["time_in_market"] = fmean(m.position != 0 for m in held) if held else 0.0
    row["gross_exposure"] = fmean(abs(m.position) / m.equity for m in held) if held else 0.0
    return row, curve


def accumulate(sums: np.ndarray, curve: list[Mark], index: dict, capital: float) -> None:
    """Add one account to the portfolio sums.

    The portfolio puts the same capital into every account on the account's first day and never
    rebalances, so a day's return is the equity-weighted mean of the accounts' returns. Rows:
    strategy equity at the prior close, strategy profit, benchmark value at the prior close and
    benchmark profit; the benchmark holds the stock's total return from the same first day.
    """
    equity, value = capital, 1.0
    for mark in curve:
        if mark.ret is not None:
            i = index[mark.day]
            sums[0, i] += equity / capital
            sums[1, i] += (mark.equity - equity) / capital
            sums[2, i] += value
            sums[3, i] += value * mark.benchmark
            value *= 1 + mark.benchmark
        equity = mark.equity


def _serve(conn, snapshot: Path, members: list[dict], seed: int, end: date, execution: Execution,
           min_sessions: int):
    calendar = Calendar.read(snapshot / "calendar.csv")
    books = []
    for member in members:
        path = snapshot / "prices" / f"{member['price_sha256']}.csv"
        checked_bytes(path, member["price_sha256"])
        bars = [bar for bar in load_csv(path) if bar.day <= end]
        signals = {period: setup_signals(bars, calendar, period) or {} for period in ("daily", "weekly")}
        books.append(Book(member["symbol"], half(member["symbol"], seed), member["input_status"] == "gapped",
                          bars, [bar.day for bar in bars], signals))
    conn.send(len(books))
    sessions = len(calendar.days)
    while (request := conn.recv()) is not None:
        params, start, stop, halves = request
        sums = np.zeros((4, sessions))
        rows = []
        for book in books:
            if book.half not in halves:
                continue
            result = replay_stock(book, params, start, stop, calendar, execution, min_sessions)
            if result is None:
                continue
            row, curve = result
            rows.append(row)
            accumulate(sums, curve, calendar.index, execution.capital)
        conn.send((sums, rows))


class Evaluator:
    """Worker processes that each load a fixed shard of stocks once and replay any parameters."""

    def __init__(self, universe: Universe, seed: int, execution: Execution, split: Split, workers: int):
        self.universe, self.split = universe, split
        context = multiprocessing.get_context("spawn")
        self.pipes, self.processes = [], []
        for shard in range(workers):
            parent, child = context.Pipe()
            process = context.Process(target=_serve, daemon=True, args=(
                child, universe.snapshot, universe.members[shard::workers], seed, universe.end, execution,
                split.min_sessions))
            process.start()
            self.pipes.append(parent)
            self.processes.append(process)
        self.loaded = sum(pipe.recv() for pipe in self.pipes)

    def window(self, name: str) -> tuple[date, date]:
        return {"train": (date.min, self.split.train_end),
                "holdout": (self.split.holdout_start, self.universe.end)}[name]

    def __call__(self, params: Params, window: str, halves: str = "AB") -> dict:
        start, stop = self.window(window)
        for pipe in self.pipes:
            pipe.send((params, start, stop, halves))
        sums, rows = np.zeros((4, len(self.universe.calendar.days))), []
        for pipe in self.pipes:
            part, part_rows = pipe.recv()
            sums += part
            rows += part_rows
        return portfolio(sums, rows, self.universe.calendar.days)

    def close(self):
        for pipe in self.pipes:
            pipe.send(None)
        for process in self.processes:
            process.join()


def portfolio(sums: np.ndarray, rows: list[dict], days: list[date]) -> dict:
    """The never-rebalanced portfolio of the stock accounts plus cross-sectional statistics."""
    active = np.flatnonzero(sums[0])
    r, b = sums[1, active] / sums[0, active], sums[3, active] / sums[2, active]
    first, last = days[active[0]], days[active[-1]]
    scored = [row for row in rows if row["error"] is None]
    out = series_metrics(r, b, first, last)
    out.update(
        stocks=len(scored), errors=len(rows) - len(scored), first_day=str(first), last_day=str(last),
        wiped_share=fmean(row["wiped"] for row in scored),
        time_in_market=fmean(row["time_in_market"] for row in scored),
        gross_exposure=fmean(row["gross_exposure"] for row in scored),
        median_stock_cagr=median(row["cagr"] for row in scored),
        median_stock_drawdown=median(row["max_drawdown"] for row in scored),
        beat_share=fmean(row["beat"] for row in scored),
    )
    benchmark = series_metrics(b, b, first, last)
    out["benchmark"] = {k: benchmark[k] for k in ("cagr", "sharpe", "sortino", "max_drawdown")}
    out["_returns"] = r
    return out


# --- search ---------------------------------------------------------------------------------

REPORTED = ("cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown", "wiped_share", "time_in_market",
            "gross_exposure", "median_stock_cagr", "median_stock_drawdown", "beat_share", "stocks")


def public(m: dict) -> dict:
    return {k: m[k] for k in REPORTED}


def neighbours(params: Params, space: Space) -> list[tuple[str, Params]]:
    """One-parameter moves: holds ±1 and ±2 bars, sizes ±0.25×, and each binary flipped."""
    out = []
    for name in ("h_buy", "h_sell"):
        if getattr(params, "b_" + name[2:]):
            for step in (-2, -1, 1, 2):
                value = getattr(params, name) + step
                if 1 <= value <= space.hold_max:
                    out.append((f"{name} {step:+d}", replace(params, **{name: value})))
    bounds = {"x_base": (0.0, space.base_max), "x_buy": (0.0, space.size_max), "x_sell": (space.sell_min, space.sell_max)}
    for name, (low, high) in bounds.items():
        if name == "x_base" or getattr(params, "b_" + name[2:]):
            for step in (-0.25, 0.25):
                value = round(getattr(params, name) + step, 10)
                if low <= value <= high:
                    out.append((f"{name} {step:+.2f}", replace(params, **{name: value})))
    for name in ("b_weekly", "b_buy", "b_sell"):
        out.append((f"{name} flipped", replace(params, **{name: 1 - getattr(params, name)})))
    return out


def run(snapshot: Path, output: Path, objective: Objective, *, space: Space | None = None,
        split: Split | None = None, execution: Execution | None = None, trials: int = 300, seed: int = 7,
        workers: int | None = None, limit: int | None = None, top: int = 5, progress=print) -> dict:
    import optuna

    space, split = space or Space(), split or Split()
    execution = execution or Execution(borrow_apr=0.05)

    if output.exists():
        raise ValueError(f"output already exists: {output}")
    universe = Universe.load(snapshot, limit)
    output.mkdir(parents=True)
    began = time.monotonic()
    evaluator = Evaluator(universe, seed, execution, split, workers or multiprocessing.cpu_count())
    try:
        progress(f"loaded {evaluator.loaded} stocks; searching {trials} trials on half A, "
                 f"{split.train_end} and earlier")
        bench = evaluator(Params(b_buy=0, x_base=1.0), "train", "A")["benchmark"]
        results: dict[int, dict] = {}

        def score(trial) -> float:
            params = Params.suggest(trial, space)
            m = evaluator(params, "train", "A")
            value = objective.value(m, bench)
            violations = objective.violations(m)
            for name, amount in violations.items():
                trial.set_constraint(name, amount)
            results[trial.number] = {"params": params, "metrics": m, "value": value,
                                     "feasible": all(v <= 0 for v in violations.values())}
            return value

        optuna.logging.set_verbosity(optuna.logging.WARNING)
        warnings.filterwarnings("ignore", category=optuna.exceptions.ExperimentalWarning)
        sampler = optuna.samplers.TPESampler(seed=seed, multivariate=True, group=True,
                                             n_startup_trials=min(30, trials))
        study = optuna.create_study(direction="maximize", sampler=sampler)
        for params in SEEDS.values():
            study.enqueue_trial(params.active())
        study.optimize(score, n_trials=max(trials, len(SEEDS)))

        ranked = sorted(results.items(), key=lambda kv: (kv[1]["feasible"], kv[1]["value"]), reverse=True)
        if not ranked[0][1]["feasible"]:  # no feasible trial: take the smallest total violation
            ranked.sort(key=lambda kv: sum(max(v, 0) for v in objective.violations(kv[1]["metrics"]).values()))
        winner_number, winner = ranked[0]
        write_trials(output / "trials.csv", results)
        dsr = deflated_sharpe(winner["metrics"]["_returns"], [r["metrics"]["sharpe"] for r in results.values()],
                              len(results))
        frozen = {"trial": winner_number, "params": winner["params"].active(), "label": winner["params"].label,
                  "train_value": winner["value"], "feasible": winner["feasible"],
                  "train_metrics": public(winner["metrics"]), "deflated_sharpe": dsr}
        (output / "winner.json").write_text(json.dumps(frozen, indent=2, default=str) + "\n", encoding="utf-8")
        progress(f"frozen winner: trial {winner_number}, {winner['params'].label}")

        # Everything below runs after the winner is written; nothing feeds back into the choice.
        chosen: dict[str, tuple[str, Params]] = {winner["params"].label: ("winner", winner["params"])}
        seen = {winner["params"].active().__repr__()}
        for _, result in ranked[1:]:
            if len(chosen) > top or not result["feasible"]:
                break
            key = result["params"].active().__repr__()
            if key not in seen:
                seen.add(key)
                chosen[result["params"].label] = (f"training rank {len(chosen) + 1}", result["params"])
        for name, params in SEEDS.items():
            chosen.setdefault(params.label, (name, params))
        rows = []
        for label, (role, params) in chosen.items():
            train_a = results_for(results, params) or evaluator(params, "train", "A")
            row = {"setting": label, "role": role, **params.active(),
                   "train_A_value": objective.value(train_a, bench)}
            for tag, m in (("train_A", train_a), ("train_B", evaluator(params, "train", "B")),
                           ("holdout", evaluator(params, "holdout", "AB"))):
                row.update({f"{tag}_{k}": v for k, v in public(m).items()})
            rows.append(row)
        holdout_bench = evaluator(Params(b_buy=0, x_base=1.0), "holdout", "AB")["benchmark"]
        write_rows(output / "evaluation.csv", rows)

        stability = []
        for move, params in neighbours(winner["params"], space):
            m = evaluator(params, "train", "A")
            stability.append({"move": move, "setting": params.label, "value": objective.value(m, bench),
                              "feasible": all(v <= 0 for v in objective.violations(m).values()), **public(m)})
        write_rows(output / "stability.csv", stability)
    finally:
        evaluator.close()

    summary = {
        "objective": asdict(objective), "space": asdict(space), "split": asdict(split),
        "execution": asdict(execution), "seed": seed, "seeded": len(SEEDS), "trials": len(results), "stocks": evaluator.loaded,
        "holdout_end": str(universe.end), "train_benchmark_A": bench, "holdout_benchmark": holdout_bench,
        "winner": frozen,
        "stability": {"neighbours": len(stability),
                      "feasible": sum(s["feasible"] for s in stability),
                      "median_value": median(s["value"] for s in stability) if stability else None},
        "minutes": (time.monotonic() - began) / 60, "snapshot_sha256": snapshot.name,
        "code_sha256": {name: digest(Path(__file__).with_name(name).read_bytes())
                        for name in ("timed.py", "timed_report.py", "universe.py")},
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
    timed_report.build(output)
    return {"summary": summary, "evaluation": rows}


def results_for(results: dict, params: Params) -> dict | None:
    key = params.active()
    return next((r["metrics"] for r in results.values() if r["params"].active() == key), None)


def write_trials(path: Path, results: dict):
    rows = [{"trial": n, "value": r["value"], "feasible": r["feasible"], "setting": r["params"].label,
             **dict.fromkeys(asdict(Params())), **r["params"].active(), **public(r["metrics"])}
            for n, r in results.items()]
    write_rows(path, rows)


def write_rows(path: Path, rows: list[dict]):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
