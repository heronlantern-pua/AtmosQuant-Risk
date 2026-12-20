"""Offline reserve and schedule checks, including the private daily audit path."""
import csv
import json
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from risk import coverage, exceptions, observed


def fixture(folder):
    records = []
    day = date(2019, 11, 1)
    while day < date(2022, 3, 1):
        i = day.toordinal()
        hours = [(2100, 600, (i % 17) * 3 + h, 190 + h) for h in range(24)]
        if day == date(2022, 1, 1):
            hours[4] = (*hours[4][:3], None)
        records.append((str(day), i % 11, hours))
        day += timedelta(days=1)
    report, rows = observed.describe(records, {})
    observed.write_csv(folder / "months.csv", report["months"])
    observed.write_csv(folder / "daily.csv", rows)
    (folder / "observed.json").write_text(json.dumps(report))
    return rows


class CoverageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.out = self.folder / "output"

    def test_offline_review_and_denominators(self):
        coverage.build(coverage.DOCS, self.out)
        text = (coverage.DOCS / "COVERAGE.md").read_bytes()
        self.assertEqual((self.out / "COVERAGE.md").read_bytes(), text)
        self.assertFalse((self.out / "episodes.csv").exists())
        with closing(sqlite3.connect(self.out / "coverage.sqlite")) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            counts = db.execute("SELECT SUM(days), SUM(co2_days), SUM(both_days) FROM annual_shift")
            self.assertEqual(counts.fetchone(), (1461, 1459, 611))
            risks = db.execute("""
                SELECT lookback, SUM(breaches), SUM(days) FROM annual_risk
                GROUP BY lookback ORDER BY lookback
            """)
            self.assertEqual(risks.fetchall(), [(60, 190, 1461), (360, 193, 1461)])

    def test_annual_weighting_matches_direct_daily_averages(self):
        coverage.build(coverage.DOCS, self.out)
        report = json.loads((coverage.DOCS / "observed.json").read_text())
        with (self.out / "annual_shift.csv").open() as f:
            for row, year in zip(csv.DictReader(f), report["years"], strict=True):
                self.assertEqual(row["year"], year["period"])
                self.assertAlmostEqual(float(row["eur_per_day"]), year["mean_delta_eur"], delta=.000011)
                self.assertAlmostEqual(float(row["tonnes_per_complete_day"]), year["mean_delta_t"],
                                       delta=.000011)

    def test_sequence_crosses_year_and_stops_at_exact_limit(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(coverage.SCHEMA.read_text())
            for i, cost in enumerate((101, 102, 100, 103)):
                day = date(2023, 12, 31) + timedelta(days=i)
                db.execute("INSERT INTO delivery VALUES (?,?,?,?,?,?)",
                           (str(day), str(day - timedelta(days=30)), 1, cost, -25, None if i == 0 else -1))
                for n, var in ((60, 100), (360, 103)):
                    db.execute("INSERT INTO limit_test VALUES (?,?,?,110)", (str(day), n, var))
            episodes = db.execute("SELECT * FROM breach_runs ORDER BY start_day").fetchall()
            self.assertEqual(episodes, [(60, "2023-12-31", "2024-01-01", 2, 2, 3.0),
                                        (60, "2024-01-03", "2024-01-03", 1, 1, 3.0)])
            self.assertEqual(sum(r[2] for r in exceptions.persistence(db)), 6)
            outcomes = db.execute("SELECT outcome,COUNT(*) FROM daily_shift GROUP BY outcome ORDER BY outcome")
            self.assertEqual(outcomes.fetchall(), [("both lower", 3), ("missing carbon", 1)])

    def test_recompute_only_available_history(self):
        rows = fixture(self.folder)
        coverage.build(self.folder, self.out, self.folder / "daily.csv")
        counts = json.loads((self.out / "inputs.json").read_text())["fully_recomputed_windows"]
        self.assertEqual(counts, {"60": len(rows)-89, "360": len(rows)-389})
        with (self.out / "outcomes.csv").open() as f:
            days = [r for r in csv.DictReader(f) if r["outcome"] == "missing carbon"]
            self.assertEqual([r["days"] for r in days], ["1"])
            self.assertEqual(days[0]["mean_delta_t"], "")

    def test_tampered_daily_records_leave_no_partial_result(self):
        original = fixture(self.folder)
        for index, key, bad in ((0, "reserve_asof", "2021-01-01"), (3, "delta_eur", 15),
                                (4, "day", original[3]["day"]), (365, "delta_t", 0),
                                (7, "wind_ms", "NaN"), (8, "loss360", -5)):
            with self.subTest(field=key):
                rows = original.copy()
                rows[index] = {**original[index], key: bad}
                observed.write_csv(self.folder / "daily.csv", rows)
                with self.assertRaises(ValueError):
                    coverage.build(self.folder, self.out, self.folder / "daily.csv")
                self.assertFalse(self.out.exists())

    def test_future_bills_cannot_change_reserve(self):
        past = [100 * i for i in range(89)]
        row = {"day": "2024-07-01", "var60": 56, "es60": 58}
        self.assertTrue(exceptions.verify_window(row, past, 60))
        past[60:] = [10**8] * 29
        self.assertTrue(exceptions.verify_window(row, past, 60))
        past[59] += 100
        with self.assertRaises(ValueError):
            exceptions.verify_window(row, past, 60)

    def test_malformed_month_and_overwrite_rejected(self):
        fixture(self.folder)
        panel = self.folder / "months.csv"
        text = panel.read_text()
        panel.write_text(text.replace("2021-02", "2021-01"))
        with self.assertRaises(ValueError):
            coverage.build(self.folder, self.out)
        self.assertFalse(self.out.exists())
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            coverage.build(coverage.DOCS, self.out)


if __name__ == "__main__":
    unittest.main()
