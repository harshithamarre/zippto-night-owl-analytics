"""Cached DuckDB read-only data loaders and dynamic filter builders for Streamlit."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.helpers import DB_PATH, OUTPUTS_DIR, get_duckdb_connection


@st.cache_data(ttl=300)
def load_filter_options() -> dict[str, Any]:
    con = get_duckdb_connection(DB_PATH, read_only=True)
    try:
        cities = [r[0] for r in con.execute("SELECT DISTINCT city FROM fct_delivered_orders ORDER BY city").fetchall()]
        weeks = [int(r[0]) for r in con.execute("SELECT DISTINCT week_num FROM fct_delivered_orders ORDER BY week_num").fetchall()]
        bands = [
            "Night (00:00–03:59)",
            "Morning (06:00–11:59)",
            "Afternoon (12:00–16:59)",
            "Evening Peak (17:00–21:59)",
            "Late Evening (22:00–23:59)",
        ]
        min_d, max_d = con.execute(
            "SELECT MIN(order_date_ist), MAX(order_date_ist) FROM fct_delivered_orders"
        ).fetchone()
        groups = [
            r[0]
            for r in con.execute("SELECT DISTINCT experiment_group FROM dim_experiment ORDER BY experiment_group").fetchall()
        ]
        return {
            "cities": cities,
            "weeks": weeks,
            "hour_bands": bands,
            "min_date": pd.Timestamp(min_d).date(),
            "max_date": pd.Timestamp(max_d).date(),
            "experiment_groups": groups,
        }
    finally:
        con.close()


def build_where_clause(filters: dict[str, Any], table_alias: str = "") -> tuple[str, list[Any]]:
    """Build safe parameterized SQL WHERE clause from global sidebar filters."""
    prefix = f"{table_alias}." if table_alias else ""
    clauses: list[str] = ["1=1"]
    params: list[Any] = []

    if filters.get("cities"):
        placeholders = ",".join(["?"] * len(filters["cities"]))
        clauses.append(f"{prefix}city IN ({placeholders})")
        params.extend(filters["cities"])

    if filters.get("date_range") and len(filters["date_range"]) == 2:
        start_d, end_d = filters["date_range"]
        if isinstance(start_d, date) and isinstance(end_d, date):
            clauses.append(f"{prefix}order_date_ist BETWEEN ? AND ?")
            params.extend([str(start_d), str(end_d)])

    if filters.get("weeks"):
        placeholders = ",".join(["?"] * len(filters["weeks"]))
        clauses.append(f"{prefix}week_num IN ({placeholders})")
        params.extend(filters["weeks"])

    if filters.get("hour_bands"):
        placeholders = ",".join(["?"] * len(filters["hour_bands"]))
        clauses.append(f"{prefix}hour_band IN ({placeholders})")
        params.extend(filters["hour_bands"])

    if filters.get("day_night") and filters["day_night"] != "All":
        clauses.append(f"{prefix}day_night = ?")
        params.append(filters["day_night"])

    if filters.get("experiment_groups"):
        placeholders = ",".join(["?"] * len(filters["experiment_groups"]))
        clauses.append(f"{prefix}experiment_group IN ({placeholders})")
        params.extend(filters["experiment_groups"])

    return " AND ".join(clauses), params


def query_df(sql: str, params: list[Any] | None = None) -> pd.DataFrame:
    """Execute a read-only parameterized DuckDB query and return a DataFrame."""
    con = get_duckdb_connection(DB_PATH, read_only=True)
    try:
        if params:
            return con.execute(sql, params).fetchdf()
        return con.execute(sql).fetchdf()
    finally:
        con.close()


@st.cache_data(ttl=300)
def load_json_output(filename: str) -> dict[str, Any]:
    path = OUTPUTS_DIR / filename
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)
