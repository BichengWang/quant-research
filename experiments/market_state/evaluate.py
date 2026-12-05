"""Walk-forward comparison of next-candle probability forecasts on a prepared panel."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CLASSES = ["down", "keep", "up"]
HISTORY = [f"hist_{side}" for side in CLASSES]


def read_panel(path):
    frame = pd.read_parquet(path)
    frame["session"] = pd.to_datetime(frame["session"]).dt.normalize()
    frame["bar_time"] = frame.get("target_open_time", frame["session"])
    frame = frame.sort_values(["bar_time", "symbol"]).reset_index(drop=True)
    if frame.duplicated(["bar_time", "symbol"]).any():
        raise ValueError("duplicate target candle")
    asof = pd.to_datetime(frame["asof"])
    if "target_open_time" in frame:
        if (asof > frame.bar_time).any() or (frame.bar_time >= frame.target_close_time).any():
            raise ValueError("hourly observation or target times out of order")
    elif (asof >= frame.session).any():
        raise ValueError("daily observations must precede the target session")
    expected = np.select(
        [frame.bar_return < -frame.delta, frame.bar_return > frame.delta], [0, 2], default=1
    )
    if (frame.delta <= 0).any() or not np.array_equal(frame.y, expected):
        raise ValueError("labels do not match the ex-ante neutral band")
    features = [col for col in frame if col.startswith(("own_", "ctx_"))]
    if not np.isfinite(frame[features + HISTORY + ["bar_return", "delta"]]).all().all():
        raise ValueError("nonfinite model inputs or outcomes")
    if (frame[HISTORY] <= 0).any().any() or not np.allclose(frame[HISTORY].sum(axis=1), 1):
        raise ValueError("historical probabilities must be smoothed and sum to one")
    return frame


def observed_loss(prob, labels):
    return -np.log(np.clip(prob[np.arange(len(labels)), labels], 1e-15, 1))


def calibrated(model, features, train, valid, test, binary=False):
    y_train = (train.y != 1).astype(int) if binary else train.y
    y_valid = (valid.y != 1).astype(int) if binary else valid.y
    model.fit(train[features], y_train)
    if list(model.classes_) != list(range(2 if binary else 3)):
        raise ValueError("missing target class in training fold")
    valid_logits = np.log(np.maximum(model.predict_proba(valid[features]), 1e-15))

    def objective(temperature):
        prob = softmax(valid_logits / temperature, axis=1)
        return observed_loss(prob, y_valid.to_numpy()).mean()

    temperature = minimize_scalar(objective, method="bounded", bounds=(0.5, 5.0)).x
    test_logits = np.log(np.maximum(model.predict_proba(test[features]), 1e-15))
    return softmax(test_logits / temperature, axis=1), temperature


def predictions(train, valid, test):
    prior = (np.bincount(train.y, minlength=3) + 1) / (len(train) + 3)
    yield "prior", np.tile(prior, (len(test), 1)), None
    yield "history", test[HISTORY].to_numpy(), None
    if "ctx_target_hour" in train:
        counts = pd.crosstab(train.ctx_target_hour, train.y).reindex(columns=[0, 1, 2], fill_value=0)
        slot_prior = (counts + 1).div(counts.sum(axis=1) + 3, axis=0)
        yield "clock_prior", slot_prior.loc[test.ctx_target_hour].to_numpy(), None
    own = sorted(col for col in train if col.startswith("own_"))
    context = sorted(col for col in train if col.startswith("ctx_"))
    if not own or not context:
        raise ValueError("expected both own_ and ctx_ features")
    for block, features in [("own", own), ("context", own + context)]:
        for name, model in [
            ("logistic", make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000))),
            ("boost", LGBMClassifier(n_estimators=100, learning_rate=0.04, num_leaves=7,
                                     min_child_samples=100, reg_lambda=5.0, n_jobs=2,
                                     random_state=41, deterministic=True, force_col_wise=True,
                                     verbosity=-1)),
        ]:
            prob, temperature = calibrated(model, features, train, valid, test)
            yield f"{name}_{block}", prob, temperature
            if block == "context":
                # Isolate observable clock and broad-market state from the richer block.
                if name == "boost" and "ctx_target_hour" in context:
                    for subset, extra in [("clock", ["ctx_target_hour"]),
                                          ("clock_daily", [c for c in context if not c.startswith("ctx_peer")])]:
                        reduced, temp = calibrated(model, own + extra, train, valid, test)
                        yield f"boost_{subset}", reduced, temp
                if name == "logistic" and "ctx_beta_60d" in context:
                    reduced, temp = calibrated(model, own + [c for c in context if c.startswith("ctx_spy")],
                                               train, valid, test)
                    yield "logistic_market", reduced, temp
                # Preserve exactly the model's P(Keep); forecast only a historical sign bias.
                up_share = prior[2] / (prior[0] + prior[2])
                yield f"{name}_fixed_side", split_move(1 - prob[:, 1], up_share), temperature
                # Fit a genuinely binary challenger, using the same features and hyperparameters.
                binary, temperature = calibrated(model, features, train, valid, test, binary=True)
                yield f"{name}_move", split_move(binary[:, 1], up_share), temperature


def split_move(p_move, up_share):
    return np.column_stack([p_move * (1 - up_share), 1 - p_move, p_move * up_share])


def forecast_year(frame, year, *, targets=None):
    """Fit and calibrate on the source panel, optionally scoring a separate target asset."""
    years = frame.session.dt.year
    train = frame[years < year - 1]
    valid = frame[years == year - 1]
    test = frame[years == year] if targets is None else targets
    if not test.empty and test.session.dt.year.min() < year:
        raise ValueError("target dates precede the model's test year")
    if train.empty or valid.empty or test.empty:
        raise ValueError(f"missing training, calibration or test data for {year}")
    # Purge a whole exchange session at both boundaries, across all symbols and hours.
    train = train[train.session < train.session.max()]
    valid = valid[valid.session < valid.session.max()]
    # Estimate conditional move sizes in threshold units from realized training bars only.
    class_size = (np.expm1(train.bar_return) / train.delta).groupby(train.y).mean()
    rows = []
    for name, prob, temperature in predictions(train, valid, test):
        out = test[["session", "bar_time", "symbol", "y", "bar_return"]].copy()
        out[CLASSES] = prob
        out["model"] = name
        out["test_year"] = test.session.dt.year
        out["temperature"] = temperature if temperature is not None else np.nan
        out["expected_return"] = (prob @ class_size.loc[[0, 1, 2]].to_numpy()) * test.delta
        rows.append(out)
    return pd.concat(rows, ignore_index=True)


def metrics(rows):
    prob = rows[CLASSES].to_numpy()
    labels = rows.y.to_numpy()
    moves = labels != 1
    prob_move = prob[:, 0] + prob[:, 2]
    move_loss = -np.log(np.where(moves, prob_move, prob[:, 1])).mean()
    p_side = np.where(labels == 2, prob[:, 2], prob[:, 0]) / prob_move
    pred = prob.argmax(axis=1)
    return {
        "rows": len(rows), "sessions": rows.session.nunique(),
        "log_loss": observed_loss(prob, labels).mean(), "move_loss": move_loss,
        "side_loss": -np.log(p_side[moves]).mean(),
        "side_accuracy": ((prob[moves, 2] > prob[moves, 0]) == (labels[moves] == 2)).mean(),
        "brier": np.square(prob - np.eye(3)[labels]).sum(axis=1).mean(),
        "balanced_accuracy": balanced_accuracy_score(labels, pred),
        "macro_f1": f1_score(labels, pred, labels=[0, 1, 2], average="macro", zero_division=0),
    }


def model_comparisons(models):
    pairs = [("boost_context", ref) for ref in (
        "prior", "history", "boost_own", "logistic_context", "boost_fixed_side"
    )] + [("logistic_context", ref) for ref in ("logistic_own", "logistic_fixed_side", "prior")]
    for name in ("logistic", "boost"):
        pairs.extend((f"{name}_move", ref) for ref in ("prior", "boost_context", "logistic_context"))
    if "boost_clock" in models:
        pairs.extend([("boost_clock", "boost_own"), ("boost_clock_daily", "boost_clock"),
                      ("boost_context", "boost_clock_daily"), ("boost_move", "clock_prior")])
    if "logistic_market" in models:
        pairs.append(("logistic_context", "logistic_market"))
    return pairs


def paired_differences(rows, pairs=None):
    """Paired row-mean log-loss differences, resampling session blocks within test years."""
    table = rows[["session", "test_year", "model"]].copy()
    table["loss"] = observed_loss(rows[CLASSES].to_numpy(), rows.y.to_numpy())
    totals = table.groupby(["test_year", "session", "model"]).loss.sum().unstack()
    counts = table[table.model == "prior"].groupby(["test_year", "session"]).size()
    if pairs is None:
        pairs = model_comparisons(totals)
    differences = np.column_stack([(totals[a] - totals[b]).to_numpy() for a, b in pairs])
    value = differences.sum(axis=0) / counts.sum()
    rng = np.random.default_rng(41)
    sums = np.zeros((2000, len(pairs)))
    sizes = np.zeros(2000)
    for indices in totals.groupby(level="test_year", sort=False).indices.values():
        n = len(indices)
        # Circular blocks keep the first and last observed sessions equally represented.
        starts = rng.integers(n, size=(len(sizes), (n + 19) // 20, 1))
        sample = indices[((starts + np.arange(20)) % n).reshape(len(sizes), -1)[:, :n]]
        sums += differences[sample].sum(axis=1)
        sizes += counts.to_numpy()[sample].sum(axis=1)
    bounds = np.quantile(sums / sizes[:, None], [0.025, 0.975], axis=0)
    return pd.DataFrame([
        dict(model=a, reference=b, difference=value[i], lower=bounds[0, i], upper=bounds[1, i])
        for i, (a, b) in enumerate(pairs)
    ])


def economics(rows, slots, cost_bps):
    """Illustrative equal-slot long/cash book; enter at bar open and flatten at its close."""
    if rows.groupby("bar_time").size().max() > slots:
        raise ValueError("more simultaneous targets than capital slots")
    cost = cost_bps / 10000
    take = rows.expected_return > cost
    net = take * (np.expm1(rows.bar_return) - cost) / slots
    def summarize(net):
        bars = net.groupby([rows.session, rows.bar_time]).sum()
        daily = (1 + bars).groupby(level="session").prod() - 1
        wealth = np.r_[1.0, (1 + daily).cumprod()]
        return (wealth[-1] - 1, np.sqrt(252) * daily.mean() / daily.std() if daily.std() else np.nan,
                (1 - wealth / np.maximum.accumulate(wealth)).max())
    ret, sharpe, dd = summarize(net)
    passive, _, _ = summarize((np.expm1(rows.bar_return) - cost) / slots)
    return dict(cost_bps=cost_bps, entries=take.sum(), round_trip_rate=take.mean(),
                net_return=ret, net_sharpe=sharpe, max_drawdown=dd, always_enter_return=passive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    parser.add_argument("--first-test", type=int, required=True)
    parser.add_argument("--last-test", type=int, required=True)
    parser.add_argument("--slots", type=int, required=True, help="capital slots per concurrent bar")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    frame = read_panel(args.panel)
    rows = pd.concat([forecast_year(frame, year) for year in range(args.first_test, args.last_test + 1)])
    args.output.mkdir(parents=True, exist_ok=True)
    rows.to_parquet(args.output / "forecasts.parquet", index=False)
    reports, trading, calibration = [], [], []
    for name, part in rows.groupby("model"):
        reports.append(dict(model=name, period="all", **metrics(part)))
        for year, group in part.groupby("test_year"):
            reports.append(dict(model=name, period=year, **metrics(group)))
        for cost in (0, 5, 10):
            trading.append(dict(model=name, **economics(part, args.slots, cost)))
        for k, label in enumerate(CLASSES):
            bins = np.minimum((part[label] * 10).astype(int), 9)
            for bucket, group in part.groupby(bins):
                calibration.append(dict(model=name, label=label, lower=bucket / 10,
                                        count=len(group), forecast=group[label].mean(),
                                        observed=(group.y == k).mean()))
    for filename, data in [
        ("scores", pd.DataFrame(reports)), ("paired", paired_differences(rows)),
        ("calibration", pd.DataFrame(calibration)), ("trading", pd.DataFrame(trading)),
    ]:
        data.to_csv(args.output / f"{filename}.csv", index=False, float_format="%.8f")


if __name__ == "__main__":
    main()
