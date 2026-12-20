"""One delivery day, common random numbers, five conditional distributions."""
from bisect import bisect_right
from dataclasses import asdict, dataclass
from math import isfinite, sqrt
from random import Random
from statistics import fmean

from . import __version__

# Celsius increment, wind multiplier, radiation multiplier.
SCENARIOS = {
    "base": (0, 1, 1),
    "heat": (3, 1, 1),
    "calm": (0, 0.55, 1),
    "cloud": (0, 1, 0.35),
    "joint": (3, 0.55, 0.35),
}
MAX_MW = 24


@dataclass(frozen=True)
class Settings:
    paths: int = 1000
    seed: int = 1729
    limit: float = 300000.0
    strike: float = 560.0
    premium: float = 27.0
    wind: float = 24.0
    solar: float = 18.0
    cooling: float = 1.5
    slope: float = 16.0

    def __post_init__(self):
        if not 20 <= self.paths <= 10000 or self.paths % 20:
            raise ValueError("Paths must be a multiple of 20 in [20, 10000]")
        for field, value in asdict(self).items():
            if field in ("paths", "seed"):
                continue
            maximum = 1e11 if field == "limit" else 10000
            if not isfinite(value) or not 0 <= value <= maximum:
                raise ValueError(f"Invalid {field} (0 to {maximum})")
        if self.limit <= 0 or self.limit != round(self.limit, 2):
            raise ValueError("Limit must be positive, in CNY, with at most 2 decimals")


def wind_fraction(speed):
    if speed < 3 or speed >= 25:
        return 0.0
    return min(1.0, (speed ** 3 - 27) / (12 ** 3 - 27))


def balance(row, t, w, g, cfg):
    load = row["base_mw"] + cfg.cooling * max(t - 26, 0)
    wind = cfg.wind * wind_fraction(w)
    solar = cfg.solar * min(1.0, max(0, g / 1000 * (1 - 0.004 * max(t - 25, 0))))
    return load, wind, solar, max(0.0, load - row["firm_mw"] - wind - solar)


def hourly_cost(gap, spot, q, cfg):
    """Hourly expense, including the fixed fee even on unused volume."""
    return gap * spot - min(gap, q) * max(spot - cfg.strike, 0) + q * cfg.premium


def ar_errors(rng, hours=24):
    """Stationary unit-variance AR(1) drivers for temperature, wind, GHI and price."""
    rho = 0.82
    state = [rng.gauss(0, 1) for _ in range(4)]
    yield state
    for _ in range(hours - 1):
        state = [rho * x + sqrt(1 - rho * rho) * rng.gauss(0, 1) for x in state]
        yield state


def risk_stats(cents, limit):
    """Nearest-rank upper VaR and mean of the worst 5%, with ties by count."""
    values = sorted(cents)
    n = len(values)
    if not n or n % 20:
        raise ValueError("Need a positive multiple of 20 paths")
    k = n // 20
    return {
        "mean": round(fmean(values) / 100, 2),
        "var95": values[n - k - 1] / 100,
        "es95": round(fmean(values[-k:]) / 100, 2),
        "over": n - bisect_right(values, round(limit * 100)),
    }


def simulate(rows, case, cfg, plan=None, shift=False, payout=0):
    rng = Random(cfg.seed)  # reset across scenarios to pair all weather/price shocks
    dt, wf, gf = SCENARIOS[case]
    gaps = [[] for _ in rows]
    totals = [[0.0] * 4 for _ in rows]
    emission_paths = []
    grid = range(MAX_MW + 1)
    costs = [[] for _ in grid]
    reference = [balance(r, r["temp_c"], r["wind_ms"], r["ghi_wm2"], cfg)[3] for r in rows]
    for _ in range(cfg.paths):
        daily = [24 * q * cfg.premium for q in grid]
        gross = payout
        tonnes = 0.0
        for h, (r, e) in enumerate(zip(rows, ar_errors(rng))):
            t = r["temp_c"] + dt + 1.25 * e[0]
            w = max(0, r["wind_ms"] * wf + 1.1 * e[1])
            g = r["ghi_wm2"] * gf * max(0, 1 + 0.22 * e[2])
            load, wind, solar, gap = balance(r, t, w, g, cfg)
            price = r["price_cny_mwh"] + cfg.slope * (gap - reference[h]) + 58 * e[3]
            spot = min(2000, max(0, price))
            # The retailer is a price taker. Re-timing its load cannot move market prices.
            if plan:
                if shift:
                    load += plan[h]["shift_mw"]
                    gap = max(0.0, load - r["firm_mw"] - wind - solar)
                tonnes += gap * plan[h]["grid_tco2e_mwh"]
            gaps[h].append(gap)
            for i, v in enumerate((load, wind, solar, spot)):
                totals[h][i] += v
            gross += gap * spot
            if gap and spot > cfg.strike:
                spread = spot - cfg.strike
                for q in grid:
                    daily[q] -= min(q, gap) * spread
        if plan:
            emission_paths.append(tonnes)
        for q in grid:
            costs[q].append(round((gross + daily[q]) * 100))
    hours = []
    for r, g, sums in zip(rows, gaps, totals):
        g.sort()
        n = cfg.paths
        hours.append({
            "timestamp": r["timestamp"],
            **{k: round(v / n, 3) for k, v in zip(("load", "wind", "solar", "spot"), sums)},
            "p10": round(g[n // 10 - 1], 3),
            "gap": round(fmean(g), 3),
            "p90": round(g[9 * n // 10 - 1], 3),
        })
    result = {"hours": hours, "grid": [{"mw": q, **risk_stats(costs[q], cfg.limit)} for q in grid]}
    if plan:
        emission_paths.sort()
        result["carbon"] = {"mean": round(fmean(emission_paths), 4),
                            "p95": round(emission_paths[cfg.paths * 19 // 20 - 1], 4)}
        for h, (r, p) in enumerate(zip(hours, plan)):
            factor = p["grid_tco2e_mwh"]
            r.update(factor=factor, shift_mw=p["shift_mw"] if shift else 0.0,
                     tco2e=round(fmean(gaps[h]) * factor, 4))
    return result


def policy(cases, limit):
    """Optimize baseline expected cost subject to every scenario's ES limit."""
    options = []
    for base in cases["base"]["grid"]:
        q = base["mw"]
        es = {k: c["grid"][q]["es95"] for k, c in cases.items()}
        options.append({"mw": q, "base_mean": base["mean"],
                        "worst_es95": max(es.values()), "binding": max(es, key=es.get)})
    feasible = [o for o in options if o["worst_es95"] <= limit]
    best = min(feasible, key=lambda o: (o["base_mean"], o["mw"]), default=None)
    return {"status": "REVIEW" if best else "ESCALATE", "candidate": best,
            "lowest_tail": min(options, key=lambda o: (o["worst_es95"], o["mw"])),
            "feasible_count": len(feasible), "frontier": options}


def run(rows, cfg, source="csv", plan=None, shift=False, payout=0):
    cases = {k: simulate(rows, k, cfg, plan, shift, payout) for k in SCENARIOS}
    return {"version": __version__, "source": source, "day": rows[0]["timestamp"][:10],
            "settings": asdict(cfg), "scenarios": SCENARIOS, "cases": cases,
            "policy": policy(cases, cfg.limit)}


def reconcile(rows, meter, result):
    """After delivery, score the frozen decision. Never re-fit on observed data."""
    if [r["timestamp"] for r in rows] != [r["timestamp"] for r in meter]:
        raise ValueError("Meter and delivery timestamps differ")
    cfg = Settings(**result["settings"])
    candidate = result["policy"]["candidate"]
    checks = []
    for q in sorted({0, candidate["mw"]} if candidate else {0}):
        total = sum(hourly_cost(max(0, m["load_mw"] - m["renewable_mw"] - r["firm_mw"]),
                                m["spot_cny_mwh"], q, cfg) for r, m in zip(rows, meter))
        total = round(total * 100) / 100
        var = result["cases"]["base"]["grid"][q]["var95"]
        checks.append({"mw": q, "realized_cny": total, "base_var95": var,
                       "above_var": total > var, "over_budget": total > cfg.limit})
    return checks
