"""Independent daily checks for the historical procurement and carbon ledgers."""
import csv
import math
from datetime import date, timedelta
from itertools import groupby
from statistics import fmean

from .observed import HORIZONS, LAG, summary


def real(x):
    n = float(x)
    if not math.isfinite(n):
        raise ValueError("Non-finite amount")
    return n


def read_day(raw, report):
    day = raw["day"]
    cutoff = date.fromisoformat(day) - timedelta(days=LAG)
    if raw["reserve_asof"] != str(cutoff) or report["lag_days"] != LAG:
        raise ValueError(f"Incorrect information date at {day}")
    low = real(raw["wind_ms"]) <= report["low_wind_ms"]
    if raw["low_wind"] != str(low):
        raise ValueError(f"Wind classification changed at {day}")
    row = {"day": day, "reserve_asof": str(cutoff), "low_wind": low}
    for k in ("cost", "shifted_cost", "delta_eur"):
        row[k] = real(raw[k])
    if round(row["shifted_cost"] - row["cost"], 2) != row["delta_eur"]:
        raise ValueError(f"Cost mismatch at {day}")
    row["negative_hours"] = int(raw["negative_hours"])
    missing = int(raw["missing_hours"])
    if not 0 <= row["negative_hours"] <= 24 or missing != report["missing_co2"].get(day, 0):
        raise ValueError(f"Hour count mismatch at {day}")
    carbon = ("co2", "shifted_co2", "delta_t")
    if missing:
        if any(raw[k] != "" for k in carbon):
            raise ValueError(f"Missing intensity was replaced at {day}")
        row["delta_t"] = None
    else:
        base, shifted, delta = (real(raw[k]) for k in carbon)
        if round(shifted - base, 6) != delta:
            raise ValueError(f"Carbon mismatch at {day}")
        row["delta_t"] = delta
    for n in HORIZONS:
        var = row[f"var{n}"] = real(raw[f"var{n}"])
        es = row[f"es{n}"] = real(raw[f"es{n}"])
        flag = row[f"breach{n}"] = int(row["cost"] > var)
        loss = row[f"loss{n}"] = (.95 if flag else .05) * abs(row["cost"] - var)
        if (flag != int(raw[f"breach{n}"]) or es < var
                or abs(loss - real(raw[f"loss{n}"])) > 1e-8):
            raise ValueError(f"Inconsistent {n}-day reserve at {day}")
    return row


def verify_window(row, history, n):
    """Recompute a forecast only when its entire lagged window is in the test CSV."""
    stop = len(history) - LAG + 1
    if stop < n:
        return False
    costs = sorted(history[stop - n:stop])
    tail = n // 20
    var = costs[-tail - 1] / 100
    es = round(fmean(costs[-tail:]) / 100, 2)
    if (var, es) != (row[f"var{n}"], row[f"es{n}"]):
        raise ValueError(f"Historical reserve drift for {n} days at {row['day']}")
    return True


def load_days(db, path, report):
    start = date.fromisoformat(report["oos"])
    rows, cents = [], []
    checked = dict.fromkeys(HORIZONS, 0)
    with path.open(newline="", encoding="utf-8") as f:
        for raw in csv.DictReader(f):
            row = read_day(raw, report)
            if row["day"] != str(start + timedelta(days=len(rows))):
                raise ValueError(f"Missing or duplicate day at {row['day']}")
            db.execute("INSERT INTO delivery VALUES (?,?,?,?,?,?)",
                       (row["day"], row["reserve_asof"], row["low_wind"], row["cost"],
                        row["delta_eur"], row["delta_t"]))
            for n in HORIZONS:
                checked[n] += verify_window(row, cents, n)
                db.execute("INSERT INTO limit_test VALUES (?,?,?,?)",
                           (row["day"], n, row[f"var{n}"], row[f"es{n}"]))
            rows.append(row)
            cents.append(round(row["cost"] * 100))
    if not rows or rows[-1]["day"] != report["end"]:
        raise ValueError("Daily ledger is incomplete")
    monthly = [{"period": key, **summary(list(group))}
               for key, group in groupby(rows, key=lambda r: r["day"][:7])]
    if monthly != report["months"] or summary(rows) != report["all"]:
        raise ValueError("Daily results do not reconcile to the published months")
    for flag, key in ((True, "low"), (False, "other")):
        if summary([r for r in rows if r["low_wind"] == flag]) != report[key]:
            raise ValueError(f"Wind group mismatch for {key}")
    return checked


def persistence(db):
    """How often does another breach follow one? Exclude the unpaired first day."""
    return db.execute("""
        WITH transitions AS (
            SELECT *, LAG(breached) OVER (PARTITION BY lookback ORDER BY day) AS prior_breach
            FROM daily_risk
        )
        SELECT lookback, prior_breach, COUNT(*) AS pairs, SUM(breached) AS next_breaches,
               ROUND(AVG(breached) * 100, 4) AS next_breach_pct
        FROM transitions WHERE prior_breach IS NOT NULL
        GROUP BY lookback, prior_breach ORDER BY lookback, prior_breach
    """)
