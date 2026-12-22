-- Zippto Night Owl Analytical Warehouse Schema (DuckDB)
-- Preserves untouched raw_* tables and creates canonical cleaned star schema.

-- =============================================================================
-- 1. DIMENSION TABLES
-- =============================================================================

CREATE OR REPLACE TABLE dim_customers AS
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(city) AS city,
    CAST(signup_date AS DATE) AS signup_date
FROM raw_customers;

CREATE OR REPLACE TABLE dim_stores AS
SELECT
    TRIM(store_id) AS store_id,
    TRIM(city) AS city,
    CAST(night_enabled AS BOOLEAN) AS night_enabled
FROM raw_stores;

CREATE OR REPLACE TABLE dim_riders AS
SELECT
    TRIM(rider_id) AS rider_id,
    TRIM(city) AS city
FROM raw_riders;

CREATE OR REPLACE TABLE dim_experiment AS
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(experiment_group) AS experiment_group,
    CAST(assigned_at AS DATE) AS assigned_at
FROM raw_experiment_assignment;

CREATE OR REPLACE TABLE dim_cost_rider_by_hour AS
SELECT
    CAST(hour AS INTEGER) AS hour,
    CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM raw_cost_rider_by_hour;

CREATE OR REPLACE TABLE dim_cost_sheet AS
SELECT * FROM raw_cost_sheet;

-- =============================================================================
-- 2. STORE-NIGHT SPINE (Guarantees zero-order store-nights are included)
-- =============================================================================
-- 16 night-enabled stores x 56 calendar nights (2026-09-28 .. 2026-11-22) = 896 store-nights
-- Fixed night store cost per store-night = INR 2,300 -> Total INR 2,060,800

CREATE OR REPLACE TABLE dim_store_nights AS
WITH date_spine AS (
    SELECT CAST(d AS DATE) AS order_date_ist
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT store_id, city
    FROM dim_stores
    WHERE night_enabled = TRUE
),
night_orders_agg AS (
    SELECT
        store_id,
        order_date_ist,
        COUNT(*) AS delivered_night_orders,
        SUM(gmv) AS night_gmv,
        SUM(refund_gmv) AS night_refund_gmv,
        SUM(discount) AS night_discount,
        SUM(delivery_fee) AS night_delivery_fee,
        SUM(net_revenue) AS night_net_revenue,
        SUM(rider_cost) AS night_rider_cost,
        SUM(packaging_cost) AS night_packaging_cost,
        SUM(variable_cm) AS night_variable_cm
    FROM fct_delivered_orders
    WHERE is_night = TRUE AND since_launch = TRUE
    GROUP BY store_id, order_date_ist
)
SELECT
    ns.store_id,
    ns.city,
    ds.order_date_ist,
    CAST(FLOOR(DATE_DIFF('day', DATE '2026-08-03', ds.order_date_ist) / 7) + 1 AS INTEGER) AS week_num,
    COALESCE(noa.delivered_night_orders, 0) AS delivered_night_orders,
    (COALESCE(noa.delivered_night_orders, 0) = 0) AS is_zero_order_store_night,
    c.night_store_cost_per_store_per_night_inr AS fixed_night_store_cost,
    CASE
        WHEN COALESCE(noa.delivered_night_orders, 0) > 0
        THEN c.night_store_cost_per_store_per_night_inr / noa.delivered_night_orders
        ELSE NULL
    END AS allocated_store_cost_per_order,
    COALESCE(noa.night_gmv, 0.0) AS night_gmv,
    COALESCE(noa.night_refund_gmv, 0.0) AS night_refund_gmv,
    COALESCE(noa.night_discount, 0.0) AS night_discount,
    COALESCE(noa.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(noa.night_net_revenue, 0.0) AS night_net_revenue,
    COALESCE(noa.night_rider_cost, 0.0) AS night_rider_cost,
    COALESCE(noa.night_packaging_cost, 0.0) AS night_packaging_cost,
    COALESCE(noa.night_variable_cm, 0.0) AS night_variable_cm,
    COALESCE(noa.night_variable_cm, 0.0) - c.night_store_cost_per_store_per_night_inr AS store_night_cm,
    COALESCE(noa.night_variable_cm, 0.0)
        - (0.22 * COALESCE(noa.night_refund_gmv, 0.0))
        - c.night_store_cost_per_store_per_night_inr AS store_night_cm_ref_adj
FROM night_stores ns
CROSS JOIN date_spine ds
CROSS JOIN dim_cost_sheet c
LEFT JOIN night_orders_agg noa
    ON ns.store_id = noa.store_id
   AND ds.order_date_ist = noa.order_date_ist
ORDER BY ns.city, ns.store_id, ds.order_date_ist;
