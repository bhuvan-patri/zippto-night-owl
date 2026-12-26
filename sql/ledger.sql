-- DuckDB, run from the project root. Keep timestamps as strings until the zone is explicit.
CREATE OR REPLACE TABLE raw AS
SELECT *, row_number() over () AS line_no, ends_with(created_at,'Z') AS utc_stamp
FROM read_csv('tmp/raw/orders.csv', types={'created_at':'VARCHAR','gmv':'DECIMAL(12,2)',
       'discount':'DECIMAL(12,2)','delivery_fee':'DECIMAL(12,2)'},parallel=false);
CREATE OR REPLACE TABLE stores AS FROM read_csv('tmp/raw/stores.csv');
CREATE OR REPLACE TABLE users AS FROM read_csv('tmp/raw/customers.csv');
CREATE OR REPLACE TABLE riders AS FROM read_csv('tmp/raw/riders.csv');
CREATE OR REPLACE TABLE assignment AS FROM read_csv('tmp/raw/experiment_assignment.csv');
CREATE OR REPLACE TABLE rates AS FROM read_csv('tmp/raw/cost_rider_by_hour.csv');
CREATE OR REPLACE TABLE costs AS
SELECT gross_margin_on_goods::DECIMAL(4,2) AS take_rate,
       packaging_cost_per_order::INT AS pack,
       night_store_cost_per_store_per_night_inr::INT AS nightly
FROM read_json_auto('tmp/raw/cost_sheet.json');

-- Drop representation differences before asserting that the event ID is unambiguous.
CREATE OR REPLACE TABLE canonical AS
SELECT r.* EXCLUDE(city,source_system,created_at,utc_stamp,line_no), s.city,
       replace(rtrim(created_at,'Z'),'T',' ')::TIMESTAMP
       + CASE WHEN utc_stamp THEN INTERVAL '330 minutes' ELSE INTERVAL '0 minutes' END AS ts,
       r.line_no
FROM raw r LEFT JOIN stores s USING(store_id);
CREATE OR REPLACE TABLE events AS
SELECT * FROM canonical QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY line_no)=1;

CREATE OR REPLACE TABLE delivered AS
WITH refunds AS (
    SELECT regexp_replace(order_id,'-R$','') AS order_id, -sum(gmv) AS refund
    FROM events WHERE status='REFUNDED' AND NOT is_test GROUP BY 1
), sales AS (
    SELECT e.*, ts::DATE AS dt, hour(ts) AS hr,
           if(hour(ts)<4,'Night','Day') AS band,
           date_trunc('week',ts)::DATE AS monday,
           ts >= TIMESTAMP '2026-09-28' AS post,
           (delivered_minutes <= promised_minutes) AS on_time,
           coalesce(refund,0) AS refund, experiment_group
    FROM events e LEFT JOIN refunds USING(order_id)
    LEFT JOIN assignment USING(customer_id)
    WHERE status='DELIVERED' AND NOT is_test
)
SELECT sales.*, take_rate*(gmv-discount) + delivery_fee AS revenue,
       rider_cost_per_order::INT AS rider, pack,
       revenue - rider - pack AS variable_cm
FROM sales LEFT JOIN rates ON sales.hr=rates.hour CROSS JOIN costs;

-- Enumerate the whole open schedule. An empty night still has a bill.
CREATE OR REPLACE TABLE calendar AS
WITH span AS (
    SELECT unnest(generate_series(DATE '2026-09-28',max(dt),INTERVAL '1 day'))::DATE AS dt
    FROM delivered
), counts AS (
    SELECT store_id,dt,count(*) AS orders FROM delivered
    WHERE post AND band='Night' GROUP BY 1,2
)
SELECT s.city,s.store_id,d.dt,coalesce(c.orders,0) AS orders,nightly
FROM stores s CROSS JOIN span d CROSS JOIN costs
LEFT JOIN counts c ON c.store_id=s.store_id AND c.dt=d.dt
WHERE night_enabled;

CREATE OR REPLACE TABLE clean AS
SELECT d.*, coalesce(c.nightly/c.orders,0) AS store_cost,
       variable_cm-store_cost AS cm
FROM delivered d LEFT JOIN calendar c
ON d.store_id=c.store_id AND d.dt=c.dt AND d.band='Night';
CREATE OR REPLACE VIEW launch AS SELECT * FROM clean WHERE post;

-- Cost-only entries preserve total expense without inventing deliveries.
CREATE OR REPLACE VIEW ledger AS
SELECT city,store_id,dt,band,experiment_group,1 AS n,gmv,discount,delivery_fee,
       refund,revenue,rider,pack,variable_cm,store_cost,cm
FROM launch
UNION ALL
SELECT city,store_id,dt,'Night',NULL,0,0,0,0,0,0,0,0,0,nightly,-nightly
FROM calendar WHERE orders=0;

COPY (SELECT customer_id, order_id, city, store_id, ts, band, experiment_group,
      gmv::DOUBLE AS gmv, discount::DOUBLE AS discount, delivery_fee::DOUBLE AS delivery_fee,
      refund::DOUBLE AS refund, variable_cm::DOUBLE AS variable_cm, store_cost, cm, on_time
      FROM clean ORDER BY order_id) TO 'tmp/clean.parquet' (FORMAT PARQUET);
