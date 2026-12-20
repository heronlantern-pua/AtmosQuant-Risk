# Operating guide

[Overview](../README.md) · [Model](MODEL.md) · [中文说明](GUIDE-ZH.md)

## Start with the offline case

Use Python 3.12 from the repository root. The standard library is sufficient. On Windows substitute `py -3.12` for `python` if needed. Each command creating a report needs a fresh output directory.

```sh
python -m risk --meter examples/meter.csv --out runs/demo --check
python -m unittest discover -s tests -v
python -m risk.stability
```

Open `runs/demo/index.html` in a browser. Choose English or Chinese, a weather case and an hourly cap. Use the original and shifted load buttons to change the entire physical schedule. The ESG table always compares the two cost candidates. The current slider controls the scenario table and current status. The original meter is available under Replay only on the original schedule. Export CSV downloads the visible table in formatted display units.

To run privately on an internal machine, serve only the chosen generated report directory on loopback, never your repository or input directory.

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory runs/demo
```

The preview at `http://127.0.0.1:8080` includes its entire output packet. Stop the server after review. Keep customer inputs, generated reports, consent records and production runs outside public repositories. `private/` and `runs/` are excluded from Git by default. The public HTML embeds only the bundled research data.

## Input contracts

Each CSV uses UTF-8, the exact header shown by the linked example and 24 ordered, unique start-of-hour times from 00:00 to 23:00 on one day. Example local timestamp is `2026-07-15T13:00` in fixed UTC+08. Values must be finite. Date mismatches, gaps, duplicates, bad units outside accepted ranges or invalid transfers fail the run.

| File | Fields following timestamp | Units and meaning |
|---|---|---|
| [day.csv](../examples/day.csv) | `temp_c,wind_ms,ghi_wm2,base_mw,firm_mw,price_cny_mwh` | 2 m °C, 80 m m/s, hourly mean W/m², demand before cooling MW, fixed supply MW and forecast CNY/MWh |
| [flex.csv](../examples/flex.csv) | `grid_tco2e_mwh,shift_mw,consented_mw,protected_mw` | Hourly intensity, signed demand change, approved magnitude in either direction and protected minimum demand |
| [meter.csv](../examples/meter.csv) | `load_mw,renewable_mw,spot_cny_mwh` | Measured total load and combined wind/PV in MW, settlement price in CNY/MWh |

Custom `--input` alone runs cost risk only. Add `--flex` to enable both arms of the ESG experiment. If `--input` is omitted, the bundled day and flex plan are loaded. The CLI defaults are documented by `python -m risk --help`. The carbon budget, shadow price and incentive default to 230, 95 and 80 respectively.

```sh
python -m risk --input private/day.csv --flex private/flex.csv --limit 300000 --carbon-budget 230 --shadow 95 --incentive 80 --paths 10000 --out runs/day1 --check
```

### Optional forecast import

Supply a local CSV for tomorrow in UTC+08 with this header, followed by 24 scheduled rows.

```csv
timestamp,base_mw,firm_mw,price_cny_mwh
```

The command below illustrates a public coordinate. Replace it with a suitable location. It requests public weather only. Input volumes, cost assumptions and protected loads stay local. The provider receives the coordinates, requested dates and weather variables.

```sh
python -m risk.weather private/schedule.csv private/day.csv --lat 22.54 --lon 114.06
```

Temperature and wind are sampled at hour start. The API provides preceding-hour shortwave radiation, so use the observation at the next boundary, including midnight after delivery. The adapter checks returned units, time offset and all 24 intervals. Missing data cause an error. No synthetic fallbacks are used. Offline tests use a fixture. A production connection must be tested against the actual provider. For regional portfolios, model load, wind and solar at their respective sites.

Weather data by [Open-Meteo](https://open-meteo.com/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) when using this adapter. The time alignment is modified as described above. Retain attribution and note changes when sharing derived reports. Check the provider's [terms](https://open-meteo.com/en/terms) before use. The free API is intended for non-commercial use. An operational deployment needs suitable data rights and access arrangements.

## Review and escalate

1. Archive forecast issue time, forecast input, factor source, enrollment records, cap quotation and policy limits before delivery. This tool checks numerical bounds. It cannot verify the real-world validity of consent or quotes.
2. Record the CLI status. Exit 0 means a completed run. With `--check`, exit 3 means the packet was written but no combination passed. Exit 2 indicates a configuration, file or validation error. Do not reuse the prior day's recommendation.
3. Review `risk.json → transition → decision` for the joint outcome. The top-level `policy` is the cost screen for original demand only. Verify headroom, multiple seeds, hourly peaks and any customer impact. Keep the reviewer, reasons, approval time and actual schedule in a separate controlled log.
4. Freeze the result before obtaining measured data. A forecast hash detects a different forecast file. It does not authenticate the report or prove the forecast issue time.
5. Use metered values to replay an unchanged original schedule after delivery. A shifted schedule would require verified delivered flexibility, compensation and a suitable counterfactual. It cannot be inferred from the unshifted meter sample.

```sh
python -m risk.replay runs/day1/risk.json private/day.csv private/meter.csv
```

### Output packet

| File | Intended reader |
|---|---|
| `index.html` | Offline bilingual dashboard with local CSV export |
| `risk.json` | Full result, settings, fingerprints, scenario profiles, cost frontiers and joint decision |
| `hours.csv`, `grid.csv`, `frontier.csv` | 120 hourly scenario rows, 125 capacity rows and 25 cross-scenario decisions |
| `shifted_hours.csv`, `shifted_grid.csv` | Parallel outputs for the shifted load when enabled |
| `carbon.csv`, `esg.csv` | Ten conditional carbon distributions summarized by mean and P95, and two joint plan comparisons |
| `replay.csv` | Optional inline original-plan settlement comparison when `--meter` is supplied |

The optional replay command reads a frozen packet without rerunning candidate selection. In contrast, `--meter` produces a fresh simulation and then scores it. It is convenient for reproducing the bundled example.

## Deliberately exercise a failed limit

```sh
python -m risk --carbon-budget 100 --out runs/tight --check
```

Both example plans fail the carbon test. The report shows the available cost candidates for investigation. The joint candidate is null and the process exits with code 3. There is no order connection or controller.
