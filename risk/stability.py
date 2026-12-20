"""Repeat the bundled research design to measure sensitivity to Monte Carlo noise."""
import csv
from pathlib import Path
import sys

from .engine import Settings
from .inputs import FLEX, load
from .transition import Carbon, experiment


def checks(rows, plan):
    for n, seed in [(1000, i) for i in range(1729, 1734)] + [(10000, 1729)]:
        result = experiment(rows, Settings(paths=n, seed=seed), "synthetic", plan, Carbon())
        tr = result["transition"]
        for arm, data in (("original", result), ("shifted", tr["shifted"])):
            choice = tr["decision"]["plans"][arm]
            frontier = data["policy"]["frontier"]
            yield {"paths": n, "seed": seed, "plan": arm, "cost_candidate_mw": choice["mw"],
                   "carbon_p95": choice["worst_carbon_p95"], "eligible": choice["eligible"],
                   **{f"worst_es95_at_{q}": frontier[q]["worst_es95"] for q in (20, 21, 22)}}


def main():
    folder = Path(__file__).resolve().parents[1] / "examples"
    runs = list(checks(load(folder / "day.csv"), load(folder / "flex.csv", FLEX)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(runs[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(runs)


if __name__ == "__main__":
    main()
