"""Standard HTML report for one `python3 -m optimizer turtle` run, built from the run's output files."""

import csv
import json
from dataclasses import replace
from pathlib import Path

from quant_research.report import STANDARD, Column, Report, Section, Table

ACCOUNT = "one account trading all 23 ETFs, started from cash on the window's first day"
METRICS = {
    "cagr": replace(STANDARD["cagr"], definition=STANDARD["cagr"].definition + f", of {ACCOUNT}"),
    "sharpe": Column("sharpe", "Sharpe", "ratio",
                     "Mean daily return over the 13-week T-bill ÷ its standard deviation × √252"),
    "sortino": Column("sortino", "Sortino", "ratio",
                      "Mean daily return over the T-bill ÷ the root mean square of those returns with gains counted "
                      "as zero × √252"),
    "max_drawdown": replace(STANDARD["max_drawdown"], definition=STANDARD["max_drawdown"].definition + f", of {ACCOUNT}"),
    "gross_exposure": Column("gross_exposure", "Exposure", "multiple",
                             "Average value of all positions, long plus short, ÷ equity; 1.00× is fully invested"),
    "trades": Column("trades", "Trades", "int", "Closed trades in the window"),
}
SETTING = Column("setting", "Setting", definition=(
    "The system in words: entry and exit channels in sessions, the skip rule, risk per unit, stop distance, "
    "units per ETF and whether it shorts"))
ROLE = Column("role", "Role", definition=(
    "Why the row is here: the frozen winner, the next-best training trials, an original Turtle system, "
    "or a benchmark held without trading costs"))
FEASIBLE = Column("feasible", "Meets limits", "flag", "Whether the setting met the drawdown limit and kept its account")
NAMES = {"sharpe": "Sharpe ratio", "sortino": "Sortino ratio", "cagr": "CAGR", "calmar": "Calmar ratio"}
PARAMETERS = {
    "entry": "Breakout channel that opens a trade, in sessions",
    "exit_share": "Exit channel as a share of the entry channel",
    "skip": "1 skips a breakout after a winning one and enters on a breakout 2.75 times as long instead",
    "risk": "Share of the sizing account one unit gains or loses per N",
    "stop_n": "Stop distance behind the latest fill, in N",
    "add_n": "Price move beyond the previous fill that adds a unit, in N",
    "max_units": "Units per ETF",
    "shorts": "1 takes short breakouts",
}


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def metric(key: str, prefix: str = "", suffix: str = "") -> Column:
    base = METRICS[key]
    return replace(base, key=prefix + key, label=base.label + (f", {suffix}" if suffix else ""))


def describe(objective: dict) -> str:
    return (f"Maximize the training {NAMES[objective['maximize']]} with drawdown at most "
            f"{objective['max_drawdown']:.0%} and the account never wiped out.")


def build(run: Path, target: Path | None = None, site_root: str | None = None) -> Path:
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    evaluation, stability, trials = (read(run / name) for name in ("evaluation.csv", "stability.csv", "trials.csv"))
    objective, split, space = summary["objective"], summary["split"], summary["space"]
    winner, dsr = summary["winner"], summary["winner"]["deflated_sharpe"]
    train = f"{split['train_start']} to {split['train_end']}"
    holdout = f"{split['holdout_start']} to the last session"
    score = Column("value", "Score", "number", f"Training {NAMES[objective['maximize']]}")

    settings = [
        ("Objective", describe(objective)),
        ("Trials", (f"{summary['trials']} (seed {summary['seed']}), {summary['feasible_trials']} within the limits; "
                    "the first 4 are the original systems at 1% and 0.25% risk")),
        ("Training", train),
        ("Holdout", holdout),
        ("Entry channel", f"{space['entry_min']}–{space['entry_max']} sessions"),
        ("Risk per unit", f"{space['risk_min']:.2%}–{space['risk_max']:.2%}"),
        ("Stop, add", f"{space['stop_min']:g}–{space['stop_max']:g}N, {space['add_min']:g}–{space['add_max']:g}N"),
        ("Costs", f"{summary['cost_bp']:g} bp of traded value per side; cash earns and borrowing pays the T-bill"),
        ("Run time", f"{summary['minutes']:.1f} minutes"),
    ]
    item = (Column("item", "Item", definition="A setting of this run"),
            Column("value", "Value", definition="Its value"))
    parameter = (Column("parameter", "Parameter", definition="A system parameter the search sets"),
                 Column("value", "Value", definition="The winner's value"),
                 Column("meaning", "Meaning", definition="What the parameter controls"))
    for row in trials:
        row["feasible"] = row["feasible"] == "True"
    top = sorted(trials, key=lambda r: (r["feasible"], float(r["value"])), reverse=True)[:20]
    window = ("cagr", "sharpe", "sortino", "max_drawdown", "gross_exposure", "trades")

    report = Report(
        title=f"Turtle parameter search: {NAMES[objective['maximize']]} objective",
        kicker="Optimizer report",
        summary=(
            describe(objective),
            (f"Frozen winner: trial {winner['trial']}, {winner['label']}"
             f"{'' if winner['feasible'] else ' (no trial met every limit; least violation)'}."),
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
            Section("Holdout results", (f"{holdout}. The search never scored these years.",),
                    Table((SETTING, ROLE, *(metric(k, "holdout_") for k in window)), evaluation)),
            Section("Training results", (f"{train}, the years the search scored.",),
                    Table((SETTING, ROLE, *(metric(k, "train_") for k in window)), evaluation)),
            Section("Neighbour check", (("The winner with one parameter moved, scored on the training years. A "
                                         "winner on a spike loses most of its score here."),),
                    Table((Column("move", "Change", definition="The one-parameter change from the winner"),
                           SETTING, score, FEASIBLE, *(metric(k) for k in ("cagr", "max_drawdown"))), stability)),
            Section("Best trials", ("The 20 highest-scoring trials, those within the limits first.",),
                    Table((Column("trial", "Trial", "int", "Optuna trial number; 0–3 are the original systems"),
                           SETTING, score, FEASIBLE, *(metric(k) for k in window)), top)),
        ),
        downloads=(("Every trial (CSV)", "trials.csv"), ("Checks (CSV)", "evaluation.csv"),
                   ("Neighbour check (CSV)", "stability.csv"), ("Summary (JSON)", "summary.json"),
                   ("Winner (JSON)", "winner.json")),
        footer="Rates in the CSV files are decimals: 0.0433 is 4.33%.",
    )
    target = target or run / "report.html"
    target.write_text(report.html(site_root), encoding="utf-8")
    return target
