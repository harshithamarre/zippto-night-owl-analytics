"""Automated tests for experiment randomization, CIs, reproducibility, and forecasting."""

from __future__ import annotations

import json

import numpy as np

from src.analysis.experiment_analysis import bootstrap_diff_ci
from src.utils.helpers import OUTPUTS_DIR, get_duckdb_connection


def test_bootstrap_ci_reproducible_with_seed():
    a = np.array([1.0, 2.0, 3.0, 4.0, 5.0] * 20)
    b = np.array([0.5, 1.5, 2.5, 3.5, 4.5] * 20)
    ci1 = bootstrap_diff_ci(a, b, n_boot=300, seed=42)
    ci2 = bootstrap_diff_ci(a, b, n_boot=300, seed=42)
    assert ci1 == ci2
    assert ci1[0] < ci1[1]
    assert ci1[0] <= 0.5 <= ci1[1]


def test_experiment_delivery_fee_compliance():
    con = get_duckdb_connection(read_only=True)
    try:
        fees = con.execute(
            """
            SELECT experiment_group, MIN(delivery_fee), MAX(delivery_fee)
            FROM fct_delivered_orders
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY experiment_group
            ORDER BY experiment_group
            """
        ).fetchall()
    finally:
        con.close()

    fee_map = {g: (lo, hi) for g, lo, hi in fees}
    assert fee_map["control"] == (25.0, 25.0)
    assert fee_map["free_delivery"] == (0.0, 0.0)


def test_experiment_outputs_and_novelty_decay():
    path = OUTPUTS_DIR / "experiment_analysis.json"
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))

    bal = data["balance_checks"]
    assert bal["total_users"] == 42000
    assert not bal["srm_detected_at_1pct"]

    # Verify every CI wraps the point estimate
    for m in data["metrics"]:
        assert m["ci95_low_welch"] <= m["abs_diff"] <= m["ci95_high_welch"]
        assert 0.0 <= m["p_value"] <= 1.0

    # Novelty effect must show week 9 lift > week 16 lift
    nov = data["novelty_effect"]
    assert nov["week9_lift_pct"] > nov["week16_lift_pct"]
    assert len(nov["weekly_results"]) == 8


def test_forecast_outputs_valid():
    path = OUTPUTS_DIR / "demand_forecast.json"
    assert path.exists()
    fc = json.loads(path.read_text(encoding="utf-8"))
    assert len(fc["forecast_28d"]) == 28
    assert len(fc["model_evaluation"]) == 3
    for row in fc["forecast_28d"]:
        assert row["pi95_low"] <= row["pi80_low"] <= row["forecast_orders"] <= row["pi80_high"] <= row["pi95_high"]
