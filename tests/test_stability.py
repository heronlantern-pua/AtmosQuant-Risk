import csv
from pathlib import Path
import unittest

from risk.inputs import FLEX, load
from risk.stability import CAPS, PATHS, SEEDS, checks

ROOT = Path(__file__).resolve().parents[1]


class StabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / 'docs/stability.csv').open(encoding='utf8') as f:
            cls.rows = list(csv.DictReader(f))

    def test_table_has_paired_runs(self):
        keys = [(int(r['paths']), int(r['seed']), r['plan']) for r in self.rows]
        self.assertEqual(keys, [(n, seed, plan) for n in PATHS for seed in SEEDS
                                for plan in ('original', 'shifted')])
        for r in self.rows:
            self.assertEqual(int(r['paths']) // 20, int(r['tail_observations']))
            self.assertAlmostEqual(230 - float(r['carbon_p95']), float(r['carbon_room_t']))
            for q in CAPS:
                ok = float(r[f'worst_es95_at_{q}']) <= 300000 and float(r['carbon_p95']) <= 230
                self.assertEqual(r[f'passes_at_{q}'], str(ok))

    def test_pass_counts_differ_from_the_number_of_selections(self):
        for size, expected in [(1000, [1, 1, 5]), (10000, [0, 4, 5])]:
            rows = [r for r in self.rows if int(r['paths']) == size and r['plan'] == 'shifted']
            self.assertEqual([sum(r[f'passes_at_{q}']=='True' for r in rows) for q in CAPS], expected)
            # A feasible but more expensive capacity need not be selected.
            count = sum(r['cost_candidate_mw']=='22' for r in rows)
            self.assertLess(count, expected[-1])

    def test_reproduce_first_pair_from_source(self):
        ex = ROOT / 'examples'
        rows = checks(load(ex/'day.csv'), load(ex/'flex.csv', FLEX), sizes=(1000,), seeds=(1729,))
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in rows], self.rows[:2])
