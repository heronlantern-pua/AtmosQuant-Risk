"""DK1 portfolio replay. Market inputs are observed, the retail portfolio is hypothetical."""
import argparse
import csv
import json
from datetime import date
from itertools import groupby
from math import ceil
from pathlib import Path
from statistics import fmean

from . import observations
from .engine import risk_stats

# UTC hours beginning at 10, 11 and 12 gain 4 MWh each. The evening loses the same amount.
SHIFT = (0,) * 10 + (4, 4, 4) + (0,) * 4 + (-4, -4, -4) + (0,) * 4
BASE = (0,) * 24
TEST = "2021-01-01"
LAG = 30
HORIZONS = (360, 60)


def invoice(hours, schedule, compensation=8.0):
    """Spot-price proxy on uncovered MWh. Negative prices pass through."""
    if len(hours) != 24 or len(schedule) != 24 or sum(schedule) != 0 or compensation < 0:
        raise ValueError("Expected a balanced schedule and a full UTC day")
    cost, co2, missing = 0., 0., 0
    for (load, generation, price, intensity), change in zip(hours, schedule):
        demand = .01 * load + change
        if demand < 6 or abs(change) > 4:
            raise ValueError("Protected load or flexibility exceeded")
        gap = max(demand - .01 * generation, 0.)
        cost += gap * price + max(0, change) * compensation
        if intensity is None:
            missing += 1
        else:
            co2 += gap * intensity / 1000  # MWh multiplied by g/kWh gives kg
    return round(cost, 2), None if missing else round(co2, 6), missing


def day_costs(day):
    label, wind, hours = day
    cost, co2, missing = invoice(hours, BASE)
    shifted, other, _ = invoice(hours, SHIFT)
    return dict(day=label, wind_ms=wind, cost=cost, shifted_cost=shifted,
                delta_eur=round(shifted-cost, 2), negative_hours=sum(r[2] < 0 for r in hours),
                missing_hours=missing, co2=co2, shifted_co2=other,
                delta_t=None if missing else round(other-co2, 6))


def reference(cents, i, n, lag=LAG):
    """D-lag is the last admissible observation for delivery day D."""
    stop = i - lag + 1
    if n < 20 or lag < 1 or stop < n or n % 20:
        raise ValueError("Invalid historical estimation window")
    stats = risk_stats(cents[stop-n:stop], 0)
    return stats["var95"], stats["es95"]


def replay(days):
    records = [day_costs(d) for d in days]
    for a, b in zip(records, records[1:]):
        if (date.fromisoformat(b["day"]) - date.fromisoformat(a["day"])).days != 1:
            raise ValueError("Out-of-order or missing UTC day")
    training = sorted(r["wind_ms"] for r in records if r["day"] < TEST)
    if len(training) < max(HORIZONS) + LAG - 1:
        raise ValueError("Insufficient lead-in history")
    threshold = training[ceil(.25 * len(training))-1]
    cents = [round(r["cost"] * 100) for r in records]
    for i in range(len(training), len(records)):
        r = records[i]
        r["low_wind"] = r["wind_ms"] <= threshold
        r["reserve_asof"] = records[i - LAG]["day"]
        for n in HORIZONS:
            var, es = reference(cents, i, n)
            r[f"var{n}"] = var
            r[f"es{n}"] = es
            r[f"breach{n}"] = int(r["cost"] > var)
            r[f"loss{n}"] = (.95 if r["cost"] > var else .05) * abs(r["cost"]-var)
    return records[len(training):], threshold


def summary(rows):
    complete = [r for r in rows if r["delta_t"] is not None]
    if not complete:
        raise ValueError("No complete carbon days")
    def avg(k, group=rows):
        return round(fmean(r[k] for r in group), 5)
    out = {
        "days": len(rows), "negative_hours": sum(r["negative_hours"] for r in rows),
        "co2_days": len(complete), "mean_cost": avg("cost"),
        "mean_shifted": avg("shifted_cost"), "mean_delta_eur": avg("delta_eur"),
        "cheaper_days": sum(r["delta_eur"] < 0 for r in rows),
        "mean_delta_t": avg("delta_t", complete),
        "lower_carbon_days": sum(r["delta_t"] < 0 for r in complete),
        "both_days": sum(r["delta_eur"] < 0 and r["delta_t"] < 0 for r in complete),
    }
    for n in HORIZONS:
        out[f"breaches{n}"] = sum(r[f"breach{n}"] for r in rows)
        for k in ("var", "es", "loss"):
            out[f"mean_{k}{n}"] = avg(k + str(n))
    return out


def describe(days, sha):
    rows, threshold = replay(days)
    missing = {label: sum(r[3] is None for r in hours)
               for label, _, hours in days if any(r[3] is None for r in hours)}
    def partitions(length):
        return [{ "period": key, **summary(list(group))}
                for key, group in groupby(rows, key=lambda r: r["day"][:length])]
    report = dict(start=days[0][0], end=days[-1][0], hours=len(days)*24, oos=TEST,
                  sha256=sha, missing_co2=missing, low_wind_ms=threshold, lag_days=LAG,
                  all=summary(rows), years=partitions(4), months=partitions(7),
                  low=summary([r for r in rows if r["low_wind"]]),
                  other=summary([r for r in rows if not r["low_wind"]]))
    return report, rows


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=Path("runs/sources"))
    p.add_argument("--out", type=Path, default=Path("runs/history"))
    p.add_argument("--fetch", action="store_true", help="Download missing public responses")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.fetch:
        observations.download(args.cache)
    report, rows = describe(*observations.load(args.cache))
    args.out.mkdir(exist_ok=False, parents=True)
    write_csv(args.out/"daily.csv", rows)
    write_csv(args.out/"months.csv", report["months"])
    (args.out/"observed.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    if args.check:
        ref = Path(__file__).resolve().parents[1] / "docs/observed.json"
        if report != json.loads(ref.read_text()):
            raise SystemExit("Source or metrics changed. Inspect the new output before reuse.")
    print(json.dumps(report["all"], indent=2))


if __name__ == "__main__":
    main()
