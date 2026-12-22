"""Shared configuration, constants, and helper utilities for Zippto Night Owl."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_EXTRACTED_DIR = RAW_DIR / "extracted"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = DATA_DIR / "outputs"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"

DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/"
    "1797833337810-zippto_night_owl_v1.1.zip"
)
RAW_ZIP_PATH = RAW_DIR / "zippto_night_owl_v1.1.zip"
DB_PATH = PROCESSED_DIR / "zippto_night_owl.duckdb"

# Authoritative business definitions (from questions.md)
IST_TZ = "Asia/Kolkata"
START_DATE_STR = "2026-08-03"
LAUNCH_TIMESTAMP_IST_STR = "2026-09-28 00:00:00"
LAUNCH_DATE_STR = "2026-09-28"
END_DATE_STR = "2026-11-22"
NIGHT_HOURS = (0, 1, 2, 3)  # 00:00:00 to 03:59:59 IST; 04:00:00 is day
RANDOM_SEED = 42

CITY_CANONICAL_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

EXPECTED_RAW_FILES = [
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
    "cost_sheet.json",
    "questions.md",
    "README.md",
]


def ensure_directories() -> None:
    """Create required output directories if they do not exist."""
    for path in (RAW_DIR, RAW_EXTRACTED_DIR, PROCESSED_DIR, OUTPUTS_DIR, REPORTS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def load_cost_sheet(cost_sheet_path: Path | None = None) -> dict[str, Any]:
    """Load the authoritative cost sheet JSON."""
    path = cost_sheet_path or (RAW_EXTRACTED_DIR / "cost_sheet.json")
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_duckdb_connection(db_path: Path | None = None, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """Return a DuckDB connection to the analytical database."""
    target = db_path or DB_PATH
    if not read_only:
        target.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(target), read_only=read_only)


def canonicalize_city(raw_city: Any) -> str | None:
    """Normalize messy city strings to canonical names."""
    if raw_city is None:
        return None
    cleaned = str(raw_city).strip().lower()
    if cleaned not in CITY_CANONICAL_MAP:
        raise ValueError(f"Unmapped city spelling encountered: {raw_city!r}")
    return CITY_CANONICAL_MAP[cleaned]


def hour_band(hour: int) -> str:
    """Map IST hour (0-23) to a human-readable operational band."""
    if hour in (0, 1, 2, 3):
        return "Night (00:00–03:59)"
    if hour in (4, 5):
        return "Early Morning (04:00–05:59)"
    if 6 <= hour <= 11:
        return "Morning (06:00–11:59)"
    if 12 <= hour <= 16:
        return "Afternoon (12:00–16:59)"
    if 17 <= hour <= 21:
        return "Evening Peak (17:00–21:59)"
    return "Late Evening (22:00–23:59)"


def format_inr(value: float, decimals: int = 0) -> str:
    """Format a number in Indian Rupee notation with compact suffixes optional."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value)
    if decimals == 0:
        return f"{sign}₹{abs_val:,.0f}"
    return f"{sign}₹{abs_val:,.{decimals}f}"


def format_inr_compact(value: float) -> str:
    """Format large INR values using Crore / Lakh / K suffixes."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value)
    if abs_val >= 1e7:
        return f"{sign}₹{abs_val / 1e7:.2f} Cr"
    if abs_val >= 1e5:
        return f"{sign}₹{abs_val / 1e5:.2f} L"
    if abs_val >= 1e3:
        return f"{sign}₹{abs_val / 1e3:.1f}K"
    return f"{sign}₹{abs_val:,.2f}"
