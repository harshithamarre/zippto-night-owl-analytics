-- Zippto Night Owl: Experiment Analysis Queries (DuckDB SQL)
-- Randomization unit: customer_id (dim_experiment is authoritative)

-- 1. Randomization & balance check: group sizes and city distribution
SELECT
    e.experiment_group,
    c.city,
    COUNT(*) AS assigned_users,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY e.experiment_group), 2) AS pct_within_group
FROM dim_experiment e
JOIN dim_customers c ON e.customer_id = c.customer_id
GROUP BY e.experiment_group, c.city
ORDER BY c.city, e.experiment_group;

-- 2. Customer-level experiment dataset (pre-launch baseline + post-launch outcomes)
CREATE OR REPLACE VIEW vw_experiment_customer_metrics AS
WITH pre_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_orders,
        SUM(gmv) AS pre_gmv
    FROM fct_delivered_orders
    WHERE since_launch = FALSE
    GROUP BY customer_id
),
post_night AS (
    SELECT
        customer_id,
        COUNT(*) AS post_night_orders,
        SUM(gmv) AS post_night_gmv,
        SUM(refund_gmv) AS post_night_refund_gmv,
        SUM(net_revenue) AS post_night_net_revenue,
        SUM(variable_cm) AS post_night_variable_cm,
        SUM(contribution_margin) AS post_night_cm,
        SUM(delivery_fee) AS post_night_delivery_fee
    FROM fct_delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
),
post_day AS (
    SELECT
        customer_id,
        COUNT(*) AS post_day_orders,
        SUM(gmv) AS post_day_gmv,
        SUM(net_revenue) AS post_day_net_revenue,
        SUM(contribution_margin) AS post_day_cm
    FROM fct_delivered_orders
    WHERE since_launch = TRUE AND is_night = FALSE
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    c.city,
    c.signup_date,
    COALESCE(pre.pre_orders, 0) AS pre_orders,
    COALESCE(pre.pre_gmv, 0.0) AS pre_gmv,
    COALESCE(pn.post_night_orders, 0) AS post_night_orders,
    CASE WHEN COALESCE(pn.post_night_orders, 0) >= 1 THEN 1 ELSE 0 END AS night_converted,
    CASE WHEN COALESCE(pn.post_night_orders, 0) >= 2 THEN 1 ELSE 0 END AS night_repeat,
    COALESCE(pn.post_night_gmv, 0.0) AS post_night_gmv,
    COALESCE(pn.post_night_net_revenue, 0.0) AS post_night_net_revenue,
    COALESCE(pn.post_night_variable_cm, 0.0) AS post_night_variable_cm,
    COALESCE(pn.post_night_cm, 0.0) AS post_night_cm,
    COALESCE(pd.post_day_orders, 0) AS post_day_orders,
    COALESCE(pd.post_day_gmv, 0.0) AS post_day_gmv,
    COALESCE(pn.post_night_orders, 0) + COALESCE(pd.post_day_orders, 0) AS post_total_orders,
    COALESCE(pn.post_night_net_revenue, 0.0) + COALESCE(pd.post_day_net_revenue, 0.0) AS post_total_net_revenue,
    COALESCE(pn.post_night_cm, 0.0) + COALESCE(pd.post_day_cm, 0.0) AS post_total_cm
FROM dim_experiment e
JOIN dim_customers c ON e.customer_id = c.customer_id
LEFT JOIN pre_orders pre ON e.customer_id = pre.customer_id
LEFT JOIN post_night pn ON e.customer_id = pn.customer_id
LEFT JOIN post_day pd ON e.customer_id = pd.customer_id;

-- 3. Weekly novelty effect: night orders per assigned user by week & group
WITH grp_sizes AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
wk_orders AS (
    SELECT
        week_num,
        experiment_group,
        COUNT(*) AS night_orders,
        COUNT(DISTINCT customer_id) AS active_night_users,
        SUM(contribution_margin) AS night_cm
    FROM fct_delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY week_num, experiment_group
)
SELECT
    w.week_num,
    w.experiment_group,
    g.assigned_users,
    w.night_orders,
    w.active_night_users,
    ROUND(w.night_orders * 1.0 / g.assigned_users, 5) AS night_orders_per_user,
    ROUND(100.0 * w.active_night_users / g.assigned_users, 2) AS conversion_pct,
    ROUND(w.night_cm, 2) AS total_night_cm,
    ROUND(w.night_cm / w.night_orders, 2) AS cm_per_order
FROM wk_orders w
JOIN grp_sizes g ON w.experiment_group = g.experiment_group
ORDER BY w.week_num, w.experiment_group;
