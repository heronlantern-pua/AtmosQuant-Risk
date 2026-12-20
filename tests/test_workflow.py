import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from risk.inputs import FMT, FORECAST, SCHEDULE, load, validate
from risk.replay import score
from risk.weather import merge

ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "examples/day.csv"
METER = ROOT / "examples/meter.csv"


class DataTests(unittest.TestCase):
    def setUp(self):
        self.rows = load(DAY)

    def test_reject_missing_repeated_and_cross_day_hours(self):
        for broken in (self.rows[:-1], [self.rows[0]] * 24, self.rows[::-1],
                       self.rows[1:] + [self.rows[0]]):
            with self.assertRaises(ValueError):
                validate(broken, FORECAST)

    def test_reject_nonfinite_bad_units_and_missing(self):
        for value in [float("inf"), None, -1, "NaN", 9999]:
            self.rows[4]["wind_ms"] = value
            with self.assertRaises(ValueError):
                validate(self.rows, FORECAST)

    def test_strict_csv(self):
        with TemporaryDirectory() as d:
            bad = Path(d) / "bad.csv"
            for s in (DAY.read_text().replace("wind_ms", "wind_kph"), DAY.read_text().replace(",28.4,", ",")):
                bad.write_text(s)
                with self.assertRaises(ValueError):
                    load(bad)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 7, 15)
        self.schedule = validate(load(DAY), SCHEDULE)
        self.payload = dict(utc_offset_seconds=28800,
                            hourly_units=dict(temperature_2m="°C", wind_speed_80m="m/s",
                                              shortwave_radiation="W/m²"),
                            hourly=dict(time=[(start + timedelta(hours=h)).strftime(FMT) for h in range(25)],
                                        temperature_2m=list(range(25)), wind_speed_80m=[4] * 25,
                                        shortwave_radiation=list(range(25))))

    def test_next_boundary_for_radiation(self):
        forecast = merge(self.schedule, self.payload)
        self.assertEqual(forecast[0]["temp_c"], 0)
        self.assertEqual(forecast[0]["ghi_wm2"], 1)
        self.assertEqual(forecast[-1]["ghi_wm2"], 24)
        self.assertEqual(forecast[-1]["firm_mw"], self.schedule[-1]["firm_mw"])

    def test_bad_units(self):
        self.payload["hourly_units"]["wind_speed_80m"] = "km/h"
        with self.assertRaises(ValueError):
            merge(self.schedule, self.payload)

    def test_missing_next_midnight(self):
        for v in self.payload["hourly"].values():
            v.pop()
        with self.assertRaises(ValueError):
            merge(self.schedule, self.payload)

    def test_offset_and_nulls(self):
        for offset in (0, 28800):
            self.payload["utc_offset_seconds"] = offset
            self.payload["hourly"]["temperature_2m"][4] = None
            with self.assertRaises(ValueError):
                merge(self.schedule, self.payload)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "packet"

    def call(self, *args):
        return subprocess.run([sys.executable, "-m", "risk", "--out", self.out, *args],
                              cwd=ROOT, capture_output=True, text=True, check=False)

    def test_escalation_exports_without_pretending_to_pass(self):
        proc = self.call("--paths", "40", "--limit", "1000", "--check", "--meter", METER)
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "ESCALATE")
        report = json.loads((self.out / "risk.json").read_text())
        self.assertIsNone(report["policy"]["candidate"])
        self.assertEqual(len(report["replay"]), 1)
        for name, n in [("frontier", 25), ("grid", 125), ("hours", 120), ("replay", 1)]:
            with (self.out / (name + ".csv")).open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), n)

    def test_no_overwrite_or_partial_packet(self):
        self.assertEqual(self.call("--paths", "39").returncode, 2)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.call("--paths", "20").returncode, 0)
        self.assertEqual(self.call("--paths", "40").returncode, 2)
        self.assertEqual(json.loads((self.out / "risk.json").read_text())["settings"]["paths"], 20)

    def test_replay_after_freeze(self):
        self.assertEqual(self.call("--paths", "40").returncode, 0)
        packet = self.out / "risk.json"
        before = packet.read_bytes()
        check = score(packet, DAY, METER)
        self.assertEqual(check["replay"][0]["realized_cny"], 190743.8)
        self.assertEqual(packet.read_bytes(), before)
        with self.assertRaises(ValueError):
            score(packet, METER, METER)

    def test_dashboard_reproduction(self):
        p = self.call("--meter", METER)
        self.assertEqual(p.returncode, 0, p.stderr)
        index = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("__RISK_DATA__", index)
        self.assertEqual(index, (ROOT / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(p.stdout)["source"], "synthetic")


if __name__ == "__main__":
    unittest.main()
