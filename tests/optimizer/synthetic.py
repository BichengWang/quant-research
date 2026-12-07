"""Synthetic prices and frozen snapshots for the optimizer tests."""

import random
from datetime import date, timedelta
from pathlib import Path

from quant_research.market import Bar, save_csv
from quant_research.snapshot import freeze


def random_walk(days, seed):
    """Daily bars with gaps between close and open, an adjusted series and quarterly dividends."""
    rng = random.Random(seed)
    price, bars = 50.0, []
    for i, day in enumerate(days):
        opening = price * (1 + rng.gauss(0, 0.01))
        price = max(1.0, opening * (1 + rng.gauss(0, 0.02)))
        dividend = 0.3 if i % 63 == 40 else 0.0
        bars.append(Bar(day, opening, price, price * (1 + i / 5000), dividend))
    return bars


def sessions(count, first=date(2010, 1, 4)):
    """`count` weekdays from `first`."""
    return [first + timedelta(days=i) for i in range(count * 7 // 5 + 7) if i % 7 < 5][:count]


def snapshot(root: Path, markets: dict, days: list) -> Path:
    """Freeze `markets` (symbol -> bars) on a calendar of `days` and return the snapshot path."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "calendar.csv").write_text("day\n" + "\n".join(map(str, days)))
    (root / "roster.csv").write_text("security_id,symbol\n" + "".join(f"{i},{s}\n" for i, s in enumerate(markets)))
    for symbol, bars in markets.items():
        save_csv(root / f"{symbol}.csv", bars)
    return freeze(roster=root / "roster.csv", as_of=days[-1], universe_source="test", price_source="test",
                  data_dir=root, calendar_path=root / "calendar.csv", snapshot_dir=root / "snapshots", end=days[-1])
