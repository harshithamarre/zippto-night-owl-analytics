-- Zippto Night Owl: Unit Economics Queries (DuckDB SQL)
-- All calculations cover Post-Launch (Weeks 9-16: 2026-09-28 .. 2026-11-22 IST)
-- unless explicitly labeled Pre-Launch.

-- 1. Full P&L waterfall: Night vs Day
SELECT
    day_night,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(discount), 2) AS discount,
    ROUND(SUM(refund_gmv), 2) AS refunds,
    ROUND(SUM(delivery_fee), 2) AS delivery_fee,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_alloc), 2) AS night_store_cost,
    ROUND(SUM(total_cost), 2) AS total_cost,
    ROUND(SUM(variable_cm), 2) AS variable_cm,
    ROUND(SUM(contribution_margin), 2) AS contribution_margin,
    ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(AVG(contribution_margin_ref_adj), 2) AS cm_per_order_ref_adj
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- 2. Contribution margin by hour of day (since launch)
SELECT
    hour_ist,
    day_night,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov,
    ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
    ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
    ROUND(AVG(packaging_cost), 2) AS pkg_cost_per_order,
    ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY hour_ist, day_night
ORDER BY hour_ist;

-- 3. Store-level night economics (using dim_store_nights spine)
SELECT
    sn.city,
    sn.store_id,
    COUNT(*) AS store_nights,
    SUM(CASE WHEN sn.is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights,
    SUM(sn.delivered_night_orders) AS night_orders,
    ROUND(SUM(sn.delivered_night_orders) * 1.0 / COUNT(*), 2) AS avg_orders_per_night,
    ROUND(SUM(sn.night_net_revenue), 2) AS net_revenue,
    ROUND(SUM(sn.night_rider_cost), 2) AS rider_cost,
    ROUND(SUM(sn.night_packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(sn.fixed_night_store_cost), 2) AS fixed_store_cost,
    ROUND(SUM(sn.night_variable_cm), 2) AS variable_cm,
    ROUND(SUM(sn.store_night_cm), 2) AS total_cm,
    ROUND(SUM(sn.store_night_cm) / NULLIF(SUM(sn.delivered_night_orders), 0), 2) AS cm_per_order,
    ROUND(SUM(sn.store_night_cm_ref_adj) / NULLIF(SUM(sn.delivered_night_orders), 0), 2) AS cm_per_order_ref_adj
FROM dim_store_nights sn
GROUP BY sn.city, sn.store_id
ORDER BY total_cm ASC;

-- 4. Night unit economics by city x experiment group (critical counterfactual!)
SELECT
    city,
    experiment_group,
    COUNT(*) AS night_orders,
    ROUND(AVG(gmv), 2) AS aov,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
    ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
    ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM fct_delivered_orders
WHERE since_launch = TRUE AND is_night = TRUE
GROUP BY city, experiment_group
ORDER BY city, experiment_group;

-- 5. Weekly unit economics trend (Night vs Day, since launch)
SELECT
    week_num,
    day_night,
    COUNT(*) AS orders,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(total_cost), 2) AS total_cost,
    ROUND(SUM(contribution_margin), 2) AS total_cm,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY week_num, day_night
ORDER BY week_num, day_night DESC;
