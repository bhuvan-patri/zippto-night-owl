INSERT INTO rollup
WITH customer_counts AS (
  SELECT customer_id,city,store,band,arm,count(*) AS orders
  FROM slices WHERE {window}
  GROUP BY customer_id,ROLLUP(city,store),CUBE(band,arm)
)
SELECT coalesce(city,'All'),coalesce(band,'All'),'{period}',
       coalesce(arm,'All'),coalesce(store,'All'),count(*),countif(orders>=2)
FROM customer_counts GROUP BY ALL;
