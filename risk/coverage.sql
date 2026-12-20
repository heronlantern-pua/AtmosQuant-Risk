-- DK1 daily procurement backtest. Energy costs are in EUR, carbon in tonnes.
CREATE TABLE schedule (
    period TEXT PRIMARY KEY,
    days INTEGER NOT NULL CHECK (days BETWEEN 28 AND 31),
    negative_hours INTEGER NOT NULL CHECK (negative_hours BETWEEN 0 AND 24 * days),
    co2_days INTEGER NOT NULL CHECK (co2_days BETWEEN 1 AND days),
    mean_cost REAL NOT NULL,
    mean_shifted REAL NOT NULL,
    mean_delta_eur REAL NOT NULL,
    cheaper_days INTEGER NOT NULL CHECK (cheaper_days BETWEEN 0 AND days),
    mean_delta_t REAL NOT NULL,
    lower_carbon_days INTEGER NOT NULL CHECK (lower_carbon_days BETWEEN 0 AND co2_days),
    both_days INTEGER NOT NULL CHECK (both_days BETWEEN 0 AND MIN(cheaper_days, lower_carbon_days))
) WITHOUT ROWID;

CREATE TABLE reserve (
    period TEXT NOT NULL REFERENCES schedule,
    lookback INTEGER NOT NULL CHECK (lookback IN (60, 360)),
    breaches INTEGER NOT NULL CHECK (breaches >= 0),
    mean_var REAL NOT NULL,
    mean_es REAL NOT NULL CHECK (mean_es >= mean_var),
    mean_loss REAL NOT NULL CHECK (mean_loss >= 0),
    PRIMARY KEY (period, lookback)
) WITHOUT ROWID;

-- Keep the carbon denominator separate. Missing intensity never implies zero.
CREATE VIEW annual_shift AS
SELECT SUBSTR(period,1,4) AS year, SUM(days) AS days, SUM(co2_days) AS co2_days,
       SUM(cheaper_days) AS cheaper_days, SUM(both_days) AS both_days,
       100.0 * SUM(both_days) / SUM(co2_days) AS both_pct,
       SUM(mean_delta_eur * days) / SUM(days) AS eur_per_day,
       SUM(mean_delta_t * co2_days) / SUM(co2_days) AS tonnes_per_complete_day
FROM schedule GROUP BY year;

CREATE VIEW monthly_risk AS
SELECT r.*, s.days, 100.0 * breaches / days AS breach_pct,
       100.0 * breaches / days - 5 AS gap_pp,
       ROW_NUMBER() OVER (PARTITION BY lookback
                          ORDER BY 1.0 * breaches / days DESC, period) AS severity_rank
FROM reserve r JOIN schedule s USING (period);

CREATE VIEW annual_risk AS
SELECT SUBSTR(period,1,4) AS year, lookback, SUM(days) AS days,
       SUM(breaches) AS breaches, 100.0 * SUM(breaches) / SUM(days) AS breach_pct,
       SUM(mean_loss * days) / SUM(days) AS pinball_eur,
       SUM(mean_var * days) / SUM(days) AS reserve_eur
FROM monthly_risk GROUP BY year, lookback;

-- Optional daily input. Preserve the gap between the delivery day and the
-- last admissible historical invoice, including across year boundaries.
CREATE TABLE delivery (
    day TEXT PRIMARY KEY,
    reserve_asof TEXT NOT NULL CHECK (reserve_asof < day),
    low_wind INTEGER NOT NULL CHECK (low_wind IN (0,1)),
    cost REAL NOT NULL,
    delta_eur REAL NOT NULL,
    delta_t REAL
) WITHOUT ROWID;

CREATE TABLE limit_test (
    day TEXT NOT NULL REFERENCES delivery,
    lookback INTEGER NOT NULL CHECK (lookback IN (60,360)),
    var95 REAL NOT NULL,
    es95 REAL NOT NULL CHECK (es95 >= var95),
    PRIMARY KEY (lookback, day)
) WITHOUT ROWID;

CREATE VIEW daily_risk AS
SELECT t.day, lookback, low_wind, cost, var95, es95,
       cost > var95 AS breached, MAX(cost - var95, 0) AS shortfall_eur
FROM limit_test t JOIN delivery USING (day);

-- Subtracting the row number gives the same key throughout a consecutive run.
CREATE VIEW breach_runs AS
WITH flagged AS (
    SELECT *, JULIANDAY(day) - ROW_NUMBER() OVER (PARTITION BY lookback ORDER BY day) AS episode
    FROM daily_risk WHERE breached
)
SELECT lookback, MIN(day) AS start_day, MAX(day) AS end_day, COUNT(*) AS days,
       SUM(low_wind) AS low_wind_days, ROUND(SUM(shortfall_eur), 2) AS shortfall_eur
FROM flagged GROUP BY lookback, episode;

CREATE VIEW daily_shift AS
SELECT day, low_wind, delta_eur, delta_t,
       CASE WHEN delta_t IS NULL THEN 'missing carbon'
            WHEN delta_eur < 0 AND delta_t < 0 THEN 'both lower'
            WHEN delta_eur < 0 THEN 'cost only'
            WHEN delta_t < 0 THEN 'carbon only'
            ELSE 'neither lower' END AS outcome
FROM delivery;
