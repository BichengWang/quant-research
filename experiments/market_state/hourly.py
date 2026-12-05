"""Prepare SPY next-hour examples from the pinned public LEAN sample."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd


REVISION = "5871a1d2832b2e604d65060abce3ecd5d9a14c6a"
SOURCE = f"https://raw.githubusercontent.com/QuantConnect/Lean/{REVISION}/Data"
SOURCES = {
    "equity/usa/hour/spy.zip": "27af83adec03a3dff2bfda0d4edc077a5085f83a8b71f4ac156af3480e2e99d4",
    "equity/usa/hour/aapl.zip": "a54e1a7cc2a534619232b3f888bd3a3871b4ea37a251cbeb60e543bb9124b203",
    "equity/usa/hour/bac.zip": "ddcca25428da0c20df8ced89eaa2114189f28dba351f21d369f8c5e9f57ced20",
    "equity/usa/hour/ibm.zip": "9f68237e53e6b6d589afed4652a34de952294eef53055552c9bf55e822c60933",
    "market-hours/market-hours-database.json": "7d205c2c7024386d4ec80afcbb4d3ead74ecc89a9205378a3cc01547c119eaa2",
}
HOUR = pd.Timedelta(hours=1)
ZONE = "America/New_York"


def check_sources(directory, fetch):
    for remote, expected in SOURCES.items():
        path = directory / Path(remote).name
        if fetch and not path.exists():
            with urlopen(f"{SOURCE}/{remote}", timeout=60) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Unexpected downloaded checksum for {remote}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if not path.is_file():
            raise FileNotFoundError(f"{path} is missing. Supply the pinned sample or use --fetch.")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected input checksum for {path}")


def read_bars(path):
    frame = pd.read_csv(path, names=["time", "open", "high", "low", "close", "volume"])
    frame.index = pd.to_datetime(frame.pop("time"), format="%Y%m%d %H:%M").dt.tz_localize(ZONE)
    prices = ["open", "high", "low", "close"]
    frame[prices] = frame[prices] / 10_000.0
    if (not frame.index.is_unique or not frame.index.is_monotonic_increasing
            or frame.isna().any().any() or (frame <= 0).any().any()
            or (frame[["open", "close"]].max(axis=1) > frame.high).any()
            or (frame[["open", "close"]].min(axis=1) < frame.low).any()):
        raise ValueError(f"Invalid hourly bars in {path}")
    return frame


def regular_slots(directory, first, last):
    """Use the vendor's NY exchange calendar. Exclude after-close prints on half days."""
    entry = json.loads((directory / "market-hours-database.json").read_bytes())["entries"]["Equity-usa-[*]"]
    calendar = pd.bdate_range(first.date(), last.date())
    holidays = pd.to_datetime(entry["holidays"], format="%m/%d/%Y")
    calendar = calendar.difference(holidays)
    key = lambda day: f"{day.month}/{day.day}/{day.year}"
    closes = pd.Series([
        int(entry["earlyCloses"].get(key(day), "16:00:00").split(":")[0])
        for day in calendar
    ], index=calendar)
    if not set(closes.unique()) <= {13, 14, 16}:
        raise ValueError("Unexpected exchange close time")
    slots = [calendar + i * HOUR for i in range(9, 16)]
    full_index = slots[0].append(slots[1:]).sort_values()
    cutoff = closes.reindex(full_index.normalize()).to_numpy()
    return full_index[full_index.hour < cutoff].tz_localize(ZONE)


def make_panel(directory):
    raw = read_bars(directory / "spy.zip")
    slots = regular_slots(directory, raw.index.min(), raw.index.max())
    spy = raw.reindex(slots)
    day = slots.normalize()
    # The 09 label holds the 09:30-10:00 stub. Include it in session aggregates.
    typical = (spy.high + spy.low + spy.close) / 3
    dollar_volume = (typical * spy.volume).groupby(day).cumsum()
    session_vwap_proxy = dollar_volume / spy.volume.groupby(day).cumsum()
    complete_through_bar = spy.close.notna().groupby(day).cummin()
    session_vwap_proxy = session_vwap_proxy.where(complete_through_bar)
    session_open = spy.open.groupby(day).transform("first").where(complete_through_bar)

    intrabar = np.log(spy.close / spy.open)
    daily = np.log(spy.close.groupby(day).last() / spy.open.groupby(day).first())
    valid_session = spy.close.notna().groupby(day).all()
    daily = daily.where(valid_session)
    previous = pd.DataFrame({
        "ctx_prior_day_return": daily.shift(),
        "ctx_prior_5d_intraday_return": daily.rolling(5).sum().shift(),
        "ctx_prior_20d_intraday_vol": daily.rolling(20).std().shift(),
    })

    full = spy.loc[slots.hour >= 10]
    returns = intrabar.loc[full.index]
    sigma = returns.rolling(20).std()
    slot = full.index.hour
    usual_volume = full.volume.groupby(slot).transform(lambda v: v.shift().rolling(20).median())
    rel_volume = full.volume / usual_volume
    log_range = np.log(full.high / full.low)
    features = pd.DataFrame({
        "own_return_1h": returns,
        "own_return_3bars": returns.rolling(3).sum(),
        "own_return_6bars": returns.rolling(6).sum(),
        "own_vol_20bars": sigma,
        "own_high_low": log_range,
        "own_close_location": ((2 * full.close - full.high - full.low)
                               / (full.high - full.low).replace(0, np.nan)).fillna(0.0),
        "own_log_relative_volume": np.log(rel_volume),
        "own_range_per_relative_volume": log_range / rel_volume,
        "own_session_vwap_deviation": np.log(full.close / session_vwap_proxy.reindex(full.index)),
        "own_session_return": np.log(full.close / session_open.reindex(full.index)),
        "ctx_target_hour": slot + 1,
    })
    for name in previous:
        features[name] = previous[name].reindex(full.index.normalize()).to_numpy()

    peers = {}
    for symbol in ("aapl", "bac", "ibm"):
        bars = read_bars(directory / f"{symbol}.zip").reindex(full.index)
        peers[symbol] = np.log(bars.close / bars.open)
    peer_returns = pd.DataFrame(peers)
    features["ctx_peer_mean_return"] = peer_returns.mean(axis=1, skipna=False)
    features["ctx_peer_return_dispersion"] = peer_returns.std(axis=1, skipna=False)
    features["ctx_peer_breadth"] = peer_returns.gt(0).mean(axis=1).where(peer_returns.notna().all(axis=1))

    # Move completed-bar features to the following open, then join on the exact timestamp.
    features["delta"] = 0.5 * sigma
    features["asof"] = features.index + HOUR
    features.index = features["asof"]
    panel = features.join(returns.rename("bar_return"), how="inner")
    panel["target_open_time"] = panel.index
    panel["target_close_time"] = panel.index + HOUR
    history = pd.concat([returns.groupby(slot).shift(i) for i in range(1, 61)], axis=1).reindex(panel.index)
    history_ready = history.notna().all(axis=1)
    down = history.lt(-panel.delta, axis="index").sum(axis=1)
    up = history.gt(panel.delta, axis="index").sum(axis=1)
    panel["hist_down"] = (down + 1) / 63
    panel["hist_keep"] = (60 - up - down + 1) / 63
    panel["hist_up"] = (up + 1) / 63
    panel["y"] = np.select([panel.bar_return < -panel.delta, panel.bar_return > panel.delta], [0, 2], 1)
    panel["symbol"] = "SPY"
    panel["session"] = panel.index.strftime("%Y-%m-%d")
    panel = panel.loc[history_ready].dropna().reset_index(drop=True)
    return panel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=Path("data/market-state/hourly-source"))
    parser.add_argument("--output", type=Path, default=Path("data/market-state/hourly.parquet"))
    parser.add_argument("--last-year", type=int, default=2020, choices=range(2010, 2022),
                        help="last target year (sample ends March 31, 2021)")
    parser.add_argument("--fetch", action="store_true", help="download missing pinned public LEAN files")
    args = parser.parse_args()
    check_sources(args.source_dir, args.fetch)
    panel = make_panel(args.source_dir)
    panel = panel[panel.session.between("2010-01-01", f"{args.last_year}-12-31")]
    if panel.empty:
        raise ValueError("No complete hourly examples")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(args.output, index=False)
    print(f"{args.output}: {len(panel):,} examples from {panel.session.min()} to {panel.session.max()}")


if __name__ == "__main__":
    main()
