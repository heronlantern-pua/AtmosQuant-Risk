"""Small, read-only HTTP adapter for the paired cost and transition experiment."""
import os
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from threading import Lock

from flask import Blueprint, Flask, jsonify, request

from .engine import MAX_MW, SCENARIOS, Settings
from .inputs import FLEX, FORECAST, load, validate
from .transition import Carbon, experiment

EXAMPLES = Path(__file__).with_name("demo")
if not EXAMPLES.is_dir():
    EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

CONFIG = Settings()
BUDGET = Carbon()
COMPUTE = Lock()


def schedules(hours):
    """The signed transfer and every non-weather input stay on the example clock."""
    rows = load(EXAMPLES / "day.csv")
    plan = load(EXAMPLES / "flex.csv", FLEX)
    if hours is not None:
        if len(hours) != 24:
            raise ValueError("Incomplete weather day")
        for row, shift, hour in zip(rows, plan, hours):
            stamp, temp, wind80, radiation = hour
            row.update(timestamp=stamp, temp_c=temp, wind_ms=wind80, ghi_wm2=radiation)
            shift["timestamp"] = stamp
    return validate(rows, FORECAST), validate(plan, FLEX)


@lru_cache(maxsize=12)
def simulate(hours):
    rows, plan = schedules(hours)
    kind = "sample" if hours is None else "forecast"
    return experiment(rows, CONFIG, kind, plan, BUDGET)


def project(snapshot, case, mw, plan):
    """Every case and MW query for one forecast uses identical path draws."""
    hours = None
    origin = {"mode": "sample", "weather": "synthetic"}
    if snapshot is not None:
        if not snapshot["risk_ready"]:
            raise ValueError("Incomplete energy inputs")
        day = date.fromisoformat(snapshot["day"]).isoformat()
        hours = tuple((row["timestamp"], row["temp_c"], row["wind80_ms"], row["ghi_wm2"])
                      for row in snapshot["hours"])
        if not hours or hours[0][0] != day + "T00:00":
            raise ValueError("Wrong delivery date")
        origin = {k: snapshot[k] for k in ("city", "day", "fetched_at", "sources",
                                           "quality", "comparison", "cached")}
        origin.update(mode="forecast", weather="forecast", wind_height_m=80)
    with COMPUTE:
        result = simulate(hours)
    shift = result["transition"]
    arm = result if plan == "original" else shift["shifted"]
    selected = arm["cases"][case]
    return {
        "origin": origin, "day": result["day"], "case": case, "plan": plan,
        "assumptions": "Illustrative load, contract, prices, flexibility and carbon factors.",
        "paths": CONFIG.paths, "seed": CONFIG.seed, "limit_cny": CONFIG.limit,
        "carbon_limit_tco2e": BUDGET.budget, "cost_cny": selected["grid"][mw],
        "carbon_tco2e": selected["carbon"], "decision_all_cases": shift["decision"],
        "moved_mwh": shift["moved_mwh"] if plan == "shifted" else 0,
    }


def blueprint(weather=None, cities=("shenzhen",)):
    """weather(city) returns a current snapshot or raises the host's availability error."""
    api = Blueprint("procurement", __name__)

    @api.get("/api/v1/risk")
    def risk():
        args = request.args
        mode = args.get("mode", "sample")
        case = args.get("case", "joint")
        plan = args.get("plan", "original")
        cap = args.get("mw", "20")
        city = args.get("city", "shenzhen")
        if (any(k not in {"mode", "case", "plan", "mw", "city"} or len(args.getlist(k)) != 1
                for k in args) or mode not in {"sample", "forecast"} or case not in SCENARIOS
                or plan not in {"original", "shifted"} or not re.fullmatch(r"[0-9]{1,2}", cap)
                or int(cap) > MAX_MW or city not in cities or ("city" in args and mode == "sample")):
            return jsonify(error="invalid_risk_parameters"), 400
        if mode == "forecast" and weather is None:
            return jsonify(error="weather_service_not_configured"), 503
        snapshot = weather(city) if mode == "forecast" else None
        if mode == "forecast" and not snapshot:
            return jsonify(error="forecast_unavailable"), 503
        try:
            result = project(snapshot, case, int(cap), plan)
        except (ValueError, KeyError, TypeError):
            return jsonify(error="incomplete_weather_or_schedule"), 503
        return jsonify(result)

    return api


def create_app():
    app = Flask(__name__, static_folder=None)
    app.register_blueprint(blueprint())

    @app.get("/healthz")
    def health():
        return jsonify(service="AtmosQuant-Risk", mode="sample")

    return app


if __name__ == "__main__":
    from waitress import serve

    serve(create_app(), host="0.0.0.0" if "PORT" in os.environ else "127.0.0.1",
          port=int(os.getenv("PORT", "8081")), expose_tracebacks=False)
