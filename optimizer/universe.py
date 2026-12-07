"""The frozen roster and the train/holdout split that every search in this package shares."""

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from quant_research.snapshot import Calendar, checked_bytes


@dataclass(frozen=True)
class Split:
    train_end: date = date(2018, 12, 31)
    holdout_start: date = date(2019, 1, 2)
    min_sessions: int = 252  # a name needs this many sessions in a window to count there

    def __post_init__(self):
        if self.train_end >= self.holdout_start:
            raise ValueError("the holdout must start after training ends")


@dataclass
class Universe:
    """Roster members with usable prices in a checksummed snapshot."""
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
