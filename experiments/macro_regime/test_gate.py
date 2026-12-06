"""Offline tests for gate update semantics and exit-code logic (no network)."""

import os
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from experiments.macro_regime import gate, store


def series(rows):
    dates = pd.to_datetime([row[0] for row in rows])
    return pd.DataFrame({"date": dates, "value": [row[1] for row in rows], "available": dates})


def prices(rows):
    dates = pd.to_datetime([row[0] for row in rows])
    return pd.DataFrame({
        "date": dates,
        "open": [row[1] for row in rows], "high": [row[1] for row in rows],
        "low": [row[1] for row in rows], "close": [row[1] for row in rows],
        "adj_close": [row[2] for row in rows], "volume": 1000,
    })


class FakeSource:
    kind = "series"
    frequency = "daily"
    required = False
    max_staleness = 5
    note = ""

    def __init__(self, name, fetch):
        self.id = name
        self._fetch = fetch
        self.calls = []

    def fetch(self, since=None):
        self.calls.append(since)
        return self._fetch(since)


class FakePriceSource(FakeSource):
    kind = "prices"


class GateUpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("MACRO_REGIME_DATA")
        os.environ["MACRO_REGIME_DATA"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("MACRO_REGIME_DATA", None)
        else:
            os.environ["MACRO_REGIME_DATA"] = self.old
        self.tmp.cleanup()

    def test_overlap_appends_only_new_rows(self):
        store.append_series("S", series([("2020-01-01", 1.0), ("2020-01-02", 2.0)]))
        source = FakeSource("S", lambda since: series([("2020-01-02", 2.0), ("2020-01-03", 3.0)]))

        result = gate.update_one(source)

        self.assertEqual((result["added"], result["revised"]), (1, 0))
        self.assertEqual(len(store.read_series("S")), 3)
        self.assertIsNotNone(source.calls[0])  # refetched from last - overlap

    def test_revision_is_logged_not_overwritten(self):
        store.append_series("S", series([("2020-01-01", 1.0), ("2020-01-02", 2.0)]))
        source = FakeSource("S", lambda since: series([("2020-01-02", 9.0)]))

        result = gate.update_one(source)

        self.assertEqual((result["added"], result["revised"]), (0, 1))
        cached = store.read_series("S").set_index("date").value
        self.assertEqual(cached[pd.Timestamp("2020-01-02")], 2.0)
        revisions = pd.read_csv(Path(self.tmp.name) / "revisions.csv")
        self.assertEqual(len(revisions), 1)
        self.assertEqual(revisions.new_value.iloc[0], 9.0)

    def test_adjustment_change_triggers_full_replace(self):
        store.write_prices("SPY", prices([("2020-01-01", 10, 10.0), ("2020-01-02", 10, 10.0)]))
        changed = prices([("2020-01-02", 10, 11.0), ("2020-01-03", 10, 10.0)])
        full = prices([("2020-01-01", 10, 10.0), ("2020-01-02", 10, 11.0), ("2020-01-03", 10, 10.0)])
        source = FakePriceSource("SPY", lambda since: full if since is None else changed)

        result = gate.update_one(source)

        self.assertTrue(result["replaced"])
        self.assertEqual(source.calls[1], None)
        cached = store.read_prices("SPY")
        self.assertEqual(len(cached), 3)
        self.assertAlmostEqual(cached.set_index("date").adj_close[pd.Timestamp("2020-01-02")], 11.0)

    def test_exit_code_required_vs_optional(self):
        ok = {"required": True, "status": "ok"}
        self.assertEqual(gate.exit_code([ok, {"required": False, "status": "down"}]), 0)
        self.assertEqual(gate.exit_code([ok, {"required": False, "status": "unavailable"}]), 0)
        self.assertEqual(gate.exit_code([{"required": True, "status": "stale"}]), 1)
        self.assertEqual(gate.exit_code([{"required": True, "status": "unavailable"}]), 1)


if __name__ == "__main__":
    unittest.main()
