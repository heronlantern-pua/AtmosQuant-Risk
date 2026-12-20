"""Optional public forecast adapter. Only location and delivery dates go over the wire."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from .inputs import FMT, FORECAST, SCHEDULE, load, validate, write_rows

FIELDS = {"temp_c": "temperature_2m", "wind_ms": "wind_speed_80m", "ghi_wm2": "shortwave_radiation"}
API = "https://api.open-meteo.com/v1/forecast"


def merge(schedule, payload):
    """GHI is the mean of the PRECEDING hour. Match delivery [h,h+1) to GHI at h+1."""
    if payload.get("utc_offset_seconds") != 28800:
        raise ValueError("Forecast must use UTC+08")
    units = payload["hourly_units"]
    for name, expected in zip(FIELDS.values(), ("°C", "m/s", "W/m²")):
        if units.get(name) != expected:
            raise ValueError(f"Unexpected units for {name}")
    data = payload["hourly"]
    dates = data["time"]
    index = {stamp: i for i, stamp in enumerate(dates)}
    if len(index) != len(dates) or any(len(data[f]) != len(dates) for f in FIELDS.values()):
        raise ValueError("Duplicate timestamps or inconsistent forecast arrays")
    rows = []
    for r in schedule:
        stamp = r["timestamp"]
        stop = (datetime.strptime(stamp, FMT) + timedelta(hours=1)).strftime(FMT)
        if stamp not in index or stop not in index:
            raise ValueError(f"Missing hourly forecast at {stamp} or {stop}")
        wx = {k: data[f][index[stop if k == "ghi_wm2" else stamp]] for k, f in FIELDS.items()}
        rows.append({**r, **wx})
    return validate(rows, FORECAST)


def fetch(schedule, lat, lon):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Coordinates out of range")
    tomorrow = datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=1)
    if schedule[0]["timestamp"][:10] != tomorrow.isoformat():
        raise ValueError(f"Schedule must cover tomorrow in UTC+08 ({tomorrow})")
    query = urlencode(dict(latitude=lat, longitude=lon, timezone="Asia/Shanghai",
                           start_date=tomorrow, end_date=tomorrow + timedelta(days=1),
                           hourly=",".join(FIELDS.values()), wind_speed_unit="ms"))
    with urlopen(f"{API}?{query}", timeout=15) as stream:
        return merge(schedule, json.load(stream))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("schedule", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--lat", required=True, type=float)
    p.add_argument("--lon", required=True, type=float)
    a = p.parse_args()
    try:
        if a.output.exists():
            raise ValueError("Choose a new forecast filename")
        rows = fetch(load(a.schedule, SCHEDULE), a.lat, a.lon)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        write_rows(a.output, rows)
        print("Weather data by Open-Meteo.com (CC BY 4.0). GHI shifted to interval start.")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
