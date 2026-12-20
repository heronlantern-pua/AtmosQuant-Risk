"""Simulate a 24-hour delivery schedule and write an offline review packet."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .engine import Settings, reconcile, run
from .transition import Carbon, experiment
from .inputs import FLEX, METER, fingerprint, load, write_rows

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/day.csv"


def build(out, result):
    """All dashboard interactions use the exact same precomputed numbers as the CLI."""
    data = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (out / "risk.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    (out / "index.html").write_text(template.replace("__RISK_DATA__", data.replace("<", "\\u003c")),
                                    encoding="utf-8")
    for key in ("hours", "grid"):
        write_rows(out / (key + ".csv"), [{"case": k, **r} for k, v in result["cases"].items()
                                           for r in v[key]])
    write_rows(out / "frontier.csv", result["policy"]["frontier"])
    if "transition" in result:
        tr = result["transition"]
        write_rows(out / "esg.csv", list(tr["decision"]["plans"].values()))
        for key in ("hours", "grid"):
            write_rows(out / ("shifted_" + key + ".csv"), [
                {"case": k, **r} for k, v in tr["shifted"]["cases"].items() for r in v[key]])
        write_rows(out / "carbon.csv", [
            {"plan": label, "case": k, **v["carbon"]}
            for label, arm in [("original", result), ("shifted", tr["shifted"])]
            for k, v in arm["cases"].items()])
    if "replay" in result:
        write_rows(out / "replay.csv", result["replay"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, help="Forecast & schedule CSV, UTC+08")
    p.add_argument("--flex", type=Path, help="Hourly emissions and consented load transfer CSV")
    p.add_argument("--carbon-budget", type=float, help="Worst P95 limit in tCO2e")
    p.add_argument("--shadow", type=float, help="Internal carbon price in CNY/tCO2e")
    p.add_argument("--incentive", type=float, help="CNY per MWh shifted")
    p.add_argument("--meter", type=Path, help="Optional realized data, used only for post-run scoring")
    p.add_argument("--out", type=Path, default=Path("runs/demo"), help="New output directory")
    p.add_argument("--check", action="store_true", help="Exit 3 after report if all sizes fail the limit")
    defaults = asdict(Settings())
    for name, hint in zip(defaults, (
            "Paths per case, multiple of 20", "Random seed", "Daily ES95 ceiling in CNY",
            "Cap strike, CNY/MWh", "Fee, CNY per reserved MW per hour", "Wind nameplate MW",
            "Solar nameplate MW", "MW per °C over 26", "Spot price response, CNY/MWh per extra MW")):
        p.add_argument("--" + name, type=type(defaults[name]), default=defaults[name],
                       help=hint + " (default %(default)s)")
    args = p.parse_args()
    out = args.out
    try:
        if out.exists():
            raise ValueError("Choose a new --out directory to preserve previous audit records")
        cfg = Settings(**{k: getattr(args, k) for k in defaults})
        if args.input is None:
            args.input = DEMO
            args.flex = args.flex or ROOT / "examples/flex.csv"
        rows = load(args.input)
        digest = fingerprint(args.input)
        demo = digest == "186ac927f762dbbc5e0e4d53a2b293d9cbb2e1dbcf39beabed90830cb1a12ff4"
        source = "synthetic" if demo else "user_csv"
        options = {"budget": args.carbon_budget, "shadow": args.shadow, "incentive": args.incentive}
        options = {k: v for k, v in options.items() if v is not None}
        if args.flex:
            result = experiment(rows, cfg, source, load(args.flex, FLEX), Carbon(**options))
            result["flex_sha256"] = fingerprint(args.flex)
            if result["flex_sha256"] != "c403a1e123c65af10d95dea8c5e797864a6c138e4336a68791391051364e01e9":
                result["source"] = "user_csv"
        elif options:
            raise ValueError("Carbon parameters require --flex for custom schedules")
        else:
            result = run(rows, cfg, source)
        result["input_sha256"] = digest
        if args.meter:
            result["replay"] = reconcile(rows, load(args.meter, METER), result)
            result["meter_sha256"] = fingerprint(args.meter)
            if result["meter_sha256"] != "4cd2f2af886dcfcc67981a882f832d3c50f955046b9774c1ba9caf34142260f2":
                result["source"] = "user_csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=out.parent) as tmp:
            stage = Path(tmp) / "packet"
            stage.mkdir()
            build(stage, result)
            stage.rename(out)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    policy = result["policy"]
    decision = result.get("transition", {}).get("decision")
    status = decision["status"] if decision else policy["status"]
    if decision:
        plan = decision["candidate"]
        candidate = decision["plans"][plan] if plan else None
    else:
        candidate = policy["candidate"]
    print(json.dumps({"day": result["day"], "source": result["source"], "status": status,
                      "candidate": candidate, "report": str(out / "index.html")}))
    if args.check and status == "ESCALATE":
        raise SystemExit(3)


if __name__ == "__main__":
    main()
