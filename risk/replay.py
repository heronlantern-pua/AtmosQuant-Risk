"""Score a previously saved packet against a matching meter file, without optimization."""
import argparse
import json
from pathlib import Path

from . import __version__
from .engine import reconcile
from .inputs import METER, fingerprint, load


def score(packet, forecast, meter):
    result = json.loads(packet.read_text(encoding="utf-8"))
    if result["version"] != __version__:
        raise ValueError("Replay with the same model version that wrote the packet")
    if result["input_sha256"] != fingerprint(forecast):
        raise ValueError("Forecast differs from the frozen run")
    return {"day": result["day"], "packet_sha256": fingerprint(packet),
            "meter_sha256": fingerprint(meter), "policy_status": result["policy"]["status"],
            "replay": reconcile(load(forecast), load(meter, METER), result)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path, help="Archived risk.json")
    p.add_argument("forecast", type=Path, help="Original input CSV")
    p.add_argument("meter", type=Path, help="Metered load, renewables and settlement prices")
    args = p.parse_args()
    try:
        print(json.dumps(score(args.packet, args.forecast, args.meter), indent=2))
    except (OSError, ValueError, TypeError, IndexError, KeyError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
