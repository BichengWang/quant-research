"""Standard HTML report for one `python3 -m optimizer timed` run, built from the run's output files."""

import csv
import json
from dataclasses import replace
from pathlib import Path

from quant_research.report import STANDARD, Column, Report, Section, Table

PORTFOLIO = "the portfolio of stock accounts (equal starting capital, never rebalanced)"
BASKET = "buy-and-hold of the same stocks with dividends reinvested, held the same way"


def metric(key: str, prefix: str = "", suffix: str = "") -> Column:
    """A standard statistic, read from `prefix + key`, labelled with `suffix`, measured on the portfolio."""
    base = METRICS[key]
    return replace(base, key=prefix + key, label=base.label + (f", {suffix}" if suffix else ""))


METRICS = {
    "cagr": replace(STANDARD["cagr"], definition=STANDARD["cagr"].definition + f", of {PORTFOLIO}"),
    "sharpe": replace(STANDARD["sharpe"], definition=STANDARD["sharpe"].definition + f", of {PORTFOLIO}"),
    "sortino": replace(STANDARD["sortino"], definition=STANDARD["sortino"].definition + f", of {PORTFOLIO}"),
    "alpha": replace(STANDARD["alpha"], definition=STANDARD["alpha"].definition + f"; the benchmark is {BASKET}"),
    "beta": replace(STANDARD["beta"], definition=STANDARD["beta"].definition + f"; the benchmark is {BASKET}"),
    "max_drawdown": replace(STANDARD["max_drawdown"],
                            definition=STANDARD["max_drawdown"].definition + f", of {PORTFOLIO}"),
    "wiped_share": Column("wiped_share", "Wiped out", "percent", "Share of stock accounts that lost all their equity"),
    "gross_exposure": Column("gross_exposure", "Exposure", "multiple",
                             "Average position ÷ account equity over stocks and days; 1.00× is fully invested"),
}
SETTING = Column("setting", "Setting", definition=(
    "The strategy in words: bar period; after a buy or sell signal, the position as a multiple of equity and how "
    "many bars it is held; the position between trades"))
ROLE = Column("role", "Role", definition=(
    "Why the row is here: the frozen winner, the next-best training trials, a strategy from the 9-bar study, "
    "or a control that uses no signal"))
NAMES = {"sortino": "Sortino", "sharpe": "Sharpe", "alpha": "alpha", "cagr": "CAGR"}
PARAMETERS = {
    "b_weekly": "1 uses weekly bars, 0 daily bars",
    "b_buy": "1 acts on TD9 buy signals",
    "b_sell": "1 acts on TD9 sell signals",
    "h_buy": "Bars a buy-signal position is held",
    "h_sell": "Bars a sell-signal position is held",
    "x_base": "Position between trades, as a multiple of equity",
    "x_buy": "Position after a buy signal, as a multiple of equity",
    "x_sell": "Position after a sell signal, as a multiple of equity; below 0 is a short",
    "b_rebalance": "1 re-sizes the position to its target on a schedule, so it does not drift",
    "w_rebalance": "Weeks between re-sizings",
}


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def describe(objective: dict) -> str:
    limits = (f"portfolio beta {objective['min_beta']:.2f}–{objective['max_beta']:.2f} and at most "
              f"{objective['max_wiped']:.0%} of the stock accounts wiped out")
    if objective["kind"] == "constrained":
        return (f"Maximize the portfolio's {NAMES[objective['maximize']]} with drawdown at most "
                f"{objective['max_drawdown']:.0%}, {limits}.")
    weights = ", ".join(f"{k} {v:g}" for k, v in objective["weights"].items())
    return (f"Maximize the weighted score ({weights}; each metric divided by buy-and-hold's, so buy-and-hold "
            f"scores 1) with {limits}.")


def build(run: Path, target: Path | None = None, site_root: str | None = None) -> Path:
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    evaluation, stability, trials = (read(run / name) for name in ("evaluation.csv", "stability.csv", "trials.csv"))
    objective, split, space, execution = (summary[k] for k in ("objective", "split", "space", "execution"))
    winner, dsr = summary["winner"], summary["winner"]["deflated_sharpe"]
    train = f"through {split['train_end']}"
    holdout = f"{split['holdout_start']} to {summary.get('holdout_end', 'the cutoff')}"

    settings = [
        ("Objective", describe(objective)),
        ("Trials", (f"{summary['trials']} (seed {summary['seed']}); the first {summary.get('seeded', 10)} are the "
                    "9-bar study's strategies and the signal-free controls")),
        ("Search data", f"Half A of the stocks, {train}"),
        ("Checks", f"Half B {train}; all {summary['stocks']} stocks, {holdout}"),
        ("Holds", f"1–{space['hold_max']} bars" + (f"; re-sizing every 1–{space['rebalance_max']} weeks or never"
                                                    if "rebalance_max" in space else "")),
        ("Positions", (f"between trades 0–{space['base_max']:g}×; after a buy signal 0–{space['size_max']:g}×; "
                       f"after a sell signal {space['sell_min']:g}× to {space['sell_max']:g}×, in steps of "
                       f"{space['step']:g}×")),
        ("Costs", (f"${execution['fee']:g} per fill, ${execution['slippage']:g} slippage per share, "
                   f"{execution['borrow_apr']:.0%} a year on borrowed cash")),
        ("Snapshot", summary["snapshot_sha256"]),
        ("Run time", f"{summary['minutes']:.1f} minutes"),
    ]
    item = (Column("item", "Item", definition="A setting of this run"),
            Column("value", "Value", definition="Its value"))
    parameter = (Column("parameter", "Parameter", definition="A strategy parameter the search sets"),
                 Column("value", "Value", definition="The winner's value"),
                 Column("meaning", "Meaning", definition="What the parameter controls"))
    value = Column("value", "Score", "number", "Objective score on half A over the training years")
    for row in trials:
        row["feasible"] = row["feasible"] == "True"
    top = sorted(trials, key=lambda r: (r["feasible"], float(r["value"])), reverse=True)[:20]

    report = Report(
        title=(f"TD9 parameter search: {NAMES[objective['maximize']] if objective['kind'] == 'constrained' else 'weighted'}"
               " objective"),
        kicker="Optimizer report",
        summary=(
            describe(objective),
            (f"Frozen winner: trial {winner['trial']}, {winner['label']}"
             f"{'' if winner['feasible'] else ' (no trial met every constraint; least violation)'}."),
            (f"Deflated Sharpe probability {dsr['dsr']:.2f}: the chance its training Sharpe of "
             f"{dsr['sharpe']:.2f} beats the best of {dsr['n_trials']} trials with no skill, expected near "
             f"{dsr.get('expected_max_sharpe', float('nan')):.2f}. The usual bar is 0.95."),
        ),
        sections=(
            Section("Settings", table=Table(item, [{"item": k, "value": v} for k, v in settings])),
            Section("Frozen winner", ((f"Written to winner.json before any check below was run. Training score "
                                       f"{winner['train_value']:.4f}."),),
                    Table(parameter, [{"parameter": k, "value": f"{float(v):g}", "meaning": PARAMETERS[k]}
                                      for k, v in winner["params"].items()])),
            Section("Holdout results", (f"All stocks, {holdout}. The search never scored these years.",),
                    Table((SETTING, ROLE, *(metric(k, "holdout_") for k in (
                        "cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown", "wiped_share",
                        "gross_exposure"))), evaluation)),
            Section("Training check", (f"Half A is the stocks the search used, half B the others, {train}.",),
                    Table((SETTING, ROLE, replace(value, key="train_A_value", label="Score, half A"),
                           metric("sortino", "train_A_", "half A"), metric("sortino", "train_B_", "half B"),
                           metric("alpha", "train_A_", "half A"), metric("alpha", "train_B_", "half B"),
                           metric("max_drawdown", "train_A_", "half A"),
                           metric("max_drawdown", "train_B_", "half B")), evaluation)),
            Section("Neighbour check", (("The winner with one parameter moved, scored on half A. A winner on a "
                                         "spike loses most of its score here."),),
                    Table((Column("move", "Change", definition="The one-parameter change from the winner"),
                           SETTING, value, Column("feasible", "Meets limits", "flag",
                                                  "Whether the setting met every constraint"),
                           *(metric(k) for k in ("sortino", "alpha", "beta", "max_drawdown"))), stability)),
            Section("Best trials", ("The 20 highest-scoring trials on half A, those that met the constraints first.",),
                    Table((Column("trial", "Trial", "int",
                                  "Optuna trial number; the first trials are the seeded strategies (see Settings)"),
                           SETTING, value, Column("feasible", "Meets limits", "flag",
                                                  "Whether the setting met every constraint"),
                           *(metric(k) for k in ("cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown"))),
                          top)),
        ),
        downloads=(("Every trial (CSV)", "trials.csv"), ("Checks (CSV)", "evaluation.csv"),
                   ("Neighbour check (CSV)", "stability.csv"), ("Summary (JSON)", "summary.json"),
                   ("Winner (JSON)", "winner.json")),
        footer="Rates in the CSV files are decimals: 0.0111 is 1.11%.",
    )
    target = target or run / "report.html"
    target.write_text(report.html(site_root), encoding="utf-8")
    return target
