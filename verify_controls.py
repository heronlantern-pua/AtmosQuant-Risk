"""Check two local, trusted GitHub source trees. Flask test client only."""

import argparse
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def require(ok):
    if not ok:
        raise RuntimeError(
            "Unexpected service result. Check the supplied repository versions."
        )


def run(core, risk_home):
    sys.path[:0] = [str(core.resolve()), str(risk_home.resolve())]
    from atmosquant.service import create_app
    from atmosquant.store import Store
    from risk.inputs import check_flex, load, FLEX

    seen = []
    with TemporaryDirectory() as tmp:
        app = create_app(Store(path=Path(tmp) / "test.sqlite"))
        cl = app.test_client()

        def request(path, status=200):
            r = cl.get(path)
            require(r.status_code == status)
            seen.append(dict(path=path, status=status))
            return r.get_json()

        health = request("/healthz")
        require(health["risk"] and health["sqlite"])
        require(len(request("/api/v1")["cities"]) == 6)
        require(request("/api/v1/backtest")["mode"] == "historical")
        require(request("/api/v1/study")["report"]["studies"][0]["n"] == 946)
        request("/api/v1/risk?mode=sample&mw=25", 400)
        estimates = {}
        for plan in ("original", "shifted"):
            obj = request("/api/v1/risk?mode=sample&case=joint&mw=20&plan=" + plan)
            estimates[plan] = dict(
                tail_cny=obj["cost_cny"]["es95"],
                p95_tco2e=obj["carbon_tco2e"]["p95"],
                shift_mwh=obj["moved_mwh"],
                paths=obj["paths"],
                seed=obj["seed"],
            )
        require(obj["decision_all_cases"]["status"] == "REVIEW")
        require(obj["decision_all_cases"]["candidate"] == "shifted")
        require([r["tail_cny"] for r in estimates.values()] == [298111.66, 299476.8])
        require([r["p95_tco2e"] for r in estimates.values()] == [231.9579, 226.9979])
    folder = risk_home / "examples"
    day = load(folder / "day.csv")
    flex = load(folder / "flex.csv", FLEX)
    require(check_flex(day, flex) == 12)
    tests = {}
    slot = next(i for i, x in enumerate(flex) if x["shift_mw"] < 0)
    for test in ["withdrawn_consent", "essential_load", "energy_balance"]:
        plan = copy.deepcopy(flex)
        if test == "withdrawn_consent":
            plan[slot]["consented_mw"] = 0
        if test == "essential_load":
            plan[slot]["protected_mw"] = day[slot]["base_mw"]
        if test == "energy_balance":
            plan[slot]["shift_mw"] = 0
        try:
            check_flex(day, plan)
        except ValueError as e:
            tests[test] = str(e)
        else:
            raise RuntimeError("A malformed schedule was accepted")
    return dict(
        context="Flask test client and synthetic 24-hour schedule only",
        requests=seen,
        estimates=estimates,
        invalid_schedules_rejected=tests,
        status=obj["decision_all_cases"]["status"],
        execution=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("core", type=Path)
    p.add_argument(
        "--out", type=Path, help="Optional new file for the verification log"
    )
    opt = p.parse_args()
    here = Path(__file__).resolve().parent
    results = run(opt.core, here)
    reference = json.loads(
        (here / "docs/control-checks.json").read_text(encoding="utf-8")
    )
    require(results == reference)
    if opt.out:
        with opt.out.open("x", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
    print("Verified", len(results["requests"]), "HTTP cases and 3 rejected schedules.")
