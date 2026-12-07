"""Tune TD setup and buy/sell fractions on a frozen roster; score the winners on a later holdout.

Every hyperparameter is a placeholder in `Space`: bar period, setup lag (TD9: 4), setup count
(TD9: 9), the fraction of affordable shares bought on each buy setup, and the fraction of held
shares sold on each sell setup. Each setting replays every security independently from cash.
Settings are ranked by cross-sectional medians over the training window only; the chosen
settings, two fixed baselines and buy-and-hold are then replayed from cash on the holdout.
"""

import csv
import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np

from quant_research.batch import setup_signals
from quant_research.engine import Execution
from quant_research.market import load_csv
from quant_research.snapshot import Calendar, checked_bytes, digest

from .fast import METRICS, Prices, hold, simulate

# Statistics aggregated per setting. "beat" is the share of names whose total return beat
# the same name's buy-and-hold over the same window; "calmar" is CAGR over max drawdown.
STATS = ("cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown", "calmar", "beat", "orders")
OBJECTIVES = ("cagr", "sharpe", "alpha", "calmar", "beat")
COLUMN = {name: i for i, name in enumerate(METRICS)}
TD9 = (4, 9)


def steps(start: float, stop: float, step: float) -> tuple[float, ...]:
    return tuple(round(x, 10) for x in np.arange(start, stop + step / 2, step))


@dataclass(frozen=True)
class Space:
    periods: tuple[str, ...] = ("daily", "weekly")
    lags: tuple[int, ...] = (2, 3, 4, 5, 6)
    counts: tuple[int, ...] = (7, 8, 9, 10, 11, 12, 13)
    buys: tuple[float, ...] = steps(0.1, 1.0, 0.1)
    sells: tuple[float, ...] = steps(0.0, 1.0, 0.1)

    def __post_init__(self):
        if not all((self.periods, self.lags, self.counts, self.buys, self.sells)):
            raise ValueError("every hyperparameter needs at least one value")
        if any(p not in ("daily", "weekly") for p in self.periods):
            raise ValueError("periods must be daily or weekly")
        if min(self.lags) < 1 or min(self.counts) < 1:
            raise ValueError("lags and counts must be positive")
        if not all(0 < b <= 1 for b in self.buys) or not all(0 <= s <= 1 for s in self.sells):
            raise ValueError("buy fractions must be in (0, 1] and sell fractions in [0, 1]")

    @property
    def setups(self) -> list[tuple[str, int, int]]:
        return list(product(self.periods, self.lags, self.counts))

    @property
    def sizings(self) -> list[tuple[float, float]]:
        return list(product(self.buys, self.sells))


@dataclass(frozen=True)
class Split:
    train_end: date = date(2018, 12, 31)
    holdout_start: date = date(2019, 1, 2)
    min_sessions: int = 252  # a name needs this many sessions in a window to count there

    def __post_init__(self):
        if self.train_end >= self.holdout_start:
            raise ValueError("the holdout must start after training ends")


@dataclass(frozen=True)
class Config:
    period: str
    lag: int
    count: int
    buy: float
    sell: float

    @property
    def label(self) -> str:
        return f"{self.period} lag {self.lag} count {self.count} · {self.buy:.0%} buy / {self.sell:.0%} sell"


@dataclass
class Universe:
    snapshot: Path
    calendar: Calendar
    end: date
    members: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, snapshot: Path, limit: int | None = None):
        source = json.loads(checked_bytes(snapshot / "manifest.json", snapshot.name))
        if source["schema"] != 1:
            raise ValueError("unsupported snapshot schema")
        checked_bytes(snapshot / "calendar.csv", source["calendar_sha256"])
        members = [m for m in source["members"] if m["input_status"] in ("ready", "gapped")]
        return cls(snapshot, Calendar.read(snapshot / "calendar.csv"), date.fromisoformat(source["end"]),
                   members[:limit])


def load_member(universe: Universe, member: dict):
    path = universe.snapshot / "prices" / f"{member['price_sha256']}.csv"
    checked_bytes(path, member["price_sha256"])
    bars = [bar for bar in load_csv(path) if bar.day <= universe.end]
    return bars, Prices.from_bars(bars, universe.calendar.index)


def windows(prices: Prices, split: Split, end: date) -> dict[str, tuple[int, int] | None]:
    out = {}
    for name, (start, stop) in {"train": (prices.days[0], split.train_end),
                                "holdout": (split.holdout_start, end)}.items():
        a, b = prices.window(start, stop)
        out[name] = (a, b) if b - a >= split.min_sessions else None
    return out


def replay_grid(member: dict, universe: Universe, space: Space, split: Split,
                execution: Execution) -> tuple[np.ndarray, tuple] | None:
    """Training METRICS for one name, shape (setups, sizings, metrics), and its buy-and-hold."""
    bars, prices = load_member(universe, member)
    span = windows(prices, split, universe.end)["train"]
    if span is None:
        return None
    a, b = span
    sizings = space.sizings
    out = np.full((len(space.setups), len(sizings), len(METRICS)), np.nan)
    for s, (period, lag, count) in enumerate(space.setups):
        signals = setup_signals(bars, universe.calendar, period, lag, count) or {}
        events = prices.events(signals, a, b)
        for z, (buy, sell) in enumerate(sizings):
            try:
                out[s, z] = simulate(prices, events, a, b, buy, sell, execution)
            except ValueError:
                pass  # a sell that cannot cover its fee leaves the cell unscored, as in the batch
    return out, hold(prices, a, b)


def replay_configs(member: dict, universe: Universe, configs: list[Config], split: Split,
                   execution: Execution) -> dict | None:
    """Holdout METRICS for one name under each config, plus buy-and-hold."""
    bars, prices = load_member(universe, member)
    span = windows(prices, split, universe.end)["holdout"]
    if span is None:
        return None
    a, b = span
    rows = {"buy-and-hold": hold(prices, a, b)}
    cache = {}
    for config in configs:
        key = (config.period, config.lag, config.count)
        if key not in cache:
            cache[key] = prices.events(setup_signals(bars, universe.calendar, *key) or {}, a, b)
        try:
            rows[config.label] = simulate(prices, cache[key], a, b, config.buy, config.sell, execution)
        except ValueError:
            rows[config.label] = (np.nan,) * len(METRICS)
    return member["symbol"], rows


def summarize(metrics: np.ndarray) -> dict[str, np.ndarray]:
    """Cross-sectional medians over axis 0 (names); NaN cells are names without a value."""
    def get(name):
        return metrics[..., COLUMN[name]]

    drawdown = get("max_drawdown")
    with np.errstate(divide="ignore", invalid="ignore"):
        calmar = np.where(drawdown > 0, get("cagr") / drawdown, 0.0)
    calmar[np.isnan(get("cagr"))] = np.nan
    scored = ~np.isnan(get("total_return"))
    beat = np.where(scored, get("total_return") > get("benchmark_return"), np.nan)
    columns = {name: get(name) for name in ("cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown", "orders")}
    columns.update(calmar=calmar, beat=beat)
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN columns stay NaN
        for name in STATS:
            out[name] = (np.nanmean if name == "beat" else np.nanmedian)(columns[name], axis=0)
    out["names"] = scored.sum(axis=0)
    return out


def best(stats: dict[str, np.ndarray], objective: str, mask: np.ndarray | None = None) -> tuple[int, ...]:
    """Index of the highest objective; Sharpe then lower drawdown break ties."""
    score = np.where(np.isnan(stats[objective]), -np.inf, stats[objective])
    if mask is not None:
        score = np.where(mask, score, -np.inf)
    keys = (np.nan_to_num(-stats["max_drawdown"], nan=-np.inf).ravel(),
            np.nan_to_num(stats["sharpe"], nan=-np.inf).ravel(), score.ravel())
    return np.unravel_index(np.lexsort(keys)[-1], score.shape)


def run(snapshot: Path, output: Path, space: Space, split: Split, execution: Execution,
        workers: int | None = None, limit: int | None = None, progress=print) -> dict:
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    universe = Universe.load(snapshot, limit)
    setups, sizings = space.setups, space.sizings
    progress(f"training {len(setups) * len(sizings)} settings on {len(universe.members)} names")
    with ProcessPoolExecutor(workers) as pool:
        grids = [g for g in pool.map(partial(replay_grid, universe=universe, space=space, split=split,
                                             execution=execution), universe.members, chunksize=4)
                 if g is not None]
        train = np.stack([g for g, _ in grids])
        stats = summarize(train)
        hold_stats = summarize(np.array([[h] for _, h in grids]))

        def config(index) -> Config:
            return Config(*setups[index[0]], *sizings[index[1]])

        selected: dict[Config, list[str]] = {}
        for objective in OBJECTIVES:
            selected.setdefault(config(best(stats, objective)), []).append(f"best {objective}")
        by_setup = []
        for s, setup in enumerate(setups):
            mask = np.zeros(stats["cagr"].shape, dtype=bool)
            mask[s] = True
            for objective in OBJECTIVES:
                index = best(stats, objective, mask)
                by_setup.append((objective, config(index), index))
                if setup[1:] == TD9:
                    selected.setdefault(config(index), []).append(f"TD9 {setup[0]} best {objective}")
        for period in space.periods:
            selected.setdefault(Config(period, *TD9, 1.0, 0.1), []).append(f"published {period} baseline")
        configs = list(selected)
        progress(f"replaying {len(configs)} selected settings on the holdout")
        holdouts = [h for h in pool.map(partial(replay_configs, universe=universe, configs=configs,
                                                split=split, execution=execution), universe.members)
                    if h is not None]

    output.mkdir(parents=True)
    rows = {}
    for s, z in product(range(len(setups)), range(len(sizings))):
        c = Config(*setups[s], *sizings[z])
        rows[c] = {**asdict(c), "names": int(stats["names"][s, z]),
                   **{name: float(stats[name][s, z]) for name in STATS}}
    write_csv(output / "train_grid.csv", list(rows.values()))
    write_csv(output / "best_by_setup.csv", [
        {"objective": objective, **asdict(c), "names": int(stats["names"][i]),
         **{name: float(stats[name][i]) for name in STATS}} for objective, c, i in by_setup])

    labels = ["buy-and-hold", *(c.label for c in configs)]
    held = summarize(np.array([[h[label] for label in labels] for _, h in holdouts]))
    summary = [{"setting": "buy-and-hold", "role": "benchmark",
                **{f"train_{name}": float(hold_stats[name][0]) for name in STATS}}]
    for c in configs:
        trained = rows.get(c, {})
        summary.append({"setting": c.label, "role": "; ".join(selected[c]), **asdict(c),
                        **{f"train_{name}": trained.get(name) for name in STATS}})
    for j, row in enumerate(summary):
        row.update({"names": int(held["names"][j]), **{f"holdout_{name}": float(held[name][j]) for name in STATS}})
    write_csv(output / "holdout.csv", summary)
    with (output / "holdout_metrics.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["symbol", "setting", *METRICS])
        for symbol, h in holdouts:
            for label in labels:
                writer.writerow([symbol, label, *h[label]])

    manifest = {
        "snapshot_sha256": snapshot.name, "space": asdict(space), "split": asdict(split),
        "execution": asdict(execution), "objectives": OBJECTIVES, "names": len(universe.members),
        "train_names": int(train.shape[0]), "holdout_names": len(holdouts),
        "code_sha256": {name: digest(Path(__file__).with_name(name).read_bytes()) for name in ("fast.py", "td9.py")},
    }
    (output / "manifest.json").write_text(json.dumps(manifest, default=str, indent=2) + "\n", encoding="utf-8")
    return {"summary": summary, "manifest": manifest}


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
