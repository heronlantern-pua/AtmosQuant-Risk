"""Combine a financial hedge with a physical schedule evaluated on paired paths."""
from dataclasses import asdict, dataclass
from math import isfinite

from .engine import run
from .inputs import check_flex


@dataclass(frozen=True)
class Carbon:
    budget: float = 230.0  # conditional daily procurement tCO2e P95 ceiling
    shadow: float = 95.0   # internal CNY per tCO2e, excluded from cash outlay
    incentive: float = 80.0  # paid once per MWh transferred

    def __post_init__(self):
        if any(not isfinite(x) or not 0 <= x <= 1e6 for x in asdict(self).values()):
            raise ValueError("Carbon settings must be finite and in [0, 1e6]")


def compare(arms, carbon):
    summaries = {}
    for name, arm in arms.items():
        tails = {k: case["carbon"]["p95"] for k, case in arm["cases"].items()}
        binding = max(tails, key=tails.get)
        candidate = arm["policy"]["candidate"]
        co2 = arm["cases"]["base"]["carbon"]["mean"]
        budget_ok = tails[binding] <= carbon.budget
        summaries[name] = {
            "plan": name, "cost_pass": candidate is not None, "carbon_pass": budget_ok,
            "eligible": candidate is not None and budget_ok,
            "mw": candidate["mw"] if candidate else None,
            "base_mean": candidate["base_mean"] if candidate else None,
            "worst_es95": candidate["worst_es95"] if candidate else None,
            "carbon_case": binding, "worst_carbon_p95": tails[binding],
            "base_carbon": co2, "shadow_cost": round(co2 * carbon.shadow, 2),
            "internal_total": round(candidate["base_mean"] + co2 * carbon.shadow, 2) if candidate else None,
        }
    valid = [s for s in summaries.values() if s["eligible"]]
    winner = min(valid, key=lambda s: (s["internal_total"], s["mw"]), default=None)
    return {"plans": summaries, "status": "REVIEW" if winner else "ESCALATE",
            "candidate": winner["plan"] if winner else None}


def experiment(rows, cfg, source, plan, carbon):
    volume = check_flex(rows, plan)
    supplement = round(volume * carbon.incentive, 2)
    base = run(rows, cfg, source, plan)
    shifted = run(rows, cfg, source, plan, shift=True, payout=supplement)
    decision = compare({"original": base, "shifted": shifted}, carbon)
    base["transition"] = {"settings": asdict(carbon), "moved_mwh": volume,
                          "payout": supplement, "decision": decision,
                          "shifted": {"cases": shifted["cases"], "policy": shifted["policy"]}}
    return base
