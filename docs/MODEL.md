# Model specification and boundaries

This page describes the synthetic CNY experiment. The separate [DK1 study](FIELD-STUDY.md) uses historical hourly measurements, EUR prices and grid emissions.

[Overview](../README.md) · [中文说明](GUIDE-ZH.md) · [Operations](OPERATIONS.md)

An electricity retailer has 24 hourly purchases to plan. The financial decision is one uniform hourly cap volume. The operating decision is whether to use a pre-approved demand schedule. Weather affects both decisions through the same physical balance. Each weather case has a conditional distribution. The model assigns no probability to the cases themselves.

## 1. Construct a common weather experiment

| Case | Temperature increment | 80 m wind multiplier | Irradiance multiplier |
|---|---:|---:|---:|
| Baseline | 0 °C | 1.00 | 1.00 |
| Heat | 3 °C | 1.00 | 1.00 |
| Low wind | 0 °C | 0.55 | 1.00 |
| Low sun | 0 °C | 1.00 | 0.35 |
| Combined | 3 °C | 0.55 | 0.35 |

Draw four independent stationary Gaussian AR(1) drivers. Each starts as a standard normal. At each following hour, update `z = 0.82 × z_prev + sqrt(1 − 0.82²) × innovation`. Innovations are independent standard normals. Restart the same random seed for each weather case and load plan. The same simulated day also prices every hedge size. This paired design isolates the change in the modeled action.

For hourly input `T0, W0, G0` and case adjustments `d, w, g`, simulate

```text
T = T0 + d + 1.25 z1
W = max(0, W0 × w + 1.1 z2)
G = G0 × g × max(0, 1 + 0.22 z3)
```

The drivers preserve serial dependence within an error series. Cross-variable dependence enters through the joint stress case and the price equation. There is no fitted joint weather distribution. A unit test checks that removing weather exposure makes the baseline and joint cases coincide under common draws.

## 2. Convert weather to a purchase and price

- Cooling adds 1.5 MW per degree above 26 °C to the hourly base demand.
- Wind generation has 24 MW nameplate capacity. Its share is zero below 3 m/s and at or above 25 m/s. It rises as `(W³ − 27) / (12³ − 27)` up to rated speed, then stays at one.
- PV has 18 MW nameplate capacity. Clip `G / 1000 × (1 − 0.004 × max(T − 25, 0))` to [0, 1] to obtain its production share.
- Take the positive part of load minus contracted firm supply, wind and PV. Each interval lasts one hour, so the numerical MW gap equals purchased MWh. Surplus has zero resale credit.

Let `R` be the gap from the original point forecast without random errors, `U` the simulated gap before shifting demand and `P0` the supplied hourly reference price. The synthetic price model uses `P = clip(P0 + 16 × (U − R) + 58 z4, 0, 2000)` in CNY/MWh. The retailer is a price taker. Its own shift changes the final gap `Q` but keeps that simulated wholesale price fixed. This distinction prevents the retailer from creating a modeled price benefit by moving its own load.

## 3. Keep hedge cash flows separate from carbon

For capacity `q` from 0 through 24 MW in integer steps, daily cash cost is

```text
C(q) = sum over hours [
         Q × P − min(q, Q) × max(P − K, 0) + q × F
       ] + incentive × moved_MWh
```

The hypothetical cap has a strike `K = 560` CNY/MWh and hourly fee `F = 27` CNY per MW. Pay the fee even on unused volume. A 20 MW cap costs CNY 12,960 per day in gross fees. When Q is 9 MWh, P is 800 and q is 4 MW, the hour costs `5 × 800 + 4 × 560 + 4 × 27 = 6,348` CNY before any shift incentive. The cap covers actual volume only. Fixed procurement costs and retail revenues are outside this incremental cash flow.

Round each daily cost to cents. For N divisible by 20 and sorted costs in ascending order, VaR95 is the observation at rank 0.95N (one-based). Expected Shortfall (ES95) is the mean of the largest N/20 values, taking exactly that many even with ties. The breach rate counts daily values strictly above the reference limit. It differs from the ES constraint. Monetary comparisons in the policy use values rounded to cents.

## 4. Evaluate the transition plan

**Environment.** Multiply each hourly positive gap by its illustrative grid factor in tCO₂e/MWh, then sum within each simulated day. Estimate the mean and daily P95 from those totals. Never sum 24 hourly percentiles. The shadow price of CNY 95/tCO₂e enters the internal ranking only. It is neither a traded allowance quote nor a charge on the cash ledger.

**Social safeguards.** Shift 4 MW out of each hour starting at 18, 19 and 20 into each hour starting at 11, 12 and 13. The full day must conserve energy. Both directions must stay within the input consent limits. Even before cooling, load after withdrawals must cover the hourly protected floor. Pay CNY 80 per transferred MWh once, for a total of CNY 960. The demonstration uses aggregate synthetic limits. A deployment must verify enrollment, process constraints, actual delivery and compensation independently.

**Governance.** For each load plan select the lowest baseline expected cost among capacities for which every case has ES95 ≤ CNY 300,000. Ties favor smaller capacities. Require the highest case P95 for daily emissions to be ≤ 230 tCO₂e as well. The cap cannot affect emissions. Rank surviving load plans by baseline expected cash cost plus baseline mean emissions multiplied by the internal carbon price. A tie favors the smaller cap, then the original plan. The output is `REVIEW` for a candidate and `ESCALATE` when none qualifies. No trade or load control is executed.

## 5. Interpret the evidence

In the bundled experiment, evening factors sum to 2.11 and the three midday factors sum to 0.87 tCO₂e/MWh. Where all six hours still have a positive gap, the expected arithmetic difference is `4 × (2.11 − 0.87) = 4.96` tCO₂e. At hours with excess generation the gap clips to zero. This is why the mean difference can vary between weather cases.

At 20 MW, shifting reduces expected baseline cash cost by CNY 1,310.12, including the incentive. Under combined stress it **raises** ES95 by CNY 1,365.14. In that case weak solar and strong cooling make midday purchases expensive. The largest mean hourly gap still occurs at 16:00. Treat this as a tradeoff, not a blanket improvement.

[Repetitions](stability.csv) show sensitivity to the tail sample. With 1,000 paths, ES uses just 50 costly observations. Only one of five seeds accepts 20 MW for the shifted plan. With seed 1729 and 10,000 paths, 20 MW exceeds the cost ceiling by CNY 1,410.34 and 21 MW passes. The sweep repeats seeds 1729 through 1733 at both sizes. Each longer run shares its first 1,000 paths with its shorter counterpart. At 10,000 paths per case, the shifted 21 MW cap clears both limits for four seeds. The exception is seed 1732, with cost ES95 of CNY 300,710.55. At 22 MW, all five clear both limits. In the CSV, `passes_at_22` tests this fixed volume, while `cost_candidate_mw` reports the least expensive eligible volume under the cost rule alone. Neither is an estimate of out-of-sample accuracy.

## 6. Carbon boundary and deployment limits

Only emissions associated with incremental purchases are estimated. The model omits contractual supply emissions, network losses, life-cycle emissions, customer-level attribution, carbon removals and offsets. Hourly attribution factors are synthetic. They do not establish a causal change in system-wide emissions. A budget pass is a step in transition planning. No neutrality, corporate inventory, ESG rating or verified reduction is claimed.

The GHG Protocol guidance discusses generation of power bought for resale to end users under Scope 3 category 3 for energy retailers. The accounting boundary depends on actual arrangements. This exercise cannot supply a complete inventory. Governance here means that decision rules, limits and review outputs are explicit. There is no assertion of IFRS compliance.

Before use, estimate parameters from archived forecasts and actually available prices, model dependence and scarcity events, handle negative prices where relevant, validate the physical portfolio, and obtain current contract terms and emissions factors. Use rolling forecast cutoffs to measure gap error, quantile coverage, exception clustering, tail severity and compensation delivery. Set uncertainty buffers before reviewing held-out results. Single-day synthetic replay cannot support a claim of trading performance.

### Reference material

- [GHG Protocol, Scope 3 calculation guidance, chapter 3](https://ghgprotocol.org/sites/default/files/2022-12/Chapter3.pdf) for electricity purchased for resale.
- [IFRS Foundation, IFRS S2](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s2-climate-related-disclosures/) for the distinction between governance, risk management, metrics and targets.
- [Science Based Targets initiative, Corporate Net-Zero Standard](https://sciencebasedtargets.org/net-zero) for the distinction between emissions reductions and a net-zero claim.
- [Open-Meteo forecast variables](https://open-meteo.com/en/docs) for the optional interval alignment. No live weather readings enter the bundled example.
