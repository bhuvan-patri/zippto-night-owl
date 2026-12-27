-- All checks operate at the grain named in the output.
SELECT
  (SELECT count(*) FROM raw) AS raw_rows,
  (SELECT count(*) FROM raw WHERE utc_stamp) AS utc_rows,
  (SELECT count(*) FROM raw WHERE utc_stamp != (source_system='legacy_pos')) AS zone_mismatch,
  (SELECT count(*) FROM raw r JOIN stores s USING(store_id) WHERE r.city!=s.city) AS aliases_raw,
  (SELECT count(*) FROM clean c JOIN raw r USING(line_no) WHERE r.city!=c.city) AS aliases_clean,
  (SELECT count(*) FROM raw WHERE is_test) AS tests_raw,
  (SELECT count(*) FROM raw WHERE status='CANCELLED') AS cancellations_raw,
  (SELECT count(*) FROM raw WHERE status='REFUNDED') AS refunds_raw,
  (SELECT count(*) FROM raw)-(SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE(line_no) FROM raw)) AS exact_duplicates,
  (SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE(line_no) FROM canonical))
        -(SELECT count(*) FROM events) AS conflicting_ids,
  (SELECT count(*) FROM events) AS unique_events,
  (SELECT countif(is_test) FROM events) AS tests,
  (SELECT countif(status='CANCELLED' AND NOT is_test) FROM events) AS cancellations,
  (SELECT countif(status='REFUNDED' AND NOT is_test) FROM events) AS refunds,
  (SELECT count(*) FROM clean) AS delivered,
  (SELECT count(*) FROM launch) AS launch_orders,
  (SELECT count(*) FROM launch WHERE band='Night') AS night_orders,
  (SELECT count(*) FROM calendar) AS store_nights,
  (SELECT count(*) FROM calendar WHERE orders=0) AS empty_nights,
  (SELECT sum(nightly) FROM calendar) AS fixed,
  (SELECT count(*) FROM clean c JOIN raw r USING(line_no)
     WHERE (hour(c.ts)<4) != (hour(c.ts - if(r.utc_stamp,INTERVAL '330 minutes',INTERVAL '0 minutes'))<4)) AS band_flips,
  (SELECT count(*) FROM clean c JOIN raw r USING(line_no)
     WHERE r.utc_stamp AND c.post AND c.ts-INTERVAL '330 minutes'<TIMESTAMP '2026-09-28') AS launch_flips,
  (SELECT count(*) FROM clean c JOIN raw r USING(line_no)
     WHERE hour(c.ts-if(r.utc_stamp,INTERVAL '330 minutes',INTERVAL '0 minutes'))<4
       AND c.ts-if(r.utc_stamp,INTERVAL '330 minutes',INTERVAL '0 minutes')>=TIMESTAMP '2026-09-28') AS unshifted_nights,
  (SELECT count(*) FROM events r LEFT JOIN clean c ON r.order_id=c.order_id||'-R'
     WHERE r.status='REFUNDED' AND (c.order_id IS NULL OR r.customer_id!=c.customer_id
      OR r.store_id!=c.store_id OR r.gmv>=0 OR abs(r.gmv)>c.gmv)) AS invalid_refunds,
  (SELECT count(*) FROM launch WHERE refund>0) AS refunded_post,
  (SELECT count(*) FROM events r JOIN launch c ON r.order_id=c.order_id||'-R'
      WHERE (hour(r.ts)<4)!=(c.band='Night')) AS refund_flips,
  (SELECT count(*) FROM events r JOIN clean c ON r.order_id=c.order_id||'-R'
      WHERE r.ts>=TIMESTAMP '2026-09-28' AND NOT c.post) AS prelaunch_refunds_posted_late,
  (SELECT count(*) FROM events r WHERE status='REFUNDED' AND r.ts>=TIMESTAMP '2026-11-23') AS after_window,
  (SELECT count(*) FROM clean c LEFT JOIN users u USING(customer_id)
    LEFT JOIN riders r USING(rider_id) LEFT JOIN stores s USING(store_id)
    WHERE c.city IS NULL OR u.city IS DISTINCT FROM c.city OR r.city IS DISTINCT FROM c.city
    OR c.dt<u.signup_date OR c.experiment_group IS NULL OR c.rider IS NULL OR c.on_time IS NULL
    OR c.discount<0 OR c.gmv<=0 OR c.discount>c.gmv OR c.delivery_fee<0
    OR (c.band='Night' AND (NOT c.post OR NOT s.night_enabled))) AS invalid_deliveries;
