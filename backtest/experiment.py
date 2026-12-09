"""Run a portfolio backtest experiment described by a TOML file.

The file names the data, the strategies and their parameter grids, the execution costs, an optional
holdout date and the checks to run. The run then

1. loads the panel (fetching missing Yahoo files when asked) and counts missing NYSE sessions;
2. re-runs one setting of every strategy on truncated panels and stops if any decision used later data;
3. replays every setting from cash over the whole span, in parallel;
4. picks the setting with the best Sharpe before the holdout (or over the whole span without one),
   runs the overfitting checks on that same training span, and reports the pick on the holdout;
5. writes `report.html`, `summary.csv`, `returns.csv`, the pick's `equity.csv` and `trades.csv`,
   `validation.json`, `equity.png` and a `manifest.json` with the configuration, its hash, the code
   revision, the input files' hashes and the library versions.

See `backtest/examples/etf_rotation.toml` for every option.
"""

import hashlib
import json
import subprocess
import tomllib
from datetime import date
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

from quant_research.report import STANDARD, Column, Report, Section, Table
from quant_research.td9 import Timed

from . import strategies as library
from .data import Panel, fetch, missing_sessions
from .engine import Execution, benchmark_returns, run
from .metrics import summarize
from .sweep import grid, sweep
from .validation import (cpcv, deflated_sharpe, lookahead, min_track_record, pbo, probabilistic_sharpe,
                         sharpe_interval, spa, walk_forward)

KINDS = ("BuyAndHold", "FixedWeights", "TrendFilter", "TimeSeriesMomentum", "CrossSectionalMomentum",
         "InverseVolatility", "VolatilityTarget", "TD9", "Optimized")
PACKAGES = ("numpy", "pandas", "scipy", "exchange-calendars", "arch", "scikit-learn", "skfolio", "vectorbt")


def build(spec: dict, params: dict | None = None):
    """One strategy from a `[[strategy]]` table; `params` overrides its `params`."""
    kind = spec["kind"]
    if kind not in KINDS:
        raise ValueError(f"unknown strategy kind {kind!r}; choose from {', '.join(KINDS)}")
    params = dict(spec.get("params", {}) if params is None else params)
    if kind == "Optimized":
        from skfolio import optimization

        params["estimator"] = getattr(optimization, spec["estimator"])(**spec.get("estimator_params", {}))
    elif kind == "VolatilityTarget":
        params["inner"] = build(spec["inner"])
    elif kind == "TD9" and "timed" in spec:
        params["timed"] = Timed(**spec["timed"])
    return getattr(library, kind)(**params)


def expand(spec: dict) -> dict:
    """Every setting of a `[[strategy]]` table, keyed by its name and the parameters that vary."""
    label = spec.get("name", spec["kind"])
    settings = grid(lambda **params: build(spec, params), **spec.get("params", {}))
    return {f"{label} ({key})" if key else label: strategy for key, strategy in settings.items()}


def load_panel(data: dict, symbols: list[str]) -> Panel:
    if "snapshot" in data:
        return Panel.from_snapshot(Path(data["snapshot"])).select(symbols)
    directory = Path(data.get("data_dir", "data"))
    if "fetch" in data:
        fetch(symbols, date.fromisoformat(data["fetch"]["start"]), date.fromisoformat(data["fetch"]["end"]),
              directory)
    return Panel.from_csv(directory, symbols)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args) -> str | None:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def versions() -> dict:
    out = {}
    for name in PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def headline(returns: pd.DataFrame | pd.Series, benchmark: pd.Series) -> pd.DataFrame | dict:
    """Statistics of returns on a slice of sessions, from a starting value of 1."""
    if isinstance(returns, pd.Series):
        return summarize(returns, (1 + returns).cumprod(), 1.0, benchmark)
    return pd.DataFrame({name: headline(returns[name], benchmark) for name in returns}).T


def checks(train: pd.DataFrame, benchmark: pd.Series, pick: str, options: dict) -> dict:
    """The overfitting checks on the training sessions."""
    out = {}
    r = train[pick].to_numpy()
    sharpes = (train.mean() / train.std(ddof=1) * np.sqrt(252)).tolist()
    spread = benchmark.std(ddof=1)
    benchmark_sharpe = float(benchmark.mean() / spread * np.sqrt(252)) if spread else 0.0
    out["selected"] = {
        "setting": pick, "settings_tried": train.shape[1],
        "probabilistic_sharpe": probabilistic_sharpe(r),
        "probabilistic_sharpe_vs_benchmark": probabilistic_sharpe(r, benchmark_sharpe),
        "benchmark_sharpe": benchmark_sharpe,
        "min_track_record_sessions": min_track_record(r),
        "deflated_sharpe": deflated_sharpe(r, sharpes, train.shape[1]),
        "sharpe_interval": sharpe_interval(r, reps=options.get("bootstrap_reps", 2000)),
    }
    if train.shape[1] >= 2:
        out["pbo"] = pbo(train, options.get("pbo_splits", 16))
        out["cpcv"] = cpcv(train, **options.get("cpcv", {}))
        out["spa"] = spa(benchmark.to_numpy(), train, reps=options.get("spa_reps", 1000))
        if "walk_forward" in options:
            result = walk_forward(train, **options["walk_forward"])
            out["walk_forward"] = {"sharpe": result["sharpe"], "windows": result["windows"]}
    return out


def run_experiment(config_path: Path, output: Path, *, workers: int | None = None) -> dict:
    raw = Path(config_path).read_bytes()
    config = tomllib.loads(raw.decode())
    data, window, options = config["data"], config.get("backtest", {}), config.get("validation", {})
    symbols = list(data["symbols"])
    benchmark_symbol = window.get("benchmark")
    panel = load_panel(data, symbols)
    start = pd.Timestamp(window.get("start", panel.days[0]))
    end = pd.Timestamp(window.get("end", panel.days[-1]))
    holdout = pd.Timestamp(window["holdout"]) if "holdout" in window else None
    execution = Execution(**config.get("execution", {}))
    days = panel.days[(panel.days >= start) & (panel.days <= end)]

    if benchmark_symbol is None:
        benchmark = pd.Series(0.0, index=days, name="benchmark")
    else:
        source = panel if benchmark_symbol in symbols else load_panel(data, [benchmark_symbol])
        benchmark = benchmark_returns(source, benchmark_symbol, days)

    blocks = [expand(spec) for spec in config["strategy"]]
    strategies = {name: s for block in blocks for name, s in block.items()}
    if len(strategies) != sum(map(len, blocks)):
        raise ValueError("strategy names must be unique; set `name` on repeated kinds")
    output.mkdir(parents=True, exist_ok=True)

    leaks = pd.concat([lookahead(next(iter(block.values())), panel.window(end=end),
                                 cutoffs=options.get("lookahead_cutoffs", 8)).assign(strategy=next(iter(block)))
                       for block in blocks])
    if not leaks.empty:
        leaks.to_csv(output / "lookahead.csv", index=False)
        raise ValueError(f"decisions changed on truncated panels; see {output / 'lookahead.csv'}")

    returns, summaries = sweep(panel, strategies, execution, start=start, end=end, benchmark=benchmark, workers=workers)
    train = returns.loc[:holdout - pd.Timedelta(days=1)] if holdout is not None else returns
    pick = str((train.mean() / train.std(ddof=1)).idxmax())
    validation = checks(train, benchmark.loc[train.index], pick, options)

    table = summaries.copy()
    table["train_sharpe"] = headline(train, benchmark.loc[train.index])["sharpe"]
    if holdout is not None:
        test = returns.loc[holdout:]
        table["holdout_sharpe"] = headline(test, benchmark.loc[test.index])["sharpe"]
        validation["holdout"] = {"setting": pick, **headline(test[pick], benchmark.loc[test.index]),
                                 "benchmark": headline(benchmark.loc[test.index], benchmark.loc[test.index])}
    reference = headline(benchmark, benchmark) if benchmark_symbol else None

    pick_result = run(panel, strategies[pick].weights(panel), execution, start=start, end=end, benchmark=benchmark)
    returns.to_csv(output / "returns.csv", index_label="day")
    table.to_csv(output / "summary.csv")
    pd.DataFrame({"equity": pick_result.equity, "cash": pick_result.cash}).to_csv(output / "equity.csv", index_label="day")
    pick_result.trades.to_csv(output / "trades.csv", index=False)
    (output / "validation.json").write_text(json.dumps(validation, indent=2, default=str) + "\n")
    plot(pick_result.equity / execution.capital, (1 + benchmark).cumprod(), pick, benchmark_symbol, holdout,
         output / "equity.png")
    coverage = missing_sessions(panel.window(start, end))

    inputs = {}
    if "snapshot" in data:
        inputs["snapshot"] = Path(data["snapshot"]).name
    else:
        directory = Path(data.get("data_dir", "data"))
        for symbol in sorted(set(symbols) | ({benchmark_symbol} - {None})):
            inputs[f"{symbol}.csv"] = sha256(directory / f"{symbol}.csv")
    manifest = {
        "config": str(config_path), "config_sha256": hashlib.sha256(raw).hexdigest(), "settings": len(strategies),
        "first_day": days[0].date(), "last_day": days[-1].date(), "holdout": holdout.date() if holdout is not None else None,
        "pick": pick, "git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
        "inputs": inputs, "versions": versions(),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    (output / "report.html").write_text(report(config, table, validation, reference, coverage, manifest).html())
    return {"pick": pick, "validation": validation, "summary": table, "manifest": manifest}


def plot(equity: pd.Series, benchmark: pd.Series, pick: str, benchmark_symbol, holdout, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    figure, axis = plt.subplots(figsize=(9, 4.5), dpi=120)
    axis.plot(equity.index, equity, label=pick, linewidth=1.2)
    if benchmark_symbol:
        axis.plot(benchmark.index, benchmark, label=f"{benchmark_symbol} buy-and-hold", linewidth=1.0, alpha=0.8)
    if holdout is not None:
        axis.axvline(holdout, color="gray", linestyle="--", linewidth=1, label="holdout starts")
    axis.set_yscale("log")
    axis.set_ylabel("Growth of $1")
    axis.legend(loc="upper left", frameon=False)
    axis.grid(alpha=0.3)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)


COLUMNS = {c.key: c for c in (
    Column("strategy", "Setting", definition="Strategy name and the parameters that vary in its grid"),
    Column("volatility", "Volatility", "percent", "Standard deviation of daily returns × √252"),
    Column("calmar", "Calmar", "ratio", "CAGR ÷ max drawdown"),
    Column("turnover", "Turnover per year", "multiple", "Value traded ÷ equity at each open, summed over a year"),
    Column("gross_exposure", "Gross exposure", "multiple",
           "Average of the summed absolute position values ÷ equity at each close"),
    Column("train_sharpe", "Training Sharpe", "ratio", "Sharpe before the holdout date; the pick has the highest"),
    Column("holdout_sharpe", "Holdout Sharpe", "ratio", "Sharpe from the holdout date on, which played no part in the pick"),
    Column("check", "Check", definition="The overfitting or significance check"),
    Column("value", "Value", definition="Its result on the training sessions"),
    Column("reading", "How to read it", definition="What the value means and the usual threshold"),
    Column("missing_sessions", "Missing sessions", "int",
           "NYSE sessions without a bar between the symbol's first and last bar in the window"),
)}


def report(config, table, validation, reference, coverage, manifest) -> Report:
    selected = validation["selected"]
    keys = ["strategy", "cagr", "sharpe", "sortino", "max_drawdown", "volatility", "turnover", "gross_exposure",
            "train_sharpe"] + (["holdout_sharpe"] if "holdout_sharpe" in table else [])
    columns = tuple(COLUMNS.get(k) or STANDARD[k] for k in keys)
    rows = [dict(strategy=name, **row) for name, row in table.sort_values("train_sharpe", ascending=False).iterrows()]
    if reference is not None:
        rows.append({"strategy": f"{config['backtest']['benchmark']} buy-and-hold (dividends reinvested, no costs)",
                     **reference})
    check_rows = [
        ("Deflated Sharpe", selected["deflated_sharpe"]["dsr"],
         f"Chance the pick's Sharpe beats the best of {selected['settings_tried']} unskilled settings; want above 0.95"),
        ("Probabilistic Sharpe vs 0", selected["probabilistic_sharpe"], "Chance the true Sharpe is above 0"),
        ("Probabilistic Sharpe vs benchmark", selected["probabilistic_sharpe_vs_benchmark"],
         f"Chance the true Sharpe is above the benchmark's {selected['benchmark_sharpe']:.2f}"),
        ("95% Sharpe interval", f"{selected['sharpe_interval']['low']:.2f} to {selected['sharpe_interval']['high']:.2f}",
         "Stationary-bootstrap interval for the pick's Sharpe"),
        ("Minimum track record", f"{selected['min_track_record_sessions']:,.0f} sessions",
         "Sessions needed for 95% confidence that the Sharpe is above 0"),
    ]
    if "pbo" in validation:
        check_rows += [
            ("Probability of backtest overfitting", validation["pbo"]["pbo"],
             "Share of CSCV splits where the best in-sample setting falls to the bottom half out of sample; want low"),
            ("CPCV path Sharpe", f"{validation['cpcv']['sharpe_mean']:.2f} ± {validation['cpcv']['sharpe_std']:.2f}",
             f"Sharpe of picking the best training setting, over {validation['cpcv']['paths']} purged out-of-sample paths"),
            ("SPA p-value", validation["spa"]["consistent"],
             "Hansen's test that no setting beats the benchmark after the search; below 0.05 rejects it"),
        ]
    if "walk_forward" in validation:
        check_rows.append(("Walk-forward Sharpe", validation["walk_forward"]["sharpe"],
                           "Sharpe of the best training setting on each following window, stitched together"))
    checks_table = Table((COLUMNS["check"], COLUMNS["value"], COLUMNS["reading"]),
                         [{"check": c, "value": f"{v:.3f}" if isinstance(v, float) else v, "reading": r}
                          for c, v, r in check_rows])
    pick = selected["setting"]
    summary = [f"{manifest['settings']} settings replayed from cash on {len(coverage)} symbols, "
               f"{manifest['first_day']} to {manifest['last_day']}. The setting with the best training Sharpe is {pick}."]
    if "holdout" in validation:
        h = validation["holdout"]
        summary.append(f"From {manifest['holdout']} on, which played no part in the pick, it had a Sharpe of "
                       f"{h['sharpe']:.2f} and a CAGR of {h['cagr']:.1%}; the benchmark had {h['benchmark']['sharpe']:.2f} "
                       f"and {h['benchmark']['cagr']:.1%}.")
    if "pbo" in validation:
        summary.append(f"Probability of backtest overfitting {validation['pbo']['pbo']:.2f}; SPA p-value "
                       f"{validation['spa']['consistent']:.3f}; deflated Sharpe {selected['deflated_sharpe']['dsr']:.2f}.")
    data_rows = [{"symbol": s, "missing_sessions": n} for s, n in coverage.items()]
    return Report(
        title=config.get("name", "Portfolio backtest"), kicker="Backtest experiment", summary=tuple(summary),
        sections=(
            Section("Settings", ("Every setting, best training Sharpe first. Statistics cover the whole span.",),
                    Table(columns, rows)),
            Section("Overfitting checks", ("On the training sessions, across every setting tried.",), checks_table),
            Section("Data", (f"Code revision {manifest['git_commit']}{' with uncommitted changes' if manifest['git_dirty'] else ''}.",),
                    Table((STANDARD["symbol"], COLUMNS["missing_sessions"]), data_rows)),
        ),
        downloads=(("Equity chart", "equity.png"), ("Settings", "summary.csv"), ("Daily returns", "returns.csv"),
                   ("Pick's equity", "equity.csv"), ("Pick's trades", "trades.csv"),
                   ("Checks", "validation.json"), ("Manifest", "manifest.json")),
    )
