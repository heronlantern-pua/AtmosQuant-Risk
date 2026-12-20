"""Strict, local-clock input contracts. All intervals are one hour, UTC+08."""
import csv
from datetime import datetime, timedelta
from hashlib import sha256
from math import isfinite
from pathlib import Path

WEATHER = {"temp_c": (-65, 60), "wind_ms": (0, 100), "ghi_wm2": (0, 1500)}
SCHEDULE = {"base_mw": (0, 10000), "firm_mw": (0, 10000), "price_cny_mwh": (0, 2000)}
FORECAST = WEATHER | SCHEDULE
METER = {"load_mw": (0, 10000), "renewable_mw": (0, 10000), "spot_cny_mwh": (0, 100000)}
FMT = "%Y-%m-%dT%H:%M"


def validate(rows, fields):
    if len(rows) != 24:
        raise ValueError("Expected exactly 24 hourly observations")
    start = datetime.strptime(rows[0]["timestamp"], FMT).replace(hour=0, minute=0)
    result = []
    for i, row in enumerate(rows):
        stamp = (start + timedelta(hours=i)).strftime(FMT)
        if row["timestamp"] != stamp:
            raise ValueError(f"Expected {stamp} in row {i + 2} (UTC+08)")
        parsed = {"timestamp": stamp}
        for key, (lo, hi) in fields.items():
            try:
                value = float(row[key])
            except (TypeError, ValueError, KeyError) as exc:
                raise ValueError(f"Missing or invalid {key} at {stamp}") from exc
            if not isfinite(value) or not lo <= value <= hi:
                raise ValueError(f"{key} outside [{lo}, {hi}] at {stamp}")
            parsed[key] = value
        result.append(parsed)
    return result


def load(file, fields=FORECAST):
    with Path(file).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["timestamp", *fields]:
            raise ValueError(f"Header must be timestamp,{','.join(fields)}")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError("Inconsistent CSV field count")
    return validate(rows, fields)


def write_rows(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def fingerprint(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


FLEX = {"grid_tco2e_mwh": (0, 5), "shift_mw": (-10000, 10000),
        "consented_mw": (0, 10000), "protected_mw": (0, 10000)}


def check_flex(rows, plan):
    """A transfer can never remove more than the non-protected baseline."""
    if [r["timestamp"] for r in rows] != [p["timestamp"] for p in plan]:
        raise ValueError("Flex schedule and delivery date differ")
    if abs(sum(p["shift_mw"] for p in plan)) > 1e-8:
        raise ValueError("Daily demand must be conserved")
    for r, p in zip(rows, plan):
        if abs(p["shift_mw"]) > p["consented_mw"]:
            raise ValueError(f"Shift exceeds enrolled capacity at {p['timestamp']}")
        if r["base_mw"] + min(0, p["shift_mw"]) < p["protected_mw"]:
            raise ValueError(f"Protected load at risk at {p['timestamp']}")
    return sum(max(0.0, p["shift_mw"]) for p in plan)
