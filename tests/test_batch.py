import csv
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from strategy_backtesting.batch import replay
from strategy_backtesting.engine import Execution
from strategy_backtesting.market import Bar, save_csv
from strategy_backtesting.snapshot import freeze, read_roster
from strategy_backtesting.td9 import Sizing


def by_symbol(path):
    with path.open(newline="") as file:
        return {row["symbol"]: row for row in csv.DictReader(file)}


class BatchTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        first = date(2025, 1, 6)
        self.days = [first + timedelta(days=i) for i in range(7 * 18) if i % 7 < 5]
        self.calendar = self.root / "calendar.csv"
        self.calendar.write_text("day\n" + "\n".join(map(str, self.days)))
        self.roster = self.root / "roster.csv"
        self.roster.write_text("security_id,symbol,price_symbol\n1,CL.A,CL-A\n2,CL.B,CL-B\n"
                               "3,GAPPED,\n4,BAD,\n5,MISSING,\n6,NEW,\n7,STALE,\n8,OFF,\n9,SHORT,\n")
        self.end = self.days[-3]
        bars = [Bar(day, 100-i, 100-i, 100-i) for i, day in enumerate(self.days)]
        save_csv(self.root / "CL-A.csv", bars)
        save_csv(self.root / "CL-B.csv", [Bar(day, 50, 50, 50) for day in self.days])
        save_csv(self.root / "GAPPED.csv", bars[:12] + bars[13:])
        save_csv(self.root / "NEW.csv", bars[21:])
        save_csv(self.root / "STALE.csv", bars[:-5])
        save_csv(self.root / "SHORT.csv", bars[-8:])
        save_csv(self.root / "OFF.csv", [Bar(self.days[0] - timedelta(days=1), 80, 80, 80), *bars])
        (self.root / "BAD.csv").write_text("day,open,close,adjusted_close\n2025-01-06,10,10\n")

    def freeze(self):
        return freeze(roster=self.roster, as_of=self.end, universe_source="Test index", price_source="Test prices",
                      data_dir=self.root, calendar_path=self.calendar, snapshot_dir=self.root / "snapshots",
                      end=self.end)

    def run_batch(self, snapshot, name, period="daily", gaps=False):
        output = self.root / name
        replay(snapshot, output, period, Sizing(), Execution(), gaps)
        return output

    def test_report_retains_every_security_and_uses_its_own_dates(self):
        snapshot = self.freeze()
        self.assertEqual(snapshot, self.freeze())
        output = self.run_batch(snapshot, "report")
        rows = by_symbol(output / "metrics.csv")
        self.assertEqual(len(rows), 9)
        self.assertEqual(rows["CL.A"]["price_symbol"], "CL-A")
        self.assertEqual(rows["CL.A"]["last_day"], str(self.end))
        self.assertEqual(rows["CL.B"]["outcome"], "no_trades")
        self.assertEqual(rows["CL.B"]["sharpe"], "")
        self.assertEqual(rows["NEW"]["first_day"], str(self.days[21]))
        self.assertEqual(rows["STALE"]["trailing_sessions"], "3")
        for symbol, status in {"MISSING": "missing_price", "BAD": "invalid_price", "GAPPED": "gapped",
                               "OFF": "off_calendar", "SHORT": "ready"}.items():
            with self.subTest(symbol=symbol):
                self.assertEqual(rows[symbol]["input_status"], status)
                self.assertEqual(rows[symbol]["outcome"], "unscored")
                self.assertEqual(rows[symbol]["total_return"], "")

        # Replay reads the frozen input even after originals change or disappear.
        (self.root / "CL-A.csv").unlink()
        again = self.run_batch(snapshot, "again")
        for path in output.iterdir():
            self.assertEqual(path.read_bytes(), (again / path.name).read_bytes())

    def test_gap_does_not_defer_an_order_or_count_as_two_daily_observations(self):
        output = self.run_batch(self.freeze(), "gaps", gaps=True)
        with (output / "fills.csv").open(newline="") as file:
            fills = {row["symbol"]: row["day"] for row in csv.DictReader(file)}
        self.assertEqual(fills["CL.A"], str(self.days[13]))
        self.assertEqual(fills["GAPPED"], str(self.days[26]))
        rows = by_symbol(output / "metrics.csv")
        self.assertEqual(rows["GAPPED"]["missing_sessions"], "1")
        self.assertEqual(int(rows["CL.A"]["sessions"]) - int(rows["GAPPED"]["sessions"]), 1)
        self.assertNotEqual(rows["GAPPED"]["sharpe"], "")

    def test_weekly_skips_a_partial_first_week_and_uses_next_open(self):
        output = self.run_batch(self.freeze(), "weeks", "weekly", gaps=True)
        with (output / "fills.csv").open(newline="") as file:
            fills = {row["symbol"]: row["day"] for row in csv.DictReader(file)}
        self.assertEqual(fills["CL.A"], str(self.days[65]))
        self.assertEqual(fills["GAPPED"], str(self.days[80]))
        self.assertNotIn("NEW", fills)

    def test_duplicate_price_alias_rejected(self):
        with self.roster.open("a") as file:
            file.write("10,OTHER,CL-A\n")
        with self.assertRaisesRegex(ValueError, "duplicate roster price_symbol"):
            read_roster(self.roster)

    def test_mutated_snapshot_fails_without_publishing_a_report(self):
        snapshot = self.freeze()
        member = next(m for m in (snapshot / "prices").iterdir())
        member.write_text("changed data")
        with self.assertRaisesRegex(ValueError, "snapshot checksum mismatch"):
            self.run_batch(snapshot, "failed")
        self.assertFalse((self.root / "failed").exists())
