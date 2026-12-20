"""Tests use fixtures and aggregate results, with no external API dependency."""
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import unittest

from risk.observations import hourly
from risk.observed import BASE, SHIFT, day_costs, invoice, reference, replay

ROOT = Path(__file__).resolve().parents[1]


class ObservedTests(unittest.TestCase):
    def test_dashboard_snapshot(self):
        html = (ROOT/"history.html").read_text(encoding="utf-8")
        data = html.split('id="evidence">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(data), json.loads((ROOT/"docs/observed.json").read_bytes()))

    def test_energy_conserved_and_payment_charged_once(self):
        hours = [(2000, 1000, 50, 200)]*24
        self.assertEqual(invoice(hours, BASE), (12000, 48, 0))
        self.assertEqual(sum(SHIFT), 0)
        self.assertEqual(sum(v for v in SHIFT if v > 0), 12)
        self.assertEqual(invoice(hours, SHIFT), (12096, 48, 0))
        with self.assertRaises(ValueError):
            invoice(hours, (1,)*24)

    def test_surplus_and_negative_prices(self):
        hours = [(1000, 1100, 10, 50)]*23 + [(1000, 100, -5, 100)]
        self.assertEqual(invoice(hours, BASE), (-45, .9, 0))

    def test_partial_carbon_day_still_has_cost(self):
        hours = [(1800, 0, 40, 100)]*23 + [(2000, 0, 40, None)]
        result = day_costs(("2021-01-01", 2.4, hours))
        self.assertEqual(result["missing_hours"], 1)
        self.assertIsNone(result["delta_t"])
        self.assertEqual(result["delta_eur"], 96)

    def test_nearest_rank_and_exact_tail(self):
        cents = [100*i for i in range(450)]
        self.assertEqual(reference(cents, 400, 60), (367., 369.))
        with self.assertRaises(ValueError):
            reference(cents, 350, 360)

    def test_thirty_day_reporting_gap(self):
        values = [100*(i % 121) for i in range(500)]
        before = reference(values, 422, 360)
        values[393:] = [1_000_000]*107
        self.assertEqual(before, reference(values, 422, 360))
        values[392] = 4_000_000
        self.assertNotEqual(before, reference(values, 422, 360))

    def test_outcome_does_not_change_forecast_or_wind_threshold(self):
        d = date(2019, 11, 1)
        days = [(str(d+timedelta(days=i)), 4., [(2000, 0, 10, 20)] * 24)
                for i in range(430)]
        orig, low = replay(days)
        days[-1] = (days[-1][0], 70., [(2000, 0, 900, 35)]*24)
        revised, low2 = replay(days)
        self.assertEqual(low, low2)
        self.assertEqual(orig[-1]["var360"], revised[-1]["var360"])
        self.assertEqual(orig[-1]["breach360"], 0)
        self.assertEqual(revised[-1]["breach360"], 1)

    def test_only_complete_stamps_in_correct_zone(self):
        item = dict(HourUTC="2021-01-02T02:00:00", PriceArea="DK1", SpotPriceEUR=-5)
        for inp in [[item, item], [dict(item, PriceArea="DK2")],
                    [dict(item, SpotPriceEUR="inf")], [dict(item, HourUTC="2021-01-02T02:15:00")]]:
            with self.assertRaises(ValueError):
                hourly("Elspotprices", inp)
        with self.assertRaises(ValueError):
            hourly("DeclarationGridEmission",
                   [dict(item, FuelAllocationMethod="125%", Version="Preliminary", CO2PerkWh=40)])

    def test_monthly_reconciliation(self):
        data = json.loads((ROOT/"docs/observed.json").read_text())
        with (ROOT/"docs/months.csv").open() as f:
            months = list(csv.DictReader(f))
        self.assertEqual(len(months), 48)
        self.assertEqual(months, [{k: str(v) for k, v in m.items()} for m in data["months"]])
        self.assertEqual(sum(data["missing_co2"].values()), 48)
        self.assertEqual(data["all"]["days"], 1461)
        self.assertEqual(data["all"]["co2_days"], 1459)
        for group in (data["years"], data["months"], [data["low"], data["other"]]):
            for k in ("days", "co2_days", "negative_hours", "both_days", "cheaper_days",
                      "lower_carbon_days", "breaches360", "breaches60"):
                self.assertEqual(sum(g[k] for g in group), data["all"][k])
            for k, n in [("mean_delta_eur", "days"), ("mean_delta_t", "co2_days"),
                         ("mean_loss60", "days"), ("mean_loss360", "days")]:
                avg = sum(g[k]*g[n] for g in group) / data["all"][n]
                self.assertAlmostEqual(avg, data["all"][k], places=4)


if __name__ == "__main__":
    unittest.main()
