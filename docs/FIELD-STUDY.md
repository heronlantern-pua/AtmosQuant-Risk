# How often would a power buyer run through its reserve?

[Interactive replay](https://heronlantern-pua.github.io/AtmosQuant-Risk/history.html?lang=en) · [48 monthly results](months.csv) · [Coverage and data checks](observed.json) · [Source adapters](../risk/observations.py) · [Scoring code](../risk/observed.py)

The reference simulation in this repository assumes one delivery day and a hypothetical CNY contract. Here the same shortfall calculation is applied to **52,608 consecutive hourly observations** in the western Danish bidding area (DK1), from 2019 to 2024 UTC. The two exercises use different currencies, dates and decision rules. No simulated Chinese price, contract premium or carbon factor enters this replay.

## The reserve missed the energy price shock

The buyer sets a daily reserve at the 95th percentile of historical bills. A calibrated estimate should be exceeded on roughly one day in twenty. From 2021 to 2024, a 360-day lookback gave **193 breaches in 1,461 days (13.21%)**. A 60-day lookback gave **190 (13.00%)**. Neither window provided adequate coverage.

| Delivery year | Days | Breaches, 360 d | Breaches, 60 d | Mean quantile loss, 360 d | Mean loss, 60 d |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2021 | 365 | 117 | 66 | €7,617 | €4,971 |
| 2022 | 365 | 51 | 56 | €11,054 | €12,546 |
| 2023 | 365 | 0 | 29 | €7,095 | €4,101 |
| 2024 | 366 | 25 | 39 | €4,218 | €4,244 |

In 2023 the long window produced no breaches. Its high reserves still incurred a quantile loss because they substantially exceeded many bills. Across all four years, mean loss fell from €7,493 to €6,464 with the shorter window. The short window did worse on this metric in 2022 and 2024.

**Timing.** Start scoring on 1 January 2021. For delivery day D take the last 360 or 60 daily costs through D−30 inclusive. Sort the observations. VaR95 uses the nearest rank. ES95 averages the largest 18 or 3 bills, respectively. A breach requires a bill strictly above VaR95. The quantile loss charges 0.95 times any shortfall in the reserve and 0.05 times any excess reserve. The [same tail function](../risk/engine.py) serves both this study and the one-day model. The 30-day reporting gap is a research assumption. Final settlements can be revised and the source contains no point-in-time archive of releases.

**Weather.** The 25th percentile of daily mean 10 m wind speed near Billund in 2019–2020 was 3.23 m/s. On 443 later days at or below that threshold the mean bill was €69,495. The other 1,018 days averaged €20,072. Low-wind days accounted for 150 of 193 long-window breaches. This retrospective split helps identify a concentration of risk. It does not provide a signal known before delivery or establish causality.

### Which days were more exposed under a shorter lookback?

| Wind group | Days | Above the 360-day reserve | Above the 60-day reserve | Change in count |
| --- | ---: | ---: | ---: | ---: |
| At or below 3.23 m/s | 443 | 150 (33.86%) | 164 (37.02%) | +14 |
| Above 3.23 m/s | 1,018 | 43 (4.22%) | 26 (2.55%) | −17 |
| All days | 1,461 | 193 (13.21%) | 190 (13.00%) | −3 |

Each percentage uses its own group size. The difference in counts is a net change. It does not identify which individual dates switched status. [Compare the two windows](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=en#power) or inspect the low and other groups in [observed.json](observed.json).

## A cheaper hour can carry more carbon

The portfolio represents 1% of regional gross consumption and 1% of reported wind and solar output. Each hour it buys the positive remaining gap at the day-ahead price. Surplus has no resale credit. Negative prices are retained, including 781 negative-price hours during testing. The calculation values realised quantities at reference prices. An actual retailer also faces imbalance costs, tariffs and contract terms.

A second schedule moves 4 MWh from each of 17:00, 18:00 and 19:00 UTC to 10:00, 11:00 and 12:00 UTC. Total demand stays constant. A 6 MWh hourly floor applies. Compensation of €8 per shifted MWh costs €96 each day. Both plans face the same price and output series. The schedule assumes that this flexibility exists. No actual customer's response, consent or payments were observed.

| Year | Mean change in daily bill | Mean change in kg CO₂/day | Days with both lower / complete days |
| --- | ---: | ---: | ---: |
| 2021 | −€123.98 | +40.58 | 132 / 365 |
| 2022 | −€858.37 | +112.27 | 137 / 364 |
| 2023 | −€423.07 | −78.77 | 170 / 365 |
| 2024 | −€458.41 | −81.59 | 172 / 365 |

Changes equal shifted minus original. Costs fell on 994 days. Emissions fell on 693 days. **Only 611 days improved on both measures** out of 1,459 days with complete carbon data. The mean daily change was −€465.95 across all test dates. Mean emissions changed by −1.96 kg CO₂ on complete dates, small relative to the annual differences. These are estimates for a hypothetical portfolio. They cannot verify avoided emissions or carbon neutrality.

## Sources, units and missing data

**Source: Energinet (www.energidataservice.dk).** [Energi Data Service terms](https://www.energidataservice.dk/terms-and-conditions) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The code filters DK1, joins by UTC hour and aggregates hourly observations to daily scenarios and monthly comparisons. No endorsement is implied.

- [Elspotprices](https://api.energidataservice.dk/meta/dataset/Elspotprices) gives hourly prices in EUR/MWh. [ProductionConsumptionSettlement](https://api.energidataservice.dk/meta/dataset/ProductionConsumptionSettlement) supplies gross consumption, four classes of wind output and three classes of solar production in MWh. Solar self-consumption is excluded from the generation sum. UTC days always contain 24 intervals. Local clock times shift with daylight saving.
- [DeclarationGridEmission](https://api.energidataservice.dk/meta/dataset/DeclarationGridEmission) supplies final grid-average `CO2PerkWh` using the 125% fuel allocation method. Multiply uncovered MWh by g CO₂/kWh and divide by 1,000 to obtain tonnes. These are average grid factors for CO₂ alone. They do not measure marginal grid emissions or an organisation's full inventory.
- The declaration filter leaves 23 missing hours on each of 15 and 30 December 2020, and one each on 1 January 2022 and 31 December 2024. The code keeps the cost record but excludes the whole day from carbon comparisons whenever any hour is missing. No zero filling.
- [Open-Meteo](https://open-meteo.com/) supplies ERA5 daily weather under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The nearest returned grid cell is 55.75° N, 9.25° E. The study groups dates using daily mean wind, a single-site proxy for the whole region.

## Run the full replay

Use Python 3.12 from a clean repository root. No additional packages are required. Only the first command uses the network. Respect the [API request limits](https://www.energidataservice.dk/guides/api-guides) and use the cache for repeats.

```sh
python -m risk.observed --fetch --check
python -m risk.observed --out runs/cached --check
python -m unittest discover -s tests
```

The command keeps responses in `runs/sources`, writes a private daily ledger to `runs/history/daily.csv` and regenerates `months.csv` and `observed.json`. A different source cache can be supplied via `--cache`. Use a new output directory for each run. If a provider revises history, `--check` stops on any change in normalized source hashes or aggregated results. Keep that output for inspection. Offline tests reconcile the public tables and exercise timing, carbon gaps, schedule conservation, prices below zero and upper-tail statistics.

The [ETF study](https://github.com/heronlantern-pua/AtmosQuant/blob/main/docs/LONG-RUN.md) uses a distinct calendar and market. No Danish observation is used to trade the Shenzhen weather signal.
