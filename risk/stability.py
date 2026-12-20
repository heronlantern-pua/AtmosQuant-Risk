"""Compare both schedules on the same five random streams at two sample sizes."""
import csv
from itertools import product
from pathlib import Path
import sys

from .engine import Settings
from .inputs import FLEX, load
from .transition import Carbon, experiment

SEEDS = tuple(range(1729, 1734))
PATHS = (1000, 10000)
CAPS = (20, 21, 22)


def observations(result):
    """One row per schedule. A cap can pass both limits without being cheapest."""
    config = result["settings"]
    tr = result["transition"]
    for arm, data in (("original", result), ("shifted", tr["shifted"])):
        choice = tr["decision"]["plans"][arm]
        frontier = {x["mw"]: x["worst_es95"] for x in data["policy"]["frontier"]}
        carbon = choice["worst_carbon_p95"]
        yield {
            "paths": config["paths"], "seed": config["seed"], "plan": arm,
            "cost_candidate_mw": choice["mw"], "carbon_p95": carbon,
            "eligible": choice["eligible"],
            **{f"worst_es95_at_{q}": frontier[q] for q in CAPS},
            "tail_observations": config["paths"] // 20,
            "carbon_room_t": round(tr["settings"]["budget"] - carbon, 4),
            **{f"passes_at_{q}": choice["carbon_pass"] and frontier[q] <= config["limit"]
               for q in CAPS},
        }


def checks(rows, plan, sizes=PATHS, seeds=SEEDS):
    for n, seed in product(sizes, seeds):
        cfg = Settings(paths=n, seed=seed)
        yield from observations(experiment(rows, cfg, "synthetic", plan, Carbon()))


def main():
    folder = Path(__file__).resolve().parents[1] / "examples"
    runs = checks(load(folder / "day.csv"), load(folder / "flex.csv", FLEX))
    first = next(runs)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(first), lineterminator="\n")
    writer.writeheader()
    writer.writerow(first)
    writer.writerows(runs)


if __name__ == "__main__":
    main()
