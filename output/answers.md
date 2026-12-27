# Answer table

Run `sql/ledger.sql` in DuckDB first. The launch window is 28 September to 22 November 2026 IST. Q1, Q10 and Q11 use the full file.

| # | Question | Answer | Executable DuckDB SQL |
|---|---|---|---|
| Q1 | Clean deliveries across all 16 weeks | 316,981 delivered orders | `SELECT count(*) AS delivered FROM clean;` |
| Q2 | Net GMV since launch, ranked by city | 1. Bengaluru ₹32,123,771.74<br>2. Mumbai ₹29,164,027.49<br>3. Gurugram ₹17,017,372.66<br>4. Hyderabad ₹16,815,852.52 | `SELECT city, sum(gmv-refund) AS net_gmv FROM launch GROUP BY city ORDER BY net_gmv DESC;` |
| Q3 | Night share of deliveries since launch | 16.8904% | `SELECT 100.0 * countif(band='Night') / count(*) AS night_pct FROM launch;` |
| Q4 | Average order value | Night ₹475.08<br>Day ₹575.30 | `SELECT band, avg(gmv) AS aov FROM launch GROUP BY band ORDER BY band;` |
| Q5 | Delivered within promise | Night 80.3122%<br>Day 66.5840% | `SELECT band, 100.0 * countif(on_time) / count(*) AS on_time_pct FROM launch GROUP BY band ORDER BY band;` |
| Q6 | Contribution per order | Night −₹21.52<br>Day ₹97.17 | `SELECT band, sum(cm) / sum(n) AS cm_per_order FROM ledger GROUP BY band ORDER BY band;` |
| Q7 | Lowest night contribution per order | Hyderabad<br>−₹52.14 per order | `SELECT city, sum(cm) / sum(n) AS cm_per_order FROM ledger WHERE band='Night' GROUP BY city ORDER BY cm_per_order LIMIT 1;` |
| Q8 | Night repeat rate | 85.7159% of night buyers | `WITH buyers AS ( SELECT customer_id, count(*) AS n FROM launch WHERE band='Night' GROUP BY customer_id ) SELECT 100.0 * countif(n>=2) / count(*) AS repeat_pct FROM buyers;` |
| Q9 | Refunded GMV as a share of GMV | Night 2.7188%<br>Day 1.8104% | `SELECT band, 100.0 * sum(refund) / sum(gmv) AS refund_pct FROM launch GROUP BY band ORDER BY band;` |
| Q10 | Duplicate events removed | 3,702 rows | `SELECT count(*) - count(DISTINCT order_id) AS duplicates FROM raw;` |
| Q11 | Raw UTC timestamps | 102,224 rows | `SELECT countif(utc_stamp) AS utc_rows FROM raw;` |
| Q12 | Night orders per assigned user and lift | Free 0.746706<br>Control 0.650129<br>Lift +14.8550% | `WITH per_user AS ( SELECT a.experiment_group AS arm, a.customer_id, count(l.order_id) AS n FROM assignment a LEFT JOIN launch l ON a.customer_id=l.customer_id AND l.band='Night' GROUP BY 1,2 ), rates_by_arm AS ( SELECT avg(n) FILTER (arm='free_delivery') AS free_delivery, avg(n) FILTER (arm='control') AS control FROM per_user ) SELECT *, 100*(free_delivery/control-1) AS lift_pct FROM rates_by_arm;` |
