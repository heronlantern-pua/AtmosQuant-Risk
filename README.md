# AtmosQuant-Risk

[← AtmosQuant 总平台 · Weather & finance](https://heronlantern-pua.github.io/AtmosQuant/) · [Main repository](https://github.com/heronlantern-pua/AtmosQuant) · [Joint review guide](https://github.com/heronlantern-pua/AtmosQuant/blob/main/INTEGRATION.md)

Open the [20 MW stress test](https://heronlantern-pua.github.io/AtmosQuant-Risk/#case=joint&mw=20&plan=shifted&lang=en&view=esg). Switch the demand plan and follow **← Platform** to examine the same public case alongside the weather and the separate ETF study. The Python [bridge](https://github.com/heronlantern-pua/AtmosQuant/blob/main/bridge.py) imports this repository's simulation engine and builds a local SQLite review file.

从[天气页面](https://heronlantern-pua.github.io/AtmosQuant/)选择复合压力，再看电力风控与碳预算。两个演示之间只传递公开样例的情景、容量、用电方案、页面与语言。私有输入保留在本地。

**Weather-driven power procurement, carbon budgets and ESG controls in Python**

[Live demo](https://heronlantern-pua.github.io/AtmosQuant-Risk/) · [中文说明](docs/GUIDE-ZH.md) · [Model](docs/MODEL.md) · [Operating guide](docs/OPERATIONS.md) · [Tests](https://github.com/heronlantern-pua/AtmosQuant-Risk/actions/workflows/checks.yml)

A power retailer must decide how much of tomorrow's spot purchases to cover with a price cap. Can it also move flexible demand into lower-carbon hours without violating a customer agreement or a cost limit?

This companion to [AtmosQuant](https://github.com/heronlantern-pua/AtmosQuant) turns a weather forecast into an hourly shortfall, a distribution of procurement costs and a carbon budget check. The same simulated weather paths price both demand schedules and all 25 cap sizes. Every example uses **synthetic data**. The application has no order connection.

![Bilingual risk dashboard showing the combined stress test and ESG comparison](docs/dashboard-en.jpg)

## Try a decision

Open the [interactive dashboard](https://heronlantern-pua.github.io/AtmosQuant-Risk/) or double-click `index.html` after downloading the repository. Choose **EN** for English.

1. In **Combined**, compare no cap against 20 MW. Tail cost falls, but the original load plan still fails its carbon budget.
2. Select **Shift demand** and open **ESG**. Moving 12 MWh changes purchases and estimated emissions. The customer incentive is already in cash cost.
3. Reduce the slider to 19 MW. The cost limit fails. Changing the cap alone leaves emissions unchanged.

## What the experiment found

Daily cost ES95 is the average cost of the most expensive 5% of simulated days. Both limits must hold in all five weather cases. The public example uses 1,000 paths per case and seed 1729.

| Measure | Original, 0 MW | Original, 20 MW | Shifted, 20 MW |
|---|---:|---:|---:|
| Expected baseline cash cost, CNY | 93,106.11 | 97,205.82 | 95,895.70 |
| Worst daily ES95, CNY | 366,519.66 | 298,111.66 | 299,476.80 |
| Combined case probability of cost above CNY 300,000 | 46.9% | 1.7% | 2.0% |
| Worst daily emissions P95, tCO₂e | 231.96 | 231.96 | 227.00 |
| CNY 300,000 ES limit and 230 tCO₂e P95 budget | Both fail | Carbon fails | Pass for review |

**The tradeoff matters.** At the same 20 MW cap, moving demand from evening to midday cuts estimated emissions P95 by 4.96 tCO₂e. It also raises worst-case ES95 by CNY 1,365.14. When solar generation is weak, the additional midday purchases can be expensive.

**The exact size is sensitive to simulation noise.** Five seeds at 1,000 paths give shifted candidates of 20–22 MW. The 10,000-path run at the original seed gives 21 MW. See [the complete seed sweep](docs/stability.csv). These results demonstrate the decision process. They do not establish real-world savings or an optimal hedge.

## Reproduce locally

Python 3.12, standard library only. No network access or API key is required for the example.

```sh
python -m risk --meter examples/meter.csv --out runs/demo --check
python -m unittest discover -s tests -v
python -m risk --paths 10000 --out runs/large --check
```

Open `runs/demo/index.html`. Inspect `risk.json`, the hourly and capacity CSVs, `esg.csv` and the original-plan settlement replay. Each run writes to a fresh directory. To deliberately fail the carbon test, run `python -m risk --carbon-budget 100 --out runs/tight --check`. Expect an `ESCALATE` result and exit code 3.

## What connects weather, finance and ESG?

| Decision | Implementation |
|---|---|
| Forecast the hourly shortfall | [Weather adapter](risk/weather.py) and [physical balance](risk/engine.py) link temperature, wind and solar radiation to cooling and generation. |
| Price the downside | [Paired Monte Carlo simulation](risk/engine.py) compares hourly price caps under baseline, heat, low wind, low sun and combined stress. |
| Protect customers | [Schedule checks](risk/inputs.py) reject unbalanced transfers, consent overruns and protected-load violations. |
| Evaluate carbon alongside cash | [Joint screening](risk/transition.py) applies cost and emissions limits before ranking plans with a separate internal carbon price. |
| Review the decision | [Settlement replay](risk/replay.py) scores the frozen original schedule. [Sensitivity tests](risk/stability.py) repeat both arms across seeds. |

## Scope

Only additional grid purchases are in the emissions estimate. The example measures remaining exposure, with no offset credits or removal claims. It cannot establish corporate net zero, a verified reduction or an ESG rating. Before operational use, validate the local contracts, emission factors, customer consent, forecast errors and out-of-sample tail coverage.

See the [model specification and sources](docs/MODEL.md) for definitions and the [operating guide](docs/OPERATIONS.md) for private CSV inputs, optional forecast integration, reproducibility and escalation.
