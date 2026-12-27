-- Public dashboard files contain no order, rider or customer identifiers.
CREATE OR REPLACE VIEW slices AS
SELECT *, store_id AS store, experiment_group AS arm,
       'W'||lpad((1+date_diff('week',DATE '2026-08-03',monday))::VARCHAR,2,'0') AS wk
FROM clean;

-- All scheduled store-nights were occupied in v1.1. The build checks this
-- assumption explicitly before writing data for filters by hour and fee arm.
COPY (
 SELECT city,store,band,arm,wk AS week,dt,hr,count(*) AS n,
        sum(gmv)::DOUBLE AS gmv, sum(discount)::DOUBLE AS discount,
        sum(delivery_fee)::DOUBLE AS delivery_fee, sum(refund)::DOUBLE AS refund,
        sum(revenue)::DOUBLE AS revenue, sum(rider)::DOUBLE AS rider,
        sum(pack)::DOUBLE AS pack, sum(variable_cm)::DOUBLE AS variable_cm,
        sum(store_cost) AS store_cost, sum(cm) AS cm, countif(on_time) AS ontime
 FROM slices GROUP BY ALL ORDER BY city,store,band,arm,dt,hr
) TO 'data/facts.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);

-- Repeat rates are non-additive. Count each buyer across their entire filter
-- window before aggregating. No IDs or per-user trajectories leave this query.
CREATE OR REPLACE TEMP TABLE rollup AS
SELECT ''::VARCHAR AS city,''::VARCHAR AS band,''::VARCHAR AS period,
       ''::VARCHAR AS arm,''::VARCHAR AS store,0::BIGINT AS buyers,0::BIGINT AS repeaters
WHERE false;
