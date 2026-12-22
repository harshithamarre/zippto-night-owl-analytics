-- Zippto Night Owl: All 12 Business Questions (DuckDB SQL)
-- Definitions (from questions.md):
--   Night        = orders placed between 00:00:00 and 03:59:59 IST (04:00:00 is day)
--   Since launch = orders placed on or after 2026-09-28 00:00:00 IST (Weeks 9-16)
--   Cleaned data = deduplicated, test orders removed, city spellings normalized,
--                  timestamps converted to IST, refunds linked via parent_order_id
--   Delivered orders only for order-level metrics; refunds linked for net GMV & refund rate.

-- [Q1] How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM fct_delivered_orders;

-- [Q2] What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    ROUND(100.0 * SUM(net_gmv) / SUM(SUM(net_gmv)) OVER (), 2) AS net_gmv_share_pct
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY city
ORDER BY city_rank;

-- [Q3] What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_delivered_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM fct_delivered_orders
WHERE since_launch = TRUE;

-- [Q4] What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    day_night,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_after_refunds
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- [Q5] What is the on-time % (delivered within promised minutes) for night and day orders since launch?
SELECT
    day_night,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- [Q6] What is the contribution margin per order for night and day orders since launch?
-- Includes fixed night store cost (INR 2,300/store-night) from dim_store_nights spine
-- so zero-order store-nights are guaranteed to be included and fixed costs never double-counted.
WITH order_agg AS (
    SELECT
        day_night,
        is_night,
        COUNT(*) AS delivered_orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(variable_cm) AS total_variable_cm,
        SUM(refund_gmv) AS total_refund_gmv
    FROM fct_delivered_orders
    WHERE since_launch = TRUE
    GROUP BY day_night, is_night
),
fixed_cost AS (
    SELECT
        SUM(fixed_night_store_cost) AS total_night_store_cost
    FROM dim_store_nights
)
SELECT
    o.day_night,
    o.delivered_orders,
    ROUND(o.total_net_revenue, 2) AS total_net_revenue,
    ROUND(o.total_rider_cost, 2) AS total_rider_cost,
    ROUND(o.total_packaging_cost, 2) AS total_packaging_cost,
    ROUND(CASE WHEN o.is_night THEN f.total_night_store_cost ELSE 0.0 END, 2) AS total_night_store_cost,
    ROUND(o.total_variable_cm - CASE WHEN o.is_night THEN f.total_night_store_cost ELSE 0.0 END, 2) AS total_contribution_margin,
    ROUND((o.total_variable_cm - CASE WHEN o.is_night THEN f.total_night_store_cost ELSE 0.0 END) / o.delivered_orders, 2) AS cm_per_order,
    ROUND((o.total_variable_cm - 0.22 * o.total_refund_gmv - CASE WHEN o.is_night THEN f.total_night_store_cost ELSE 0.0 END) / o.delivered_orders, 2) AS cm_per_order_ref_adj
FROM order_agg o
CROSS JOIN fixed_cost f
ORDER BY o.is_night DESC;

-- [Q7] Which city has the most negative contribution margin per night order?
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(variable_cm) AS variable_cm,
        SUM(refund_gmv) AS refund_gmv
    FROM fct_delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
city_store_cost AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(fixed_night_store_cost) AS night_store_cost
    FROM dim_store_nights
    GROUP BY city
)
SELECT
    co.city,
    co.night_orders,
    cs.store_nights,
    ROUND(co.night_orders * 1.0 / cs.store_nights, 2) AS orders_per_store_night,
    ROUND(cs.night_store_cost / co.night_orders, 2) AS store_cost_per_order,
    ROUND((co.variable_cm - cs.night_store_cost) / co.night_orders, 2) AS cm_per_night_order,
    ROUND(co.variable_cm - cs.night_store_cost, 2) AS total_night_cm,
    ROUND((co.variable_cm - 0.22 * co.refund_gmv - cs.night_store_cost) / co.night_orders, 2) AS cm_per_night_order_ref_adj
FROM city_orders co
JOIN city_store_cost cs ON co.city = cs.city
ORDER BY cm_per_night_order ASC;

-- [Q8] What is the night repeat rate (customers with >=2 night orders / customers with >=1 night order)?
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM fct_delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- [Q9] What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?
SELECT
    day_night,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- [Q10] How many duplicate order rows were removed?
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- [Q11] How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_utc_rows,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS raw_rows_with_z_suffix,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM raw_orders), 2) AS pct_of_raw_rows
FROM raw_orders
WHERE source_system = 'legacy_pos';

-- [Q12] Experiment: night orders per assigned user (free_delivery vs control) since launch & % lift
WITH assigned AS (
    SELECT
        experiment_group,
        COUNT(DISTINCT customer_id) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
night_orders_grp AS (
    SELECT
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM dim_experiment e
    LEFT JOIN fct_delivered_orders o
        ON e.customer_id = o.customer_id
       AND o.since_launch = TRUE
       AND o.is_night = TRUE
    GROUP BY e.experiment_group
),
rates AS (
    SELECT
        a.experiment_group,
        a.assigned_users,
        n.night_orders,
        n.night_orders * 1.0 / a.assigned_users AS night_orders_per_user
    FROM assigned a
    JOIN night_orders_grp n ON a.experiment_group = n.experiment_group
)
SELECT
    t.assigned_users AS treatment_users,
    t.night_orders AS treatment_night_orders,
    ROUND(t.night_orders_per_user, 6) AS treatment_orders_per_user,
    c.assigned_users AS control_users,
    c.night_orders AS control_night_orders,
    ROUND(c.night_orders_per_user, 6) AS control_orders_per_user,
    ROUND(t.night_orders_per_user - c.night_orders_per_user, 6) AS abs_diff,
    ROUND(100.0 * (t.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user, 2) AS pct_lift
FROM rates t
CROSS JOIN rates c
WHERE t.experiment_group = 'free_delivery'
  AND c.experiment_group = 'control';
