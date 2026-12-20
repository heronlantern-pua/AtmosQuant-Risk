"""Download and validate DK1 historical observations for the procurement replay."""
import csv
import hashlib
import json
from datetime import datetime, timedelta
from math import isfinite
from urllib.parse import urlencode
from urllib.request import urlopen

START = datetime(2019, 1, 1)
END = datetime(2025, 1, 1)
HOURS = (END - START).days * 24
WIND = ("OffshoreWindLt100MW_MWh", "OffshoreWindGe100MW_MWh",
        "OnshoreWindLt50kW_MWh", "OnshoreWindGe50kW_MWh")
SOLAR = ("SolarPowerLt10kW_MWh", "SolarPowerGe10Lt40kW_MWh", "SolarPowerGe40kW_MWh")
SOURCES = {
    "Elspotprices": ("SpotPriceEUR",),
    "ProductionConsumptionSettlement": ("GrossConsumptionMWh", *WIND, *SOLAR),
    "DeclarationGridEmission": ("FuelAllocationMethod", "Version", "CO2PerkWh"),
}
WEATHER = (
    "https://archive-api.open-meteo.com/v1/archive?latitude=55.74&longitude=9.15"
    "&start_date=2019-01-01&end_date=2024-12-31&daily=temperature_2m_mean,"
    "wind_speed_10m_mean,shortwave_radiation_sum&timezone=GMT&wind_speed_unit=ms"
    "&models=era5&format=csv"
)


def endpoint(name):
    filters = {"PriceArea": ["DK1"]}
    if name == "DeclarationGridEmission":
        filters.update(FuelAllocationMethod=["125%"], Version=["Final"])
    # API bounds use Danish local time. Pad the download and trim on HourUTC.
    query = urlencode(dict(start="2019-01-01", end="2025-01-02",
                           columns="HourUTC,PriceArea," + ",".join(SOURCES[name]),
                           filter=json.dumps(filters, separators=(",", ":")), limit=0), safe=",")
    return "https://api.energidataservice.dk/dataset/" + name + "?" + query


def download(cache):
    cache.mkdir(exist_ok=True, parents=True)
    urls = {name + ".json": endpoint(name) for name in SOURCES}
    urls["billund.csv"] = WEATHER
    for name, url in urls.items():
        file = cache / name
        if file.exists():
            continue
        with urlopen(url, timeout=180) as response:
            raw = response.read(50_000_001)
        if not 0 < len(raw) <= 50_000_000:
            raise ValueError("Unexpected download size")
        if name.endswith(".json"):
            if not json.loads(raw).get("records"):
                raise ValueError(f"Missing {name} records")
        elif not raw.startswith(b"latitude,"):
            raise ValueError("Missing weather header")
        tmp = file.with_suffix(".part")
        tmp.write_bytes(raw)
        tmp.replace(file)


def hourly(name, rows):
    result = {}
    for row in rows:
        t = datetime.fromisoformat(row["HourUTC"].removesuffix("Z"))
        if t.minute or t.second or t.microsecond or row["PriceArea"] != "DK1":
            raise ValueError("Require whole UTC hours in DK1")
        if not START <= t < END:
            continue
        if t in result:
            raise ValueError(f"Duplicate {name} hour {t}")
        if name == "DeclarationGridEmission":
            if (row["FuelAllocationMethod"], row["Version"]) != ("125%", "Final"):
                raise ValueError("Wrong declaration method or release")
            vals = (float(row["CO2PerkWh"]),)
        else:
            vals = tuple(float(row[k]) for k in SOURCES[name])
        if any(not isfinite(x) for x in vals) or (name != "Elspotprices" and min(vals) < 0):
            raise ValueError(f"Bad observation in {name} at {t}")
        result[t] = vals
    return result


def read_weather(path):
    rows = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
    if (rows[1][3] != "0" or abs(float(rows[1][0])-55.74) > .15 or
            abs(float(rows[1][1])-9.15) > .15 or rows[3][2] != "wind_speed_10m_mean (m/s)"):
        raise ValueError("Check weather grid, timezone and units")
    wind = {}
    for r in rows[4:]:
        d, w = r[0], float(r[2])
        if d in wind or not 0 <= w <= 120:
            raise ValueError("Check wind observations")
        wind[d] = w
    if len(wind) != HOURS // 24:
        raise ValueError("Check daily weather coverage")
    return wind


def load(cache):
    datasets, sha = {}, {}
    for name in SOURCES:
        records = json.loads((cache / (name+".json")).read_bytes())["records"]
        data = hourly(name, records)
        canonical = [[d.isoformat(), *v] for d, v in sorted(data.items())]
        sha[name] = hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode()).hexdigest()
        datasets[name] = data
    wind = read_weather(cache / "billund.csv")
    sha["wind"] = hashlib.sha256(json.dumps(sorted(wind.items())).encode()).hexdigest()
    prices, settlement, carbon = (datasets[k] for k in SOURCES)
    if len(prices) != HOURS or prices.keys() != settlement.keys():
        raise ValueError("Need complete matched consumption, generation and price records")
    if len(carbon) < .99 * HOURS:
        raise ValueError("More than 1% of declaration hours are missing")
    days = []
    for i in range(0, HOURS, 24):
        start = START + timedelta(hours=i)
        day = start.date().isoformat()
        h = []
        for j in range(24):
            t = start + timedelta(hours=j)
            load, *renewable = settlement[t]
            h.append((load, sum(renewable), prices[t][0], carbon.get(t, (None,))[0]))
        days.append((day, wind[day], h))
    return days, sha
