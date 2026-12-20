from pathlib import Path
import unittest

from risk.engine import Settings, simulate
from risk.inputs import FLEX, check_flex, load
from risk.transition import Carbon, compare, experiment

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load(EXAMPLES / "day.csv")
        cls.flex = load(EXAMPLES / "flex.csv", FLEX)
        cls.baseline = experiment(cls.rows, Settings(paths=100), "synthetic", cls.flex, Carbon())
        cls.shifted = cls.baseline["transition"]["shifted"]

    def test_schedule_guards(self):
        self.assertEqual(check_flex(self.rows, self.flex), 12)
        for h, field, value in [(12, "shift_mw", 3), (20, "consented_mw", 3),
                                (18, "protected_mw", 58), (12, "timestamp", "different day")]:
            plan = [dict(x) for x in self.flex]
            plan[h][field] = value
            with self.subTest(h=h, field=field), self.assertRaises(ValueError):
                check_flex(self.rows, plan)

    def test_shift_conserves_load_at_constant_prices(self):
        for k, base in self.baseline["cases"].items():
            shifted = self.shifted["cases"][k]
            for a, b in zip(base["hours"], shifted["hours"]):
                self.assertAlmostEqual(b["load"] - a["load"], b["shift_mw"])
                self.assertEqual(a["spot"], b["spot"])
            self.assertAlmostEqual(sum(h["tco2e"] for h in shifted["hours"]),
                                   shifted["carbon"]["mean"], delta=0.0013)

    def test_no_carbon_credit_for_financial_protection(self):
        a = simulate(self.rows, "joint", Settings(paths=40), self.flex)
        b = simulate(self.rows, "joint", Settings(paths=40, strike=50, premium=900), self.flex)
        self.assertEqual(a["carbon"], b["carbon"])
        self.assertNotEqual(a["grid"][10]["mean"], b["grid"][10]["mean"])

    def test_cash_and_carbon_costs_are_separate(self):
        tr = self.baseline["transition"]
        self.assertEqual(tr["payout"], 960)
        arms = {"original": self.baseline, "shifted": self.shifted}
        result = compare(arms, Carbon(shadow=0, budget=999))
        for r in result["plans"].values():
            self.assertEqual(r["internal_total"], r["base_mean"])
            self.assertEqual(r["shadow_cost"], 0)
        self.assertEqual(compare(arms, Carbon(budget=1))["status"], "ESCALATE")

    def test_known_carbon_transfer_and_payout_once(self):
        a = simulate(self.rows, "joint", Settings(paths=40), self.flex, shift=True)
        b = simulate(self.rows, "joint", Settings(paths=40), self.flex, shift=True, payout=960)
        self.assertAlmostEqual(b["grid"][0]["mean"] - a["grid"][0]["mean"], 960)
        self.assertEqual(b["carbon"], a["carbon"])
        # With no local generation and sufficient demand, the shift changes the grid
        # purchase one-for-one. All paths must reproduce the same 4.96 tCO2e delta.
        cfg = Settings(paths=40, wind=0, solar=0)
        a = simulate(self.rows, "base", cfg, self.flex)
        b = simulate(self.rows, "base", cfg, self.flex, shift=True)
        self.assertAlmostEqual(a["carbon"]["mean"] - b["carbon"]["mean"], 4.96)
        self.assertAlmostEqual(a["carbon"]["p95"] - b["carbon"]["p95"], 4.96)

    def test_reject_negative_or_nan_carbon_parameters(self):
        for bad in [-1, float("nan")]:
            with self.assertRaises(ValueError):
                Carbon(budget=bad)
