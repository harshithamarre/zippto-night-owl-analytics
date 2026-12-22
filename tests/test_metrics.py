"""Automated tests for business metrics, GMV, refunds, repeat rate, and unit economics."""

from __future__ import annotations

import json

import numpy as np

from src.utils.helpers import OUTPUTS_DIR, get_duckdb_connection, load_cost_sheet


def test_fixed_store_cost_not_double_counted():
    cost_sheet = load_cost_sheet()
    expected = 16 * 56 * float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    con = get_duckdb_connection(read_only=True)
    try:
        sn_count, sn_cost = con.execute(
            "SELECT COUNT(*), SUM(fixed_night_store_cost) FROM dim_store_nights"
        ).fetchone()
        fact_alloc = con.execute(
            "SELECT SUM(night_store_cost_alloc) FROM fct_delivered_orders"
        ).fetchone()[0]
        day_alloc = con.execute(
            "SELECT SUM(night_store_cost_alloc) FROM fct_delivered_orders WHERE is_night = FALSE OR since_launch = FALSE"
        ).fetchone()[0]
    finally:
        con.close()

    assert sn_count == 896
    assert np.isclose(sn_cost, expected, atol=0.01)
    assert np.isclose(fact_alloc, expected, atol=0.01)
    assert np.isclose(day_alloc, 0.0, atol=1e-9)


def test_contribution_margin_formula_exact():
    con = get_duckdb_connection(read_only=True)
    try:
        max_err = con.execute(
            """
            SELECT MAX(ABS(
                contribution_margin - (
                    (0.22 * (gmv - discount) + delivery_fee)
                    - rider_cost
                    - packaging_cost
                    - night_store_cost_alloc
                )
            ))
            FROM fct_delivered_orders
            """
        ).fetchone()[0]
    finally:
        con.close()
    assert max_err < 1e-6


def test_gmv_and_refund_rate_consistency():
    con = get_duckdb_connection(read_only=True)
    try:
        rows = con.execute(
            """
            SELECT day_night, SUM(gmv), SUM(refund_gmv), SUM(net_gmv)
            FROM fct_delivered_orders
            WHERE since_launch = TRUE
            GROUP BY day_night
            """
        ).fetchall()
    finally:
        con.close()
    for _, gmv, ref, net_gmv in rows:
        assert np.isclose(gmv - ref, net_gmv, atol=0.01)
        assert ref >= 0 and ref < gmv


def test_all_12_business_questions_exported_and_validated():
    path = OUTPUTS_DIR / "business_questions_results.json"
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data["answers"]) == 12
    assert all(data["validation_checks"].values())
    qids = [a["question_number"] for a in data["answers"]]
    assert qids == [f"Q{i}" for i in range(1, 13)]


def test_repeat_rate_bounded_0_to_100():
    con = get_duckdb_connection(read_only=True)
    try:
        pct = con.execute(
            """
            WITH c AS (
                SELECT customer_id, COUNT(*) AS n
                FROM fct_delivered_orders
                WHERE since_launch = TRUE AND is_night = TRUE
                GROUP BY customer_id
            )
            SELECT 100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END) FROM c
            """
        ).fetchone()[0]
    finally:
        con.close()
    assert 0.0 <= pct <= 100.0
    assert np.isclose(pct, 85.72, atol=0.05)
