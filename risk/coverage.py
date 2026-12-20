"""Analyse DK1 reserve coverage and carbon trade-offs in a local SQLite database."""
import argparse
import csv
import hashlib
import json
import sqlite3
from calendar import monthrange
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .exceptions import load_days, persistence, real
from .observed import HORIZONS

DOCS = Path(__file__).resolve().parents[1] / "docs"
SCHEMA = Path(__file__).with_name("coverage.sql")
SCHEDULE = ("period", "days", "negative_hours", "co2_days", "mean_cost", "mean_shifted",
            "mean_delta_eur", "cheaper_days", "mean_delta_t", "lower_carbon_days", "both_days")
RESERVE = ("breaches", "mean_var", "mean_es", "mean_loss")


def load_months(db, path, report):
    fields = [*SCHEDULE, *(k + str(n) for n in HORIZONS for k in RESERVE)]
    start = date.fromisoformat(report["oos"])
    end = date.fromisoformat(report["end"])
    months = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != fields:
            raise ValueError("Expected the observed monthly CSV header")
        for raw in reader:
            period = raw["period"]
            if None in raw or None in raw.values():
                raise ValueError(f"Invalid monthly row at {period}")
            row = {"period": period}
            for k in fields[1:]:
                row[k] = real(raw[k]) if k.startswith("mean_") else int(raw[k])
            first = date.fromisoformat(period + "-01")
            months_since_start = (first.year - start.year) * 12 + first.month - start.month
            if months_since_start != len(months) or row["days"] != monthrange(first.year, first.month)[1]:
                raise ValueError(f"Missing, duplicated or incomplete month at {period}")
            if abs(row["mean_shifted"] - row["mean_cost"] - row["mean_delta_eur"]) > 0.000016:
                raise ValueError(f"Shifted cost mismatch at {period}")
            db.execute("INSERT INTO schedule VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       tuple(row[k] for k in SCHEDULE))
            for n in HORIZONS:
                values = [row[k + str(n)] for k in RESERVE]
                if values[0] > row["days"]:
                    raise ValueError(f"Excess breaches at {period}")
                db.execute("INSERT INTO reserve VALUES (?,?,?,?,?,?)", (period, n, *values))
            months.append(row)
    if months != report["months"] or sum(r["days"] for r in months) != (end - start).days + 1:
        raise ValueError("Monthly CSV differs from the historical study")
    for field in fields[1:]:
        if field.startswith("mean_"):
            weight = "co2_days" if field == "mean_delta_t" else "days"
            result = sum(r[field] * r[weight] for r in months) / sum(r[weight] for r in months)
            if abs(result - real(report["all"][field])) > 0.000011:
                raise ValueError(f"Weighted average mismatch for {field}")
        elif sum(r[field] for r in months) != report["all"][field]:
            raise ValueError(f"Count mismatch for {field}")


def export(path, cursor):
    fields = [col[0] for col in cursor.description]
    rows = cursor.fetchall()
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)
    return rows


def report_text(db):
    lines = ["# When was the reserve too small?", "",
             "The nominal breach rate is 5%. A lower 95th-quantile loss rewards a better balance "
             "between unnecessary reserves and underfunding. A low breach count alone can reflect "
             "a more expensive reserve.", "",
             "| Year | Lookback | Breaches | Rate | Mean reserve (EUR) | Mean quantile loss (EUR) |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in db.execute("SELECT * FROM annual_risk ORDER BY year, lookback DESC"):
        lines.append(f"| {r['year']} | {r['lookback']} | {r['breaches']}/{r['days']} | "
                     f"{r['breach_pct']:.2f}% | {r['reserve_eur']:,.0f} | {r['pinball_eur']:,.0f} |")
    lines += ["", "## Months with the highest breach rates", ""]
    for r in db.execute("SELECT * FROM monthly_risk WHERE severity_rank=1 ORDER BY lookback DESC"):
        lines += [f"The {r['lookback']}-day reserve was exceeded on {r['breaches']} of "
                  f"{r['days']} days in {r['period']} ({r['breach_pct']:.2f}%).", ""]
    lines += ["Ties use the earlier month. The two reserve windows apply to the same daily bills.",
              "", "## Shifting 12 MWh from evening to midday", "",
              "Negative changes indicate savings or lower grid emissions. Costs include compensation "
              "on every test day. Carbon and joint outcomes use only complete days.", "",
              "| Year | Cost change (EUR/day) | CO₂ change (t/complete day) | Both lower | Share |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for r in db.execute("SELECT * FROM annual_shift ORDER BY year"):
        lines.append(f"| {r['year']} | {r['eur_per_day']:+,.2f} | {r['tonnes_per_complete_day']:+.4f} "
                     f"| {r['both_days']}/{r['co2_days']} | {r['both_pct']:.2f}% |")
    lines += ["", "## Reproduce", "",
              "Run `python -m risk.coverage` from the repository root. Open `runs/coverage/coverage.sqlite` "
              "and compare the two reserves on the same months.", "",
              "```sql", "SELECT a.period, a.breaches AS long_count, b.breaches AS short_count,",
              "       ROUND(b.mean_loss - a.mean_loss, 2) AS short_minus_long_eur",
              "FROM reserve a JOIN reserve b USING (period)",
              "WHERE a.lookback = 360 AND b.lookback = 60",
              "ORDER BY short_minus_long_eur, a.period LIMIT 5;", "```", "",
              "The optional daily audit also lists consecutive breach episodes and probabilities "
              "conditional on the preceding day. These are descriptive historical frequencies. "
              "Each portfolio is hypothetical.", ""]
    return "\n".join(lines)


def build(source, destination, daily=None):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    panel, summary = source / "months.csv", source / "observed.json"
    inputs = [panel, summary]
    report = json.loads(summary.read_text(encoding="utf-8"))
    checked = {}
    with TemporaryDirectory(dir=destination.parent) as temp:
        out = Path(temp)
        with closing(sqlite3.connect(out / "coverage.sqlite")) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(SCHEMA.read_text(encoding="utf-8"))
            with db:
                load_months(db, panel, report)
                export(out / "annual_risk.csv", db.execute(
                    "SELECT * FROM annual_risk ORDER BY year, lookback DESC"))
                export(out / "annual_shift.csv", db.execute("SELECT * FROM annual_shift ORDER BY year"))
                export(out / "ranked.csv", db.execute(
                    "SELECT * FROM monthly_risk ORDER BY lookback DESC, severity_rank"))
                if daily is not None:
                    inputs.append(daily)
                    checked = load_days(db, daily, report)
                    export(out / "episodes.csv", db.execute(
                        "SELECT * FROM breach_runs ORDER BY lookback DESC, days DESC, start_day"))
                    export(out / "persistence.csv", persistence(db))
                    export(out / "outcomes.csv", db.execute("""
                        SELECT low_wind, outcome, COUNT(*) AS days, AVG(delta_eur) AS mean_delta_eur,
                               AVG(delta_t) AS mean_delta_t
                        FROM daily_shift GROUP BY low_wind, outcome ORDER BY low_wind, outcome
                    """))
            (out / "COVERAGE.md").write_text(report_text(db), encoding="utf-8")
        manifest = {"daily_audit": daily is not None, "fully_recomputed_windows": checked,
                    "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}
        (out / "inputs.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        out.rename(destination)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=DOCS, help="Folder with months.csv and observed.json")
    p.add_argument("--daily", type=Path, help="Optional daily.csv from risk.observed")
    p.add_argument("--out", type=Path, default=Path("runs/coverage"), help="New output directory")
    args = p.parse_args()
    try:
        build(args.source, args.out, args.daily)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        p.error(f"Coverage check failed ({exc}). Check input files and choose a new --out directory.")
    print(args.out / "COVERAGE.md")


if __name__ == "__main__":
    main()
