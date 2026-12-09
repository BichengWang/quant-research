"""Search the parameterized Turtle system with Optuna on past years; score the frozen winner on later years.

Parameters (θ), mapped onto `experiments.turtle.study.Rules`:

    entry       int    breakout channel in sessions
    exit_share  float  exit channel as a share of the entry channel; exit = max(2, round(entry × share))
    skip        0/1    System 1's filter: skip a breakout after a winning one, and enter instead on a
                       breakout 2.75 times as long (System 1's 20 → 55)
    risk        float  share of the sizing account one unit gains or loses per N
    stop_n      float  stop distance behind the latest fill, in N
    add_n       float  move beyond the previous fill that adds a unit, in N
    max_units   int    units per ETF
    shorts      0/1    take short breakouts

The original System 1 (20/10, skip, 1%, 2N, ½N, 4 units, shorts) and System 2 (55/20, no skip) are
points of this space and are seeded as the first trials.

Method:

* Data: the Turtle study's frozen ETF bars. Every replay starts from cash on the window's first
  session; channels and N use the history before it. Costs, the T-bill accounting, unit limits and
  the yearly sizing account are the study's.
* The search sees only the training window. The objective maximizes a training metric (Sharpe over
  the T-bill by default) subject to a drawdown limit and no wiped-out account; Optuna's TPE sampler
  gets the violations, so it learns where the feasible region is. The winner is the best feasible trial.
* The winner is written to disk first. Then it, the next distinct training ranks, the original
  systems and buy-and-hold are replayed on the holdout window, which the search never scored.
  The winner's Sharpe is deflated for the number of trials, and one-parameter neighbours are
  replayed on the training window to show whether it sits on a spike.
"""

import json
import time
import warnings
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

from backtest.validation import deflated_sharpe
from experiments.turtle import study
from quant_research.snapshot import digest

from . import turtle_report
from .timed import write_rows

FAILSAFE_RATIO = 55 / 20


@dataclass(frozen=True)
class Space:
    entry_min: int = 10
    entry_max: int = 120
    risk_min: float = 0.001
    risk_max: float = 0.01
    stop_min: float = 0.5
    stop_max: float = 4.0
    add_min: float = 0.25
    add_max: float = 2.0
    units_max: int = 4

    def __post_init__(self):
        if not (2 <= self.entry_min <= self.entry_max and 0 < self.risk_min <= self.risk_max
                and 0 < self.stop_min <= self.stop_max and 0 < self.add_min <= self.add_max and self.units_max >= 1):
            raise ValueError('each range needs a positive lower bound no larger than its upper bound')


@dataclass(frozen=True)
class Params:
    entry: int = 55
    exit_share: float = 20 / 55
    skip: int = 0
    risk: float = 0.01
    stop_n: float = 2.0
    add_n: float = 0.5
    max_units: int = 4
    shorts: int = 1

    @property
    def exit(self) -> int:
        return max(2, round(self.entry * self.exit_share))

    def rules(self) -> study.Rules:
        fallback = {"failsafe": round(self.entry * FAILSAFE_RATIO)} if self.skip else {}
        return study.Rules(entry=self.entry, exit=self.exit, skip_after_winner=bool(self.skip), risk=self.risk,
                           stop_n=self.stop_n, add_n=self.add_n, max_units=self.max_units, shorts=bool(self.shorts),
                           **fallback)

    def active(self) -> dict:
        return asdict(self)

    @property
    def label(self) -> str:
        rules = self.rules()
        skip = f", skip after winners (fallback {rules.failsafe})" if self.skip else ""
        side = "long-short" if self.shorts else "long only"
        adds = f"add {self.add_n:g}N up to {self.max_units} units" if self.max_units > 1 else "1 unit"
        return f"{self.entry}/{self.exit}{skip}, {self.risk:.2%} risk, stop {self.stop_n:g}N, {adds}, {side}"

    @classmethod
    def suggest(cls, trial, space: Space) -> "Params":
        return cls(
            entry=trial.suggest_int("entry", space.entry_min, space.entry_max),
            exit_share=trial.suggest_float("exit_share", 0.1, 1.0),
            skip=trial.suggest_int("skip", 0, 1),
            risk=trial.suggest_float("risk", space.risk_min, space.risk_max, step=0.0005),
            stop_n=trial.suggest_float("stop_n", space.stop_min, space.stop_max, step=0.25),
            add_n=trial.suggest_float("add_n", space.add_min, space.add_max, step=0.25),
            max_units=trial.suggest_int("max_units", 1, space.units_max),
            shorts=trial.suggest_int("shorts", 0, 1),
        )


# The original systems as points of the space; 0.5 is System 1's exit share (10 of 20).
BASELINES = {
    "System 1 (original, 1% risk)": Params(entry=20, exit_share=0.5, skip=1),
    "System 2 (original, 1% risk)": Params(entry=55, exit_share=20 / 55),
    "System 1 at 0.25% risk": Params(entry=20, exit_share=0.5, skip=1, risk=0.0025),
    "System 2 at 0.25% risk": Params(entry=55, exit_share=20 / 55, risk=0.0025),
}
OBJECTIVES = ("sharpe", "sortino", "cagr", "calmar")


@dataclass(frozen=True)
class Objective:
    """Maximize one training metric with drawdown at most `max_drawdown` and no wiped-out account."""
    maximize: str = "sharpe"
    max_drawdown: float = 0.35

    def __post_init__(self):
        if self.maximize not in OBJECTIVES:
            raise ValueError(f"maximize one of {', '.join(OBJECTIVES)}")
        if not 0 < self.max_drawdown <= 1:
            raise ValueError("max_drawdown must be in (0, 1]")

    def violations(self, m: dict) -> dict[str, float]:
        """Positive entries are broken constraints; Optuna reads these."""
        return {"max_drawdown": m["max_drawdown"] / self.max_drawdown - 1, "wiped": float(m["wiped"])}


@dataclass(frozen=True)
class Split:
    train_start: date = date(2008, 1, 2)
    train_end: date = date(2018, 12, 31)
    holdout_start: date = date(2019, 1, 2)

    def __post_init__(self):
        if not self.train_start < self.train_end < self.holdout_start:
            raise ValueError("the windows must be ordered: training start, training end, holdout start")


def metrics(equity: pd.Series, rf: pd.Series, capital: float, book: pd.DataFrame | None = None) -> dict:
    """Statistics of one window's equity curve. Sharpe and Sortino use daily returns over the T-bill."""
    r = study.excess(equity, rf, capital).dropna()
    years = len(equity) / study.DAYS
    downside = float(np.sqrt(np.mean(np.minimum(r, 0.0) ** 2)))
    drawdown = float(1 - (equity / equity.cummax().clip(lower=capital)).min())
    cagr = (equity.iloc[-1] / capital) ** (1 / years) - 1 if equity.iloc[-1] > 0 else -1.0
    out = {"cagr": cagr, "sharpe": study.sharpe(r), "volatility": float(r.std(ddof=1) * np.sqrt(study.DAYS)),
           "sortino": float(r.mean() / downside * np.sqrt(study.DAYS)) if downside else 0.0,
           "max_drawdown": drawdown, "calmar": cagr / drawdown if drawdown else 0.0,
           "wiped": bool(equity.iloc[-1] <= 0), "first_day": str(equity.index[0].date()),
           "last_day": str(equity.index[-1].date()), "_returns": r.to_numpy()}
    if book is not None:
        out["gross_exposure"] = float(book.gross_exposure.mean())
    return out


REPORTED = ("cagr", "sharpe", "sortino", "volatility", "max_drawdown", "calmar", "gross_exposure", "trades", "wiped",
            "first_day", "last_day")


def public(m: dict) -> dict:
    return {k: m.get(k) for k in REPORTED}


class Evaluator:
    """Loads the frozen bars once; replays any parameters on the training or holdout window."""

    def __init__(self, raw: Path, split: Split, cost_bp: float):
        self.bars = study.load(raw)
        self.calendar = pd.DatetimeIndex(self.bars["SPY"].index)
        self.rf = study.t_bill(self.bars["^IRX"].close, self.calendar)
        self.split, self.cost_bp = split, cost_bp
        self.base = {s: study.indicators(self.bars[s], ()) for s in study.SYMBOLS}  # N of length 20

    def window(self, name: str) -> tuple[pd.Timestamp, pd.Timestamp | None]:
        if name == "train":
            return pd.Timestamp(self.split.train_start), pd.Timestamp(self.split.train_end)
        return pd.Timestamp(self.split.holdout_start), None

    def __call__(self, params: Params, window: str) -> dict:
        rules = params.rules()
        markets = {s: study.with_channels(frame, rules.windows).reindex(self.calendar)
                   for s, frame in self.base.items()}
        start, end = self.window(window)
        book, trades, _ = study.simulate(markets, self.rf, rules, cost_bp=self.cost_bp, start=start, end=end)
        out = metrics(book.equity, self.rf, study.CAPITAL, book)
        out["trades"] = len(trades)
        out["_equity"] = book.equity
        return out

    def benchmarks(self, window: str) -> dict[str, dict]:
        start, end = self.window(window)
        out = {}
        for name, equity in study.benchmarks(self.bars, self.calendar).items():
            later, capital = study.slice_equity(equity.loc[:end] if end is not None else equity, start)
            m = metrics(later, self.rf, capital)
            m["_equity"] = later / capital * study.CAPITAL
            out[name] = m
        return out


def neighbours(params: Params, space: Space) -> list[tuple[str, Params]]:
    """One-parameter moves around the winner. With one unit per ETF, the add distance has no effect."""
    moves = {"entry": (-10, -5, 5, 10), "exit_share": (-0.1, 0.1), "risk": (-0.001, 0.001),
             "stop_n": (-0.5, 0.5), "add_n": (-0.25, 0.25), "max_units": (-1, 1)}
    if params.max_units == 1:
        del moves["add_n"]
    bounds = {"entry": (space.entry_min, space.entry_max), "exit_share": (0.1, 1.0),
              "risk": (space.risk_min, space.risk_max), "stop_n": (space.stop_min, space.stop_max),
              "add_n": (space.add_min, space.add_max), "max_units": (1, space.units_max)}
    out = []
    for name, steps in moves.items():
        for step in steps:
            value = round(getattr(params, name) + step, 10)
            low, high = bounds[name]
            if low <= value <= high:
                out.append((f"{name} {step:+g}", replace(params, **{name: value})))
    for name in ("skip", "shorts"):
        out.append((f"{name} flipped", replace(params, **{name: 1 - getattr(params, name)})))
    return out


def run(raw: Path, output: Path, objective: Objective, *, space: Space | None = None, split: Split | None = None,
        cost_bp: float = study.COST_BP, trials: int = 300, seed: int = 7, top: int = 5, progress=print) -> dict:
    import optuna

    space, split = space or Space(), split or Split()
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    began = time.monotonic()
    evaluator = Evaluator(raw, split, cost_bp)
    output.mkdir(parents=True)
    progress(f"searching {trials} trials on {split.train_start} to {split.train_end}")
    results: dict[int, dict] = {}

    def score(trial) -> float:
        params = Params.suggest(trial, space)
        m = evaluator(params, "train")
        violations = objective.violations(m)
        for name, amount in violations.items():
            trial.set_constraint(name, amount)
        results[trial.number] = {"params": params, "metrics": m, "value": m[objective.maximize],
                                 "feasible": all(v <= 0 for v in violations.values())}
        return m[objective.maximize]

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    warnings.filterwarnings("ignore", category=optuna.exceptions.ExperimentalWarning)
    sampler = optuna.samplers.TPESampler(seed=seed, multivariate=True, group=True,
                                         n_startup_trials=min(30, trials))
    study_ = optuna.create_study(direction="maximize", sampler=sampler)
    for params in BASELINES.values():
        study_.enqueue_trial(params.active())
    study_.optimize(score, n_trials=max(trials, len(BASELINES)))

    ranked = sorted(results.items(), key=lambda kv: (kv[1]["feasible"], kv[1]["value"]), reverse=True)
    if not ranked[0][1]["feasible"]:  # no feasible trial: take the smallest total violation
        ranked.sort(key=lambda kv: sum(max(v, 0) for v in objective.violations(kv[1]["metrics"]).values()))
    number, winner = ranked[0]
    write_rows(output / "trials.csv", [
        {"trial": n, "value": r["value"], "feasible": r["feasible"], "setting": r["params"].label,
         "exit": r["params"].exit, **r["params"].active(), **public(r["metrics"])} for n, r in results.items()])
    dsr = deflated_sharpe(winner["metrics"]["_returns"], [r["metrics"]["sharpe"] for r in results.values()],
                          len(results))
    frozen = {"trial": number, "params": winner["params"].active(), "rules": asdict(winner["params"].rules()),
              "label": winner["params"].label, "train_value": winner["value"], "feasible": winner["feasible"],
              "train_metrics": public(winner["metrics"]), "deflated_sharpe": dsr}
    (output / "winner.json").write_text(json.dumps(frozen, indent=2, default=str) + "\n", encoding="utf-8")
    progress(f"frozen winner: trial {number}, {winner['params'].label}")

    # Everything below runs after the winner is written; nothing feeds back into the choice.
    chosen = {winner["params"]: "winner"}
    for _, result in ranked[1:]:
        if len(chosen) > top or not result["feasible"]:
            break
        chosen.setdefault(result["params"], f"training rank {len(chosen) + 1}")
    for name, params in BASELINES.items():
        chosen.setdefault(params, name)
    rows, curves = [], {}
    for params, role in chosen.items():
        train = next((r["metrics"] for r in results.values() if r["params"] == params), None) or evaluator(params, "train")
        holdout = evaluator(params, "holdout")
        curves[role] = holdout["_equity"]
        rows.append({"setting": params.label, "role": role, **params.active(),
                     **{f"train_{k}": v for k, v in public(train).items()},
                     **{f"holdout_{k}": v for k, v in public(holdout).items()}})
    train_marks, holdout_marks = evaluator.benchmarks("train"), evaluator.benchmarks("holdout")
    for name, holdout in holdout_marks.items():
        train = train_marks[name]
        curves[name] = holdout["_equity"]
        rows.append({"setting": name, "role": "benchmark", **{f"train_{k}": v for k, v in public(train).items()},
                     **{f"holdout_{k}": v for k, v in public(holdout).items()}})
    write_rows(output / "evaluation.csv", rows)
    figure(curves, output / "holdout.png")

    stability = []
    for move, params in neighbours(winner["params"], space):
        m = evaluator(params, "train")
        stability.append({"move": move, "setting": params.label, "value": m[objective.maximize],
                          "feasible": all(v <= 0 for v in objective.violations(m).values()), **public(m)})
    write_rows(output / "stability.csv", stability)

    summary = {
        "search": "turtle",
        "objective": asdict(objective), "space": asdict(space), "split": asdict(split), "cost_bp": cost_bp,
        "seed": seed, "trials": len(results), "feasible_trials": sum(r["feasible"] for r in results.values()),
        "winner": frozen,
        "stability": {"neighbours": len(stability), "feasible": sum(s["feasible"] for s in stability),
                      "median_value": median(s["value"] for s in stability) if stability else None},
        "inputs_sha256": {s: digest(study.raw_path(raw, s).read_bytes()) for s in study.INPUTS},
        "code_sha256": {name: digest(path.read_bytes()) for name, path in (
            ("optimizer/turtle.py", Path(__file__)), ("optimizer/turtle_report.py", Path(turtle_report.__file__)),
            ("experiments/turtle/study.py", Path(study.__file__)))},
        "minutes": (time.monotonic() - began) / 60,
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
    turtle_report.build(output)
    return {"summary": summary, "evaluation": rows}


def figure(curves: dict[str, pd.Series], path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    for role, equity in curves.items():
        style = ({"color": "black", "linewidth": 2.2} if role == "winner" else
                 {"linestyle": "--", "linewidth": 1.1} if role in ("spy_buy_and_hold", "equal_weight_basket") else
                 {"linewidth": 1.0, "alpha": 0.8})
        ax.plot(equity.index, equity / study.CAPITAL, label=role.replace("_", " "), **style)
    ax.set_yscale("log")
    ax.set_ylabel("Growth of $1 on the holdout, after costs (log scale)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, frameon=False, ncol=2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
