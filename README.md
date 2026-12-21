# AtmosQuant-Risk

**[Explore the results](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=en#power)** · [Power replay](https://heronlantern-pua.github.io/AtmosQuant-Risk/history.html?lang=en) · [Research diagram](https://github.com/heronlantern-pua/AtmosQuant/blob/main/docs/research-flow.webp) · [Monthly data](docs/months.csv) · [中文说明](docs/GUIDE-ZH.md)

How much cash should a power buyer set aside? We replayed 1,461 days of prices and generation in western Denmark. A reserve based on the 95th percentile of the past 360 available bills fell short on **193 days (13.21%)**, well above the intended 5%.

[![On low-wind days 150 of 443 bills exceeded the 360-day reserve, rising to 164 with a 60-day window. On other days the count fell from 43 to 26.](docs/power-results.svg)](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=en#power)

The shorter window removed only three breaches overall. The total masks a shift of **14 more** breaches on low-wind days and **17 fewer** on other days. We grouped days by realised wind, which was unknown when the reserve was set.

[Switch the lookback](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=en#power) · [Inspect wind groups](docs/observed.json) · [Review the calendar and units](docs/FIELD-STUDY.md)

## What happens when demand moves?

The [ETF study](https://github.com/heronlantern-pua/AtmosQuant/blob/main/docs/COMPARISON.md) found little evidence that Shenzhen weather improved return forecasts. A power buyer has a more direct exposure. When solar generation falls short at noon, the buyer has to purchase the difference. What happens if customers have just agreed to move some of their evening demand to noon?

In a [historical replay of western Denmark](docs/FIELD-STUDY.md), moving 12 MWh a day in 2022 saved an average of €858 per day but increased estimated CO₂ by 112 kg per complete day. In 2023 the same schedule cut both measures. Those two years illustrate why the dashboard checks costs and emissions separately. Neither calculation takes an ETF forecast as input.

In a separate, synthetic CNY contract, we combined heat, low wind and weak sunlight. Shifting 12 MWh lowers the 95th percentile of incremental emissions by **4.96 tCO₂e**. It also raises the average cost in the most expensive 5% of paths by **CNY 1,365.14**. The cap is fixed at 20 MW for both runs, with 1,000 paired paths and seed 1729.

| Load schedule | Cost ES95 (CNY) | Emissions P95 (tCO₂e) |
| --- | ---: | ---: |
| Original | 298,111.66 | 231.9579 |
| Shifted | 299,476.80 | 226.9979 |

The separate five-case search returns **REVIEW**. The [integration test](verify_controls.py) checks seven Flask responses, including a 400 for an invalid 25 MW cap. It also rejects three schedules that violate consent, protected demand or energy balance. [Recorded checks](docs/control-checks.json) · [Proposed shadow trial and empty forms](docs/PILOT.md)

With trusted sibling checkouts of both repositories in a clean Python 3.12 environment, run from this directory

~~~sh
python -m pip install -r ../AtmosQuant/requirements.txt
python verify_controls.py ../AtmosQuant
~~~

This test uses a temporary SQLite store and the Flask test client. No operator, trading system or site equipment receives instructions. The emissions estimates cover incremental purchases only. The forms are for planning a trial. There are no customer records or verified savings. The verification script was prepared with AI assistance.

## Day-ahead service

[Weather and risk console](https://heronlantern-pua.github.io/AtmosQuant/service.html?lang=en) · [Flask adapter](risk/service.py) · [Integration guide](https://github.com/heronlantern-pua/AtmosQuant/blob/main/SERVICE.md)

```sh
python -m pip install .
python -m risk.service
# In a second terminal
curl 'http://127.0.0.1:8081/api/v1/risk?mode=sample&case=joint&plan=original&mw=20'
```

The standalone service runs the bundled 24-hour example. In the combined Flask app, add `mode=forecast&city=shenzhen` in place of `mode=sample` to replace temperature, 80 m wind and hourly irradiance with the next local day's forecasts. Contract prices, supply, demand, flexibility and grid factors remain hypothetical. The adapter refuses incomplete days and never switches to example weather on a forecast error.

Choose case `base|heat|calm|cloud|joint`, plan `original|shifted` and an integer cap of 0–24 MW. Costs are CNY and emissions are tCO₂e. The selected row and the five-case review have different scopes. The review searches **all** cap sizes under a CNY 300,000 ES95 limit and a 230 tCO₂e P95 budget. Each arm uses 1,000 paired paths per case, seed 1729. No orders are placed. The following historical replay is a separate study.

## Four years of daily procurement tests

A retailer that set a 95% reserve using the previous 360 available daily bills ran over budget on **193 of 1,461 test days**. The reserve fell short on **150 of 443 low-wind days (33.9%)** and **43 of the other 1,018 days (4.2%)**. The wind classification uses measurements from the delivery day, so it can only explain the pattern afterwards. Shortening the window to 60 days helped in 2021 but produced more breaches in 2022, 2023 and 2024.

This replay uses 52,608 hours of Danish electricity prices, consumption and wind and solar production, joined to hourly carbon declarations and daily ERA5 weather. The portfolio and shift schedule are hypothetical. The [method](docs/FIELD-STUDY.md) shows why a cheaper schedule in 2022 also increased estimated grid emissions.

<details>
<summary>View the four-year power replay and wind breakdown</summary>

[![DK1 reserve coverage, schedule comparison and wind breakdown](docs/history-en.jpg)](https://heronlantern-pua.github.io/AtmosQuant-Risk/history.html?lang=en)

</details>

Run the historical study from the repository root with Python 3.12. The first command downloads the inputs. The second uses the same cache offline.

```sh
python -m risk.observed --fetch --check
python -m risk.observed --out runs/cached --check
```

[Hourly source checks](risk/observations.py) · [Portfolio settlement and scoring](risk/observed.py) · [Published results](docs/observed.json) · [中文长图](docs/history-zh.jpg)

## Check reserve coverage with Python and SQL

The 360-day rule had zero breaches in 2023. Its mean reserve was about €166,838 per day, nearly twice that of the shorter rule. [Compare the cost of the two rules](docs/COVERAGE.md) using the 95th-quantile loss, which penalises both overfunding and underfunding.

Run `python -m risk.coverage` offline with Python 3.12. [Python](risk/coverage.py) checks the 48 monthly records against the published totals. [SQLite views](risk/coverage.sql) in `runs/coverage/coverage.sqlite` rank months by breach rate and keep incomplete carbon days out of the emissions denominator.

After downloading the historical inputs above, run `python -m risk.coverage --daily runs/history/daily.csv --out runs/audit`. The [daily checks](risk/exceptions.py) reconstruct every reserve with enough visible history, including the 30-day reporting lag. The longest 360-day breach episode ran from 1 to 9 March 2022. Eight of those days had low wind. Use a new output directory on each run.

## A separate 24-hour stress test in CNY

[Open the shifted schedule](https://heronlantern-pua.github.io/AtmosQuant-Risk/#case=joint&mw=20&plan=shifted&lang=en&view=esg) · [中文说明](docs/GUIDE-ZH.md) · [Weather & ETF study](https://github.com/heronlantern-pua/AtmosQuant) · [Run the checks](docs/OPERATIONS.md)

A retailer can move 12 MWh of demand from the evening to midday. That saves CNY 1,310 on the baseline day in this model. On a hot, still, overcast day the move adds CNY 1,365 to the average cost of the worst 5% of outcomes. The buyer needs more power just when the expected solar output falls short.

The example uses a synthetic 24-hour schedule. Change the cap size in the [dashboard](https://heronlantern-pua.github.io/AtmosQuant-Risk/) to see which costs move. Change the schedule to see how purchases and emissions move together.

<details>
<summary>View the hourly purchases and both schedules at 20 MW</summary>

[![Full dashboard with the 20 MW cap, hourly shortfall and both schedules](docs/dashboard-en.jpg)](docs/dashboard-en.jpg)

</details>

## How much room is left at 20 MW?

The two limits are CNY 300,000 for daily cost ES95 and 230 tCO₂e for daily emissions P95. Each has to hold across all five weather cases. The table uses seed 1729 and 1,000 paths per case.

| Schedule | Cap | Expected baseline cost | Highest ES95 | Highest emissions P95 | Binding issue |
| --- | ---: | ---: | ---: | ---: | --- |
| Original | 0 MW | ¥93,106.11 | ¥366,519.66 | 231.9579 t | Both limits |
| Original | 20 MW | ¥97,205.82 | ¥298,111.66 | 231.9579 t | Emissions |
| Shifted | 20 MW | ¥95,895.70 | ¥299,476.80 | 226.9979 t | ¥523.20 of cost headroom |

For each of three evening hours, participating customers move 4 MWh into a corresponding midday hour. The CNY 960 payment is already in the cash figures. The code checks customer permission and a protected load floor before it runs. The emissions estimate covers additional purchases only. The cap changes the bill and leaves those purchases unchanged.

## Would the same cap pass again?

Each cell counts how many of five simulations passed **both** limits at that fixed volume after the shift. Several volumes can pass in one run.

| Paths per weather case | Observations in the cost tail | 20 MW | 21 MW | 22 MW |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 50 | 1/5 | 1/5 | 5/5 |
| 10,000 | 500 | 0/5 | 4/5 | 5/5 |

At 10,000 paths, seed 1732 puts the 21 MW cost tail at ¥300,710.55, ¥710.55 over the limit. At 22 MW the largest ES across the five runs is ¥298,267.58. The seeds test simulation noise for one day. They say nothing about the frequency of real weather events.

[Run the five seeds in the browser](https://heronlantern-pua.github.io/AtmosQuant/#risk?case=joint&mw=21&plan=shifted&lang=en) or inspect the [20 rows](docs/stability.csv). The dashboard in this repository shows the single reference run, including an illustrative meter replay for the original schedule.

## Reproduce the figures

Place this repository next to [AtmosQuant](https://github.com/heronlantern-pua/AtmosQuant). From this directory run `python ../AtmosQuant/docs/build_results.py --risk . --check` to verify both README charts and the result page without network access.

Use Python 3.12 from the repository root. The default experiment uses only the standard library and bundled files.

```sh
python -m risk --meter examples/meter.csv --out runs/demo --check
python -m risk.stability > runs/sweep.csv
python -m unittest discover -s tests -v
```

Open `runs/demo/index.html`. Compare `runs/sweep.csv` with [the published results](docs/stability.csv). Use a fresh output directory for subsequent model runs. A tighter budget demonstrates the escalation rule.

```sh
python -m risk --carbon-budget 100 --out runs/tight --check
```

The last run writes its evidence and exits with code 3. No schedule qualifies. A passing schedule still goes to a human reviewer.

[Weather inputs](risk/weather.py) · [Settlement model](risk/engine.py) · [Plan comparison](risk/transition.py) · [Seed sweep](risk/stability.py) · [Meter replay](risk/replay.py) · [Assumptions and sources](docs/MODEL.md)

The example has no trading connection. A field trial would need actual contracts, dated forecasts, customer permissions, validated emission factors and metered outcomes for each schedule. It does not certify a reduction or a carbon-neutral operation.
