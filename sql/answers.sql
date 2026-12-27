-- Q1
SELECT count(*) AS delivered FROM clean;

-- Q2
SELECT city, sum(gmv-refund) AS net_gmv
FROM launch GROUP BY city ORDER BY net_gmv DESC;

-- Q3
SELECT 100.0 * countif(band='Night') / count(*) AS night_pct
FROM launch;

-- Q4
SELECT band, avg(gmv) AS aov
FROM launch GROUP BY band ORDER BY band;

-- Q5
SELECT band, 100.0 * countif(on_time) / count(*) AS on_time_pct
FROM launch GROUP BY band ORDER BY band;

-- Q6
SELECT band, sum(cm) / sum(n) AS cm_per_order
FROM ledger GROUP BY band ORDER BY band;

-- Q7
SELECT city, sum(cm) / sum(n) AS cm_per_order
FROM ledger WHERE band='Night'
GROUP BY city ORDER BY cm_per_order LIMIT 1;

-- Q8
WITH buyers AS (
  SELECT customer_id, count(*) AS n FROM launch
  WHERE band='Night' GROUP BY customer_id
)
SELECT 100.0 * countif(n>=2) / count(*) AS repeat_pct FROM buyers;

-- Q9
SELECT band, 100.0 * sum(refund) / sum(gmv) AS refund_pct
FROM launch GROUP BY band ORDER BY band;

-- Q10
SELECT count(*) - count(DISTINCT order_id) AS duplicates FROM raw;

-- Q11
SELECT countif(utc_stamp) AS utc_rows FROM raw;

-- Q12
WITH per_user AS (
  SELECT a.experiment_group AS arm, a.customer_id, count(l.order_id) AS n
  FROM assignment a LEFT JOIN launch l
    ON a.customer_id=l.customer_id AND l.band='Night'
  GROUP BY 1,2
), rates_by_arm AS (
  SELECT avg(n) FILTER (arm='free_delivery') AS free_delivery,
         avg(n) FILTER (arm='control') AS control FROM per_user
)
SELECT *, 100*(free_delivery/control-1) AS lift_pct FROM rates_by_arm;
