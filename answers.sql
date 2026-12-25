
-- Zippto Night Owl SQL (PostgreSQL)
-- Load source CSVs into tables named:
-- raw_orders, stores, cost_rider_by_hour, experiment_assignment.
-- All timestamps are normalized to IST before applying the 00:00-04:00 window.

CREATE TEMP VIEW dedup_orders AS
WITH parsed AS (
  SELECT *,
    CASE
      WHEN right(created_at,1) = 'Z'
        THEN (created_at::timestamptz AT TIME ZONE 'Asia/Kolkata')
      ELSE created_at::timestamp
    END AS created_ist,
    CASE WHEN lower(trim(city)) IN ('mumbai','bombay') THEN 'Mumbai'
         WHEN lower(trim(city)) IN ('bengaluru','bangalore','blr') THEN 'Bengaluru'
         WHEN lower(trim(city)) IN ('gurugram','gurgaon') THEN 'Gurugram'
         WHEN lower(trim(city)) IN ('hyderabad','hyd') THEN 'Hyderabad'
         ELSE trim(city) END AS city_clean,
    row_number() OVER (
      PARTITION BY order_id
      ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END
    ) AS rn
  FROM raw_orders
)
SELECT * FROM parsed WHERE rn=1;

CREATE TEMP VIEW clean_delivered AS
SELECT * FROM dedup_orders
WHERE coalesce(is_test,false)=false AND status='DELIVERED';

CREATE TEMP VIEW refund_by_order AS
SELECT regexp_replace(order_id, '-R$', '') AS base_order_id,
       sum(gmv) AS refund_gmv
FROM dedup_orders
WHERE coalesce(is_test,false)=false AND status='REFUNDED'
GROUP BY 1;

CREATE TEMP VIEW delivered_with_refunds AS
SELECT d.*,
       coalesce(r.refund_gmv,0) AS refund_gmv,
       d.gmv + coalesce(r.refund_gmv,0) AS net_gmv,
       extract(hour from d.created_ist)::int AS hour,
       (extract(hour from d.created_ist)::int BETWEEN 0 AND 3) AS is_night
FROM clean_delivered d
LEFT JOIN refund_by_order r ON r.base_order_id=d.order_id;

CREATE TEMP VIEW since_launch AS
SELECT d.*,
       c.rider_cost_per_order,
       0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
       (0.22 * (d.gmv - d.discount) + d.delivery_fee)
         - c.rider_cost_per_order - 7.0 AS pre_store_margin
FROM delivered_with_refunds d
JOIN cost_rider_by_hour c ON c.hour=d.hour
WHERE d.created_ist >= timestamp '2026-09-28 00:00:00';

CREATE TEMP VIEW night_store_nights AS
SELECT s.store_id, s.city,
       g.night_date::date AS night_date,
       2300.0 AS store_cost,
       count(o.order_id) AS night_orders
FROM stores s
CROSS JOIN generate_series(
  date '2026-09-28',
  (SELECT max(created_ist::date) FROM since_launch),
  interval '1 day'
) AS g(night_date)
LEFT JOIN since_launch o
  ON o.store_id=s.store_id
 AND o.created_ist::date=g.night_date::date
 AND o.is_night=true
WHERE s.night_enabled=true
GROUP BY s.store_id,s.city,g.night_date;

CREATE TEMP VIEW night_order_margin AS
SELECT o.*,
       CASE WHEN n.night_orders>0 THEN n.store_cost/n.night_orders ELSE 0 END AS store_cost_alloc,
       o.pre_store_margin -
         CASE WHEN n.night_orders>0 THEN n.store_cost/n.night_orders ELSE 0 END AS contribution_margin
FROM since_launch o
LEFT JOIN night_store_nights n
  ON n.store_id=o.store_id AND n.night_date=o.created_ist::date;

-- Q1: delivered orders after cleaning, all weeks.
SELECT count(*) AS clean_delivered_orders FROM clean_delivered;

-- Q2: net GMV by city since launch, ranked.
SELECT city_clean, sum(net_gmv) AS net_gmv
FROM since_launch
GROUP BY city_clean
ORDER BY net_gmv DESC;

-- Q3: night share since launch.
SELECT 100.0*count(*) FILTER (WHERE is_night)/count(*) AS night_share_pct
FROM since_launch;

-- Q4: AOV (GMV) for night and day.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       avg(gmv) AS aov
FROM since_launch GROUP BY 1;

-- Q5: on-time percentage.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       100.0*avg((delivered_minutes<=promised_minutes)::int) AS on_time_pct
FROM since_launch GROUP BY 1;

-- Q6: contribution margin/order. The night total subtracts every store-night,
-- including zero-order store-nights; the per-order allocation is used for drill-down.
SELECT 'Night' AS period,
       (sum(pre_store_margin) -
        (SELECT sum(store_cost) FROM night_store_nights))
        / count(*) AS contribution_margin_per_order
FROM since_launch WHERE is_night
UNION ALL
SELECT 'Day',
       avg(pre_store_margin)
FROM since_launch WHERE NOT is_night;

-- Q7: city with the most negative night contribution margin/order.
WITH night_margin AS (
  SELECT city_clean, sum(pre_store_margin) AS pre_store_total, count(*) AS night_orders
  FROM since_launch WHERE is_night GROUP BY city_clean
),
city_cost AS (
  SELECT city, sum(store_cost) AS store_cost_total
  FROM night_store_nights GROUP BY city
)
SELECT m.city_clean,
       (m.pre_store_total-coalesce(c.store_cost_total,0))/m.night_orders AS cm_per_night_order
FROM night_margin m
LEFT JOIN city_cost c ON c.city=m.city_clean
ORDER BY cm_per_night_order ASC;

-- Q8: night repeat rate.
WITH customer_night_orders AS (
  SELECT customer_id,count(*) AS n
  FROM since_launch WHERE is_night GROUP BY customer_id
)
SELECT 100.0*count(*) FILTER (WHERE n>=2)/count(*) AS night_repeat_rate_pct
FROM customer_night_orders;

-- Q9: refunded GMV as a share of GMV.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       100.0*abs(sum(refund_gmv))/sum(gmv) AS refund_rate_pct
FROM since_launch GROUP BY 1;

-- Q10: duplicate rows removed.
SELECT count(*)-count(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: raw UTC-stamped rows.
SELECT count(*) AS utc_stamped_raw_rows
FROM raw_orders WHERE right(created_at,1)='Z';

-- Q12: night orders per assigned user and lift.
WITH per_user AS (
  SELECT a.customer_id,a.experiment_group,count(o.order_id) AS night_orders
  FROM experiment_assignment a
  LEFT JOIN since_launch o
    ON o.customer_id=a.customer_id AND o.is_night
  GROUP BY a.customer_id,a.experiment_group
),
rates AS (
  SELECT experiment_group,avg(night_orders::numeric) AS orders_per_assigned_user
  FROM per_user GROUP BY experiment_group
)
SELECT
  max(orders_per_assigned_user) FILTER (WHERE experiment_group='free_delivery') AS free_delivery_orders_per_user,
  max(orders_per_assigned_user) FILTER (WHERE experiment_group='control') AS control_orders_per_user,
  100.0*(
    max(orders_per_assigned_user) FILTER (WHERE experiment_group='free_delivery')
    / max(orders_per_assigned_user) FILTER (WHERE experiment_group='control') - 1
  ) AS free_delivery_lift_pct
FROM rates;
