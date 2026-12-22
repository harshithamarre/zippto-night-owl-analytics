-- Zippto Night Owl: Data Quality Audit Queries (DuckDB)
-- Run against raw_* and cleaned analytical tables to verify every data quality check.

-- 1. Raw row count and unique order_id counts
SELECT
    COUNT(*) AS raw_total_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_id_rows
FROM raw_orders;

-- 2. Raw exact full-row duplicates vs cross-system / spelling duplicates
WITH dup_groups AS (
    SELECT
        order_id,
        COUNT(*) AS row_cnt,
        COUNT(DISTINCT city) AS n_city_spellings,
        COUNT(DISTINCT source_system) AS n_source_systems,
        COUNT(DISTINCT created_at) AS n_raw_timestamps
    FROM raw_orders
    GROUP BY order_id
    HAVING COUNT(*) > 1
)
SELECT
    COUNT(*) AS duplicate_order_id_groups,
    SUM(CASE WHEN n_city_spellings > 1 THEN 1 ELSE 0 END) AS groups_differing_in_city,
    SUM(CASE WHEN n_source_systems > 1 THEN 1 ELSE 0 END) AS groups_differing_in_source_system,
    SUM(CASE WHEN n_city_spellings = 1 AND n_source_systems = 1 AND n_raw_timestamps = 1 THEN 1 ELSE 0 END) AS exact_identical_groups
FROM dup_groups;

-- 3. Raw rows stamped in UTC (legacy_pos / ISO 'Z' timestamps)
SELECT
    source_system,
    COUNT(*) AS raw_row_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_share
FROM raw_orders
GROUP BY source_system
ORDER BY raw_row_count DESC;

-- 4. Raw city spelling variations
SELECT
    city AS raw_city,
    COUNT(*) AS raw_row_count
FROM raw_orders
GROUP BY city
ORDER BY raw_row_count DESC;

-- 5. Status x is_test breakdown in raw orders
SELECT
    status,
    is_test,
    COUNT(*) AS raw_row_count,
    MIN(gmv) AS min_gmv,
    MAX(gmv) AS max_gmv
FROM raw_orders
GROUP BY status, is_test
ORDER BY status, is_test;

-- 6. Missing values audit in raw_orders
SELECT
    SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) AS null_order_id,
    SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_customer_id,
    SUM(CASE WHEN store_id IS NULL THEN 1 ELSE 0 END) AS null_store_id,
    SUM(CASE WHEN rider_id IS NULL THEN 1 ELSE 0 END) AS null_rider_id,
    SUM(CASE WHEN city IS NULL THEN 1 ELSE 0 END) AS null_city,
    SUM(CASE WHEN created_at IS NULL THEN 1 ELSE 0 END) AS null_created_at,
    SUM(CASE WHEN gmv IS NULL THEN 1 ELSE 0 END) AS null_gmv,
    SUM(CASE WHEN promo_code IS NULL THEN 1 ELSE 0 END) AS null_promo_code,
    SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS null_delivered_minutes
FROM raw_orders;

-- 7. Duplicate counts by status (excess rows)
WITH ranked AS (
    SELECT
        order_id,
        status,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_system ASC) AS rn
    FROM raw_orders
)
SELECT
    status,
    COUNT(*) AS duplicate_rows_removed
FROM ranked
WHERE rn > 1
GROUP BY status
ORDER BY duplicate_rows_removed DESC;

-- 8. Refund linkage and timestamp offset check (clean_refunds vs clean_orders_all)
SELECT
    COUNT(*) AS total_refund_rows,
    COUNT(o.order_id) AS matched_parent_orders,
    SUM(CASE WHEN o.status = 'DELIVERED' THEN 1 ELSE 0 END) AS matched_delivered_parents,
    SUM(CASE WHEN o.is_test = TRUE THEN 1 ELSE 0 END) AS matched_test_parents,
    MIN(DATE_DIFF('minute', o.created_at_ist_naive, r.refund_created_at_ist_naive)) AS min_diff_minutes,
    MAX(DATE_DIFF('minute', o.created_at_ist_naive, r.refund_created_at_ist_naive)) AS max_diff_minutes
FROM clean_refunds r
LEFT JOIN clean_orders_all o
    ON r.parent_order_id = o.order_id;

-- 9. Post-cleaning integrity assertions
SELECT
    COUNT(*) AS fct_delivered_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    SUM(CASE WHEN is_night AND hour_ist NOT IN (0, 1, 2, 3) THEN 1 ELSE 0 END) AS invalid_night_flags,
    SUM(CASE WHEN (NOT is_night) AND hour_ist IN (0, 1, 2, 3) THEN 1 ELSE 0 END) AS invalid_day_flags,
    SUM(CASE WHEN gmv <= 0 THEN 1 ELSE 0 END) AS non_positive_gmv,
    SUM(CASE WHEN discount > gmv THEN 1 ELSE 0 END) AS discount_exceeds_gmv,
    SUM(CASE WHEN delivered_minutes IS NULL OR delivered_minutes <= 0 THEN 1 ELSE 0 END) AS invalid_delivery_minutes,
    SUM(CASE WHEN city NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad') THEN 1 ELSE 0 END) AS invalid_cities
FROM fct_delivered_orders;
