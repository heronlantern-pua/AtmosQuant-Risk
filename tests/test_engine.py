import unittest
from pathlib import Path

from risk.engine import (Settings, balance, hourly_cost, policy, reconcile, risk_stats,
                         run, simulate, wind_fraction)
from risk.inputs import METER, load

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class PhysicsTests(unittest.TestCase):
    def test_turbine_curve(self):
        self.assertEqual([wind_fraction(v) for v in (0, 3, 12, 24.99, 25)], [0, 0, 1, 1, 0])
        self.assertLess(wind_fraction(6), wind_fraction(8))

    def test_no_surplus_sales(self):
        row = {"base_mw": 1, "firm_mw": 10}
        self.assertEqual(balance(row, 26, 12, 1000, Settings()), (1, 24, 17.928, 0))
        self.assertEqual(balance(row, 36, 1, 0, Settings()), (16, 0, 0, 6))

    def test_cap_limits_volume_and_charges_unused_capacity(self):
        cfg = Settings(strike=500, premium=25)
        self.assertEqual(hourly_cost(9, 800, 4, cfg), 5 * 800 + 4 * 500 + 100)
        self.assertEqual(hourly_cost(3, 800, 4, cfg), 3 * 500 + 100)
        self.assertEqual(hourly_cost(3, 400, 4, cfg), 3 * 400 + 100)
        self.assertEqual(hourly_cost(0, 900, 4, cfg), 100)
        self.assertEqual(hourly_cost(9, 800, 0, cfg), 7200)

    def test_reject_invalid_config(self):
        for kwargs in ({"paths": 21}, {"premium": -0.1}, {"slope": float("nan")},
                       {"limit": 0}, {"limit": 0.001}, {"wind": float("inf")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Settings(**kwargs)

    def test_nearest_rank_and_ties(self):
        self.assertEqual(risk_stats(list(range(100, 2100, 100)), 19),
                         dict(mean=10.5, var95=19, es95=20, over=1))
        self.assertEqual(risk_stats([200] * 39 + [600], 2),
                         dict(mean=2.1, var95=2, es95=4, over=1))

    def test_non_monotone_grid_and_tie_break(self):
        cases = {"base": {"grid": [dict(mw=i, mean=m, es95=7) for i, m in enumerate([3, 5, 5, 4])]},
                 "stress": {"grid": [dict(es95=v) for v in (13, 9, 10, 16)]}}
        plan = policy(cases, 10)
        self.assertEqual(plan["feasible_count"], 2)
        self.assertEqual(plan["candidate"]["mw"], 1)
        self.assertIsNone(policy(cases, 8)["candidate"])


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load(EXAMPLES / "day.csv")
        cls.meter = load(EXAMPLES / "meter.csv", METER)
        cls.result = run(cls.rows, Settings())

    def test_quoted_example(self):
        p = self.result["policy"]
        self.assertEqual((p["status"], p["feasible_count"], p["candidate"]["mw"]), ("REVIEW", 5, 20))
        c = self.result["cases"]["joint"]["grid"]
        self.assertEqual((c[0]["over"], c[20]["over"]), (469, 17))
        self.assertAlmostEqual(c[20]["es95"], 298111.66, places=2)
        self.assertGreater(c[19]["es95"], 300000)

    def test_order_and_cardinality(self):
        self.assertEqual(len(self.result["cases"]), 5)
        for case in self.result["cases"].values():
            self.assertEqual((len(case["grid"]), len(case["hours"])), (25, 24))
            for v in case["grid"]:
                self.assertGreaterEqual(v["es95"], v["var95"])
            for h in case["hours"]:
                self.assertTrue(0 <= h["p10"] <= h["p90"])

    def test_common_random_numbers_without_weather_exposure(self):
        cfg = Settings(paths=40, cooling=0, solar=0, wind=0)
        self.assertEqual(simulate(self.rows, "base", cfg), simulate(self.rows, "joint", cfg))

    def test_price_cap_does_not_change_physical_balance(self):
        free = simulate(self.rows, "joint", Settings(paths=20, premium=0))
        paid = simulate(self.rows, "joint", Settings(paths=20, premium=15))
        self.assertEqual(free["hours"], paid["hours"])
        self.assertAlmostEqual(paid["grid"][7]["mean"] - free["grid"][7]["mean"], 7 * 24 * 15)

    def test_settlement_and_dates(self):
        records = reconcile(self.rows, self.meter, self.result)
        self.assertEqual([r["realized_cny"] for r in records], [190743.8, 162493.8])
        self.assertTrue(all(r["above_var"] and not r["over_budget"] for r in records))
        with self.assertRaises(ValueError):
            reconcile(self.rows, self.meter[::-1], self.result)


if __name__ == "__main__":
    unittest.main()
