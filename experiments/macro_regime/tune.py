"""Tune, select, calibrate-check and freeze the macro-regime timing model.

Selection discipline
--------------------
Every configuration is scored only on walk-forward out-of-sample predictions for test years
2005-2019.  ``stop_year=2019`` and :func:`selection_view` make the holdout physically
unavailable; no post-2019 row or label enters a fit, a calibrator or the objective.
Objective (fixed a priori): the *mean* of the net-of-cost pre-holdout Sharpe ratios of the
SPY and QQQ strategies, requiring average exposure >= 0.5 for both.  Ties are broken by
lower pre-holdout log loss.  A-priori rules compete with the learned models, so the frozen
configuration can legitimately be a rule.

At most ``MAX_TRIALS`` configurations are evaluated and every one is logged to
``data/macro-regime/results/tune/trials.csv``.  The winner's selection-set Sharpe is
reported with a Bailey-Lopez de Prado deflated Sharpe ratio using the trial count and the
dispersion of trial Sharpe ratios.
"""

import argparse
import json
import subprocess
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew

from . import features
from .backtest import metrics, simulate
from .models.calibration import calibration_stats, horizon_label
from .models.spec import RULE_GROUPS, exposure_kwargs, frozen_predictions

START = pd.Timestamp("2005-01-01")
SELECTION_END = pd.Timestamp("2020-01-01")
TICKERS = ("SPY", "QQQ")
MAX_TRIALS = 60
MIN_EXPOSURE = 0.5
EULER_GAMMA = 0.5772156649015329

EXPOSURES = [
    {"type": "binary", "threshold": 0.5},
    {"type": "prop", "low": 0.45, "high": 0.55},
]
LGBM_VARIANTS = [
    dict(n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=60,
         colsample_bytree=0.5),
    dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=40,
         colsample_bytree=0.3),
]


def make_config(family, params, groups, horizon, exposure, calibration="auto"):
    return {
        "family": family,
        "params": dict(params),
        "groups": list(groups),
        "horizon_weeks": int(horizon),
        "label_col": "label_13w" if horizon > 4 else "label",
        "purge_weeks": int(horizon),
        "exposure": dict(exposure),
        "calibration": {"method": calibration, "years": 3, "refit_full": True},
        "min_coverage_years": 8.0,
    }


def selection_view(panel, horizon_weeks):
    """Panel restricted to the selection period, with unrealised labels masked.

    Rows from 2020 onward are erased outright.  Labels whose forward window crosses the
    holdout boundary are also masked, so the log-loss tie-break cannot read post-2019 prices
    through the last few 2019 labels.
    """
    out = panel.copy()
    out.loc[out.index >= SELECTION_END, :] = np.nan
    crossing = out.index > SELECTION_END - pd.Timedelta(weeks=horizon_weeks + 1)
    for column in features.TARGET_COLUMNS:
        if column in out:
            out.loc[crossing, column] = np.nan
    return out


def selection_metrics(p, panel, horizon_weeks):
    """Probability metrics on selection rows whose label was fully realised before 2020."""
    label = horizon_label(panel, horizon_weeks)
    frame = pd.DataFrame({"p": pd.Series(p), "y": pd.Series(label)})
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    if frame.empty:
        return {"n": 0, "log_loss": np.nan, "auc": np.nan, "brier": np.nan, "ece": np.nan}
    return calibration_stats(frame.p.to_numpy(), frame.y.to_numpy())


def _daily_excess(sim):
    if sim.empty:
        return None
    rets = sim.equity.pct_change().dropna()
    cash = sim.cash.shift(1).reindex(rets.index)
    return (rets - cash).dropna()


class Trials:
    """Ordered trial log with a hard budget."""

    def __init__(self):
        self.rows = []
        self.returns = {}

    def add(self, row):
        if len(self.rows) >= MAX_TRIALS:
            raise RuntimeError(f"trial budget {MAX_TRIALS} exhausted")
        trial = len(self.rows) + 1
        self.rows.append({"trial": trial, **row})
        return trial

    def __len__(self):
        return len(self.rows)


def evaluate_config(trials, config, panels, prices, dff, stage, note=""):
    """Backtest one configuration on the selection set and append it to the trial log."""
    horizon = config["horizon_weeks"]
    sharpes, exposures_, loglosses, aucs, briers, max_dds = [], [], [], [], [], []
    excess_parts = []
    valid = True
    for ticker in TICKERS:
        view = selection_view(panels[ticker], horizon)
        p = frozen_predictions(view, config, stop_year=2019)
        p = p[(p.index >= START) & (p.index < SELECTION_END)]
        if p.notna().sum() < 60:
            valid = False
            sharpes.append(np.nan)
            exposures_.append(np.nan)
            loglosses.append(np.nan)
            aucs.append(np.nan)
            briers.append(np.nan)
            max_dds.append(np.nan)
            continue
        label = horizon_label(view, horizon)
        selection_prices = prices[ticker].loc[prices[ticker].index < SELECTION_END]
        sim = simulate(selection_prices, p, dff, **exposure_kwargs(config))
        m = metrics(sim, p, label, START, SELECTION_END)
        stats = selection_metrics(p, view, horizon)
        sharpes.append(m["sharpe"])
        exposures_.append(m["avg_exposure"])
        loglosses.append(stats["log_loss"])
        aucs.append(stats["auc"])
        briers.append(stats["brier"])
        max_dds.append(m["max_dd"])
        part = _daily_excess(sim)
        if part is not None:
            excess_parts.append(part)

    finite = all(np.isfinite(sharpes))
    if not finite:
        valid = False
    if not all(np.isfinite(x) for x in exposures_) or min(exposures_) < MIN_EXPOSURE:
        valid = False
    objective = float(np.mean(sharpes)) if valid else -1e9
    logloss_mean = float(np.nanmean(loglosses)) if np.isfinite(loglosses).any() else np.nan
    combined = (pd.concat(excess_parts, axis=1).dropna().mean(axis=1)
                if excess_parts else pd.Series(dtype=float))
    row = {
        "stage": stage,
        "note": note,
        "family": config["family"],
        "params": json.dumps(config["params"], sort_keys=True),
        "groups": json.dumps(config["groups"]),
        "horizon_weeks": horizon,
        "exposure": json.dumps(config["exposure"], sort_keys=True),
        "calibration": config["calibration"]["method"],
        "objective": objective,
        "sharpe_spy": float(sharpes[0]),
        "sharpe_qqq": float(sharpes[1]),
        "log_loss": logloss_mean,
        "auc_spy": float(aucs[0]),
        "auc_qqq": float(aucs[1]),
        "brier_spy": float(briers[0]),
        "brier_qqq": float(briers[1]),
        "avg_exposure_spy": float(exposures_[0]),
        "avg_exposure_qqq": float(exposures_[1]),
        "max_dd_spy": float(max_dds[0]),
        "max_dd_qqq": float(max_dds[1]),
        "valid": bool(valid),
        "config": json.dumps(config, sort_keys=True),
    }
    trial = trials.add(row)
    trials.returns[trial] = combined
    return trials.rows[-1], trial


def group_ic_order(panels, horizon):
    """Rank feature groups by univariate pre-holdout rank IC with forward excess return."""
    target = "fwd_4w_excess" if horizon <= 4 else "fwd_13w_excess"
    cutoff = SELECTION_END - pd.Timedelta(weeks=horizon + 1)
    scores = {}
    for group, columns in features.FEATURE_GROUPS.items():
        best = 0.0
        for column in columns:
            ics = []
            for ticker in TICKERS:
                panel = panels[ticker]
                sub = panel.loc[panel.index < cutoff, [column, target]].dropna()
                if len(sub) < 100:
                    continue
                value = sub[column].corr(sub[target], method="spearman")
                if np.isfinite(value):
                    ics.append(abs(float(value)))
            if ics:
                best = max(best, float(np.mean(ics)))
        scores[group] = best
    return sorted(scores, key=lambda g: (-scores[g], g))


def deflated_sharpe(returns, trial_sharpes, n_trials):
    """Bailey & Lopez de Prado deflated Sharpe ratio for the selected strategy."""
    r = np.asarray(pd.Series(returns).dropna(), dtype=float)
    sharpes = np.asarray([s for s in trial_sharpes if np.isfinite(s)], dtype=float)
    out = {"n_trials": int(n_trials), "n_obs": int(len(r)), "dsr": np.nan,
           "sr_ann": np.nan, "sr_period": np.nan, "sr0_period": np.nan,
           "trial_sr_var": np.nan, "skew": np.nan, "kurtosis": np.nan}
    if len(r) < 20:
        return out
    sr = float(r.mean() / r.std(ddof=1))
    g3 = float(skew(r))
    g4 = float(kurtosis(r, fisher=False))
    out.update(sr_period=sr, sr_ann=sr * np.sqrt(252.0), skew=g3, kurtosis=g4)
    if len(sharpes) < 2 or n_trials < 2:
        return out
    var_period = float(np.var(sharpes / np.sqrt(252.0), ddof=1))
    z1 = norm.ppf(1.0 - 1.0 / n_trials)
    z2 = norm.ppf(1.0 - 1.0 / (n_trials * np.e))
    sr0 = np.sqrt(var_period) * ((1.0 - EULER_GAMMA) * z1 + EULER_GAMMA * z2)
    denom = np.sqrt(max(1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr, 1e-12))
    dsr = norm.cdf((sr - sr0) * np.sqrt(len(r) - 1.0) / denom)
    out.update(sr0_period=float(sr0), trial_sr_var=var_period, dsr=float(dsr))
    return out


def _prepare_panels(book):
    panels = {}
    for ticker in TICKERS:
        panel = features.build_features(ticker, book)
        excess = panel["fwd_13w_excess"].to_numpy(dtype=float)
        panel["label_13w"] = np.where(np.isfinite(excess), (excess > 0).astype(float), np.nan)
        panels[ticker] = panel
    return panels


def run_search(book=None, out=Path("data/macro-regime/results/tune"), config_path=None):
    book = book or features.Book()
    panels = _prepare_panels(book)
    prices = {ticker: book.price(ticker) for ticker in TICKERS}
    dff = book.series("DFF")
    trials = Trials()

    # Stage A: a-priori rules (fixed before any evaluation).
    for name in ("sma10m", "growth_trend", "credit_rule", "vix_rule"):
        config = make_config("rule", {"rule": name}, RULE_GROUPS[name], 4,
                             {"type": "binary", "threshold": 0.5}, calibration="none")
        evaluate_config(trials, config, panels, prices, dff, "rule", name)

    # Stage B: model family / hyperparameters / horizon / exposure on all feature groups.
    all_groups = list(features.FEATURE_GROUPS)
    for C, horizon, exposure in product((0.03, 0.2, 1.0), (4, 13), EXPOSURES):
        config = make_config("logit", {"C": C}, all_groups, horizon, exposure)
        evaluate_config(trials, config, panels, prices, dff, "model",
                        f"logit C={C} h={horizon}")
    for variant, horizon, exposure in product(LGBM_VARIANTS, (4, 13), EXPOSURES):
        config = make_config("lightgbm", variant, all_groups, horizon, exposure)
        evaluate_config(trials, config, panels, prices, dff, "model",
                        f"lgbm {variant['num_leaves']}L h={horizon}")

    # Stage C: ordered forward group selection from two seeds under the best stage-B model.
    learned = [row for row in trials.rows if row["stage"] == "model" and row["valid"]]
    if not learned:
        raise RuntimeError("no valid model configuration in stage B")
    best_row = max(learned, key=lambda row: (row["objective"], -row["log_loss"]))
    base = json.loads(best_row["config"])
    order = group_ic_order(panels, base["horizon_weeks"])

    for seed in (["technical"], ["credit", "labor"]):
        groups = list(seed)
        config = {**base, "groups": groups}
        row, _ = evaluate_config(trials, config, panels, prices, dff, "groups",
                                 f"seed {seed}")
        best_objective = row["objective"] if row["valid"] else -1e9
        misses = 0
        for group in order:
            if group in groups:
                continue
            candidate = groups + [group]
            config = {**base, "groups": candidate}
            row, _ = evaluate_config(trials, config, panels, prices, dff, "groups",
                                     f"{'+'.join(groups)}+{group}")
            if row["valid"] and row["objective"] > best_objective + 1e-9:
                groups, best_objective = candidate, row["objective"]
                misses = 0
            else:
                misses += 1
            if misses >= 2:
                break

    # Stage D: exposure robustness on the best learned configuration.
    learned = [row for row in trials.rows if row["stage"] in ("model", "groups")
               and row["valid"]]
    best_row = max(learned, key=lambda row: (row["objective"], -row["log_loss"]))
    best_config = json.loads(best_row["config"])
    for exposure in ({"type": "binary", "threshold": 0.6},
                     {"type": "prop", "low": 0.35, "high": 0.65}):
        if exposure == best_config["exposure"]:
            continue
        evaluate_config(trials, {**best_config, "exposure": exposure}, panels, prices, dff,
                        "exposure", "final exposure robustness")

    valid_rows = [row for row in trials.rows if row["valid"]]
    if not valid_rows:
        raise RuntimeError("no configuration met the exposure guard")
    winner = max(valid_rows, key=lambda row: (row["objective"], -row["log_loss"]))
    winner_config = json.loads(winner["config"])

    sharpes = [row["objective"] for row in trials.rows if row["valid"]]
    dsr = deflated_sharpe(trials.returns[winner["trial"]], sharpes, len(trials))
    code_sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()

    selection = {
        key: winner[key] for key in
        ("objective", "sharpe_spy", "sharpe_qqq", "log_loss", "auc_spy", "auc_qqq",
         "brier_spy", "brier_qqq", "avg_exposure_spy", "avg_exposure_qqq",
         "max_dd_spy", "max_dd_qqq")
    }
    frozen = {
        "name": "macro-regime-frozen-v1",
        "family": winner_config["family"],
        "params": winner_config["params"],
        "groups": winner_config["groups"],
        "horizon_weeks": winner_config["horizon_weeks"],
        "label_col": winner_config["label_col"],
        "purge_weeks": winner_config["purge_weeks"],
        "exposure": winner_config["exposure"],
        "calibration": winner_config["calibration"],
        "min_coverage_years": winner_config["min_coverage_years"],
        "objective": ("mean of SPY and QQQ pre-holdout net Sharpe; "
                      "avg exposure >= 0.5; ties on lower log loss"),
        "selection_period": [str(START.date()), "2019-12-31"],
        "selection_metrics": selection,
        "trial_count": len(trials),
        "dsr": dsr,
        "code_sha": code_sha,
    }
    config_path = Path(config_path or Path(__file__).with_name("models") / "frozen.json")
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(frozen, indent=2) + "\n")

    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(trials.rows)
    frame["_sort"] = [-row["objective"] for row in trials.rows]
    frame = frame.sort_values(["_sort", "log_loss"]).drop(columns="_sort")
    frame.to_csv(out / "trials.csv", index=False)

    lines = [
        "# Macro-regime tuning trials", "",
        f"Trials: {len(trials)} / {MAX_TRIALS}. Objective: mean pre-holdout net Sharpe "
        "(SPY, QQQ), exposure >= 0.5, log-loss tie-break.", "",
        f"Winner: **{frozen['family']}** params={json.dumps(frozen['params'])} "
        f"groups={frozen['groups']} horizon={frozen['horizon_weeks']}w "
        f"exposure={frozen['exposure']}", "",
        f"DSR {dsr['dsr']:.4f} (SR_ann {dsr['sr_ann']:.3f}, trials {dsr['n_trials']}, "
        f"trial SR variance {dsr['trial_sr_var']:.6f})", "",
    ]
    learned_rows = [row for row in trials.rows if row["stage"] != "rule" and row["valid"]]
    if learned_rows:
        best_learned = max(learned_rows, key=lambda r: (r["objective"], -r["log_loss"]))
        lines += [
            f"Best learned configuration: {best_learned['family']} "
            f"h={best_learned['horizon_weeks']}w groups="
            f"{json.loads(best_learned['groups'])} exposure="
            f"{json.loads(best_learned['exposure'])['type']} "
            f"objective {best_learned['objective']:.3f} "
            f"(SPY {best_learned['sharpe_spy']:.3f}, QQQ {best_learned['sharpe_qqq']:.3f}) "
            f"vs winner {winner['objective']:.3f}.", "",
            "The learned models were calibrated inside every fold (last 3 training years "
            "held out; isotonic with >=150 rows, otherwise Platt; base model refit on the "
            "full training window). Features without ~8 years of history inside a fold are "
            "dropped before imputation.", "",
        ]
    lines += [
        "| Trial | Stage | Family | Horizon | Groups | Exposure | Sharpe SPY | Sharpe QQQ "
        "| Mean | LogLoss | AvgExp | Valid |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in trials.rows[:20]:
        lines.append(
            f"| {row['trial']} | {row['stage']} | {row['family']} | {row['horizon_weeks']}w "
            f"| {','.join(json.loads(row['groups']))} | "
            f"{json.loads(row['exposure'])['type']} | {row['sharpe_spy']:.3f} "
            f"| {row['sharpe_qqq']:.3f} | {row['objective']:.3f} | {row['log_loss']:.3f} "
            f"| {min(row['avg_exposure_spy'], row['avg_exposure_qqq']):.3f} | {row['valid']} |")
    (out / "tune.md").write_text("\n".join(lines) + "\n")

    print(f"trials: {len(trials)}")
    print(f"winner: {frozen['family']} {frozen['params']} groups={frozen['groups']} "
          f"h={frozen['horizon_weeks']} exposure={frozen['exposure']}")
    print(f"selection mean Sharpe {winner['objective']:.3f} "
          f"(SPY {winner['sharpe_spy']:.3f}, QQQ {winner['sharpe_qqq']:.3f}) "
          f"DSR {dsr['dsr']:.3f}")
    print(f"wrote {config_path} and {out}")
    return frozen, frame, trials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("data/macro-regime/results/tune"))
    parser.add_argument("--config", type=Path,
                        default=Path(__file__).with_name("models") / "frozen.json")
    args = parser.parse_args()
    run_search(out=args.out, config_path=args.config)


if __name__ == "__main__":
    main()
