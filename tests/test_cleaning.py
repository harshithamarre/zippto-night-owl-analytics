"""Automated tests for data cleaning, timezone conversion, deduplication, and refunds."""

from __future__ import annotations

import pandas as pd
import pytest

from src.cleaning.clean_data import (
    classify_is_night,
    clean_city_series,
    parse_timestamps_to_ist,
)
from src.genai.ask_data import validate_readonly_sql
from src.utils.helpers import get_duckdb_connection


def test_timestamp_conversion_utc_to_ist_midnight_boundary():
    df = pd.DataFrame(
        {
            "source_system": ["legacy_pos", "legacy_pos", "legacy_pos", "app", "app"],
            "created_at": [
                "2026-09-27T18:30:00Z",  # 2026-09-28 00:00:00 IST -> NIGHT
                "2026-09-27T22:29:59Z",  # 2026-09-28 03:59:59 IST -> NIGHT
                "2026-09-27T22:30:00Z",  # 2026-09-28 04:00:00 IST -> DAY
                "2026-09-28 00:00:00",   # NIGHT
                "2026-09-28 04:00:00",   # DAY
            ],
        }
    )
    ist = parse_timestamps_to_ist(df)
    assert list(ist.dt.strftime("%Y-%m-%d %H:%M:%S")) == [
        "2026-09-28 00:00:00",
        "2026-09-28 03:59:59",
        "2026-09-28 04:00:00",
        "2026-09-28 00:00:00",
        "2026-09-28 04:00:00",
    ]
    assert list(classify_is_night(ist)) == [True, True, False, True, False]


def test_city_standardization_handles_aliases_and_whitespace():
    s = pd.Series(["BLR", "Bangalore", " bengaluru ", "Bombay", "mumbai", "Gurgaon", "Hyd", "hyderabad"])
    cleaned = clean_city_series(s)
    assert list(cleaned) == [
        "Bengaluru", "Bengaluru", "Bengaluru", "Mumbai", "Mumbai", "Gurugram", "Hyderabad", "Hyderabad"
    ]
    with pytest.raises(ValueError):
        clean_city_series(pd.Series(["UnknownCity"]))


def test_warehouse_no_duplicates_and_valid_classifications():
    con = get_duckdb_connection(read_only=True)
    try:
        row = con.execute(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(DISTINCT order_id) AS uniq_ids,
                SUM(CASE WHEN is_night AND hour_ist NOT IN (0,1,2,3) THEN 1 ELSE 0 END) AS bad_night,
                SUM(CASE WHEN (NOT is_night) AND hour_ist IN (0,1,2,3) THEN 1 ELSE 0 END) AS bad_day,
                SUM(CASE WHEN is_test THEN 1 ELSE 0 END) AS test_rows,
                SUM(CASE WHEN gmv <= 0 THEN 1 ELSE 0 END) AS bad_gmv,
                SUM(CASE WHEN city NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad') THEN 1 ELSE 0 END) AS bad_city
            FROM fct_delivered_orders
            """
        ).fetchone()
    finally:
        con.close()

    total, uniq_ids, bad_night, bad_day, test_rows, bad_gmv, bad_city = row
    assert total == uniq_ids == 316981
    assert bad_night == 0
    assert bad_day == 0
    assert test_rows == 0
    assert bad_gmv == 0
    assert bad_city == 0


def test_refunds_linked_to_delivered_parents_and_positive_in_fact():
    con = get_duckdb_connection(read_only=True)
    try:
        n_ref, n_matched, min_off, max_off = con.execute(
            """
            SELECT
                COUNT(*),
                COUNT(o.order_id),
                MIN(DATE_DIFF('minute', o.created_at_ist_naive, r.refund_created_at_ist_naive)),
                MAX(DATE_DIFF('minute', o.created_at_ist_naive, r.refund_created_at_ist_naive))
            FROM clean_refunds r
            LEFT JOIN clean_orders_all o ON r.parent_order_id = o.order_id
            """
        ).fetchone()
        neg_ref_in_fact = con.execute(
            "SELECT COUNT(*) FROM fct_delivered_orders WHERE refund_gmv < 0 OR net_gmv < -0.01"
        ).fetchone()[0]
    finally:
        con.close()

    assert n_ref == 10005
    assert n_matched == 10005
    assert min_off == 360 and max_off == 360  # exactly +6.0 hours
    assert neg_ref_in_fact == 0


def test_raw_utc_and_duplicate_counts():
    con = get_duckdb_connection(read_only=True)
    try:
        raw_total, uniq_raw, raw_utc_sys, raw_utc_z = con.execute(
            """
            SELECT
                COUNT(*),
                COUNT(DISTINCT order_id),
                SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END),
                SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END)
            FROM raw_orders
            """
        ).fetchone()
    finally:
        con.close()

    assert raw_total == 340249
    assert raw_total - uniq_raw == 3702
    assert raw_utc_sys == raw_utc_z == 102224


def test_genai_sql_guardrail_blocks_unsafe_queries():
    assert validate_readonly_sql("SELECT COUNT(*) FROM fct_delivered_orders")[0] is True
    assert validate_readonly_sql("WITH x AS (SELECT 1) SELECT * FROM x")[0] is True
    assert validate_readonly_sql("DROP TABLE fct_delivered_orders")[0] is False
    assert validate_readonly_sql("SELECT * FROM raw_orders")[0] is False
    assert validate_readonly_sql("SELECT 1; DELETE FROM fct_delivered_orders")[0] is False
    assert validate_readonly_sql("COPY fct_delivered_orders TO 'out.csv'")[0] is False
