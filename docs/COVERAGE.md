# When was the reserve too small?

The nominal breach rate is 5%. A lower 95th-quantile loss rewards a better balance between unnecessary reserves and underfunding. A low breach count alone can reflect a more expensive reserve.

| Year | Lookback | Breaches | Rate | Mean reserve (EUR) | Mean quantile loss (EUR) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2021 | 360 | 117/365 | 32.05% | 38,503 | 7,617 |
| 2021 | 60 | 66/365 | 18.08% | 50,108 | 4,971 |
| 2022 | 360 | 51/365 | 13.97% | 138,101 | 11,054 |
| 2022 | 60 | 56/365 | 15.34% | 163,690 | 12,546 |
| 2023 | 360 | 0/365 | 0.00% | 166,838 | 7,095 |
| 2023 | 60 | 29/365 | 7.95% | 87,714 | 4,101 |
| 2024 | 360 | 25/366 | 6.83% | 57,498 | 4,218 |
| 2024 | 60 | 39/366 | 10.66% | 53,161 | 4,244 |

## Months with the highest breach rates

The 360-day reserve was exceeded on 18 of 31 days in 2021-12 (58.06%).

The 60-day reserve was exceeded on 19 of 31 days in 2022-08 (61.29%).

Ties use the earlier month. The two reserve windows apply to the same daily bills.

## Shifting 12 MWh from evening to midday

Negative changes indicate savings or lower grid emissions. Costs include compensation on every test day. Carbon and joint outcomes use only complete days.

| Year | Cost change (EUR/day) | CO₂ change (t/complete day) | Both lower | Share |
| --- | ---: | ---: | ---: | ---: |
| 2021 | -123.98 | +0.0406 | 132/365 | 36.16% |
| 2022 | -858.37 | +0.1123 | 137/364 | 37.64% |
| 2023 | -423.07 | -0.0788 | 170/365 | 46.58% |
| 2024 | -458.41 | -0.0816 | 172/365 | 47.12% |

## Reproduce

Run `python -m risk.coverage` from the repository root. Open `runs/coverage/coverage.sqlite` and compare the two reserves on the same months.

```sql
SELECT a.period, a.breaches AS long_count, b.breaches AS short_count,
       ROUND(b.mean_loss - a.mean_loss, 2) AS short_minus_long_eur
FROM reserve a JOIN reserve b USING (period)
WHERE a.lookback = 360 AND b.lookback = 60
ORDER BY short_minus_long_eur, a.period LIMIT 5;
```

The optional daily audit also lists consecutive breach episodes and probabilities conditional on the preceding day. These are descriptive historical frequencies. Each portfolio is hypothetical.
