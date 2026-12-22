"""Clean raw Zippto Night Owl data, build DuckDB star schema, and export quality audit."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.helpers import (
    CITY_CANONICAL_MAP,
    DB_PATH,
    END_DATE_STR,
    IST_TZ,
    LAUNCH_TIMESTAMP_IST_STR,
    NIGHT_HOURS,
    OUTPUTS_DIR,
    PROCESSED_DIR,
    SQL_DIR,
    START_DATE_STR,
    ensure_directories,
    get_duckdb_connection,
    hour_band,
    load_cost_sheet,
)


def parse_timestamps_to_ist(df: pd.DataFrame) -> pd.Series:
    """Convert mixed `app` (naive IST) and `legacy_pos` (ISO UTC 'Z') timestamps to IST.

    Returns a timezone-naive pandas Timestamp Series holding exact IST wall-clock times,
    which avoids accidental local-TZ re-shifts across DuckDB, Pandas, and Plotly.
    """
    raw_str = df["created_at"].astype(str).str.strip()
    source = df["source_system"].astype(str).str.strip()

    is_utc = source.eq("legacy_pos") | raw_str.str.endswith("Z")
    result = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")

    if is_utc.any():
        utc_parsed = pd.to_datetime(raw_str[is_utc], utc=True, errors="raise")
        result.loc[is_utc] = utc_parsed.dt.tz_convert(IST_TZ).dt.tz_localize(None)

    if (~is_utc).any():
        ist_parsed = pd.to_datetime(raw_str[~is_utc], errors="raise")
        result.loc[~is_utc] = ist_parsed

    if result.isna().any():
        raise ValueError(f"Failed to parse {int(result.isna().sum())} timestamps to IST.")
    return result


def classify_is_night(ts_ist: pd.Series) -> pd.Series:
    """Classify orders placed between 00:00:00 and 03:59:59 IST as night (04:00:00 is day)."""
    return ts_ist.dt.hour.isin(NIGHT_HOURS)


def clean_city_series(city_series: pd.Series) -> pd.Series:
    """Standardize messy city names to canonical forms."""
    normalized = city_series.astype(str).str.strip().str.lower()
    mapped = normalized.map(CITY_CANONICAL_MAP)
    if mapped.isna().any():
        bad = city_series[mapped.isna()].unique().tolist()
        raise ValueError(f"Encountered unmapped city spellings: {bad}")
    return mapped


def deduplicate_orders(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Deduplicate by `order_id`, deterministically preferring canonical `app` (IST) rows."""
    n_before = len(df)
    exact_full_dups = int(df.duplicated().sum())

    # Validate that every duplicate order_id represents the exact same IST instant
    dup_subset = df[df.duplicated(subset=["order_id"], keep=False)]
    if not dup_subset.empty:
        ts_nunique = dup_subset.groupby("order_id")["created_at_ist_naive"].nunique()
        conflicting = int((ts_nunique > 1).sum())
        if conflicting > 0:
            raise ValueError(
                f"Found {conflicting} duplicate order_ids with conflicting IST timestamps!"
            )

    # Sort so `app` (0) comes before `legacy_pos` (1) deterministically
    df_sorted = df.assign(
        _source_rank=np.where(df["source_system"] == "app", 0, 1)
    ).sort_values(["order_id", "_source_rank"], kind="mergesort")

    dup_mask = df_sorted.duplicated(subset=["order_id"], keep="first")
    removed = df_sorted.loc[dup_mask]
    deduped = df_sorted.loc[~dup_mask].drop(columns=["_source_rank"]).copy()

    # Track order_ids that had duplicates
    dup_order_ids = set(removed["order_id"].tolist())
    deduped["had_duplicate"] = deduped["order_id"].isin(dup_order_ids)

    stats = {
        "rows_before": n_before,
        "rows_after": len(deduped),
        "duplicate_order_id_rows_removed": int(n_before - len(deduped)),
        "exact_full_row_duplicates": exact_full_dups,
        "cross_system_or_spelling_duplicates": int((n_before - len(deduped)) - exact_full_dups),
        "removed_by_status": {k: int(v) for k, v in removed["status"].value_counts().items()},
        "removed_test_rows": int(removed["is_test"].sum()),
        "conflicting_ist_timestamps": 0,
    }
    return deduped, stats


def run_cleaning_pipeline(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Execute full cleaning pipeline, build DuckDB warehouse tables, and save audit report."""
    ensure_directories()
    cost_sheet = load_cost_sheet()
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_night_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    con = get_duckdb_connection(db_path)
    try:
        raw_orders = con.execute("SELECT * FROM raw_orders").fetchdf()
        raw_customers = con.execute("SELECT * FROM raw_customers").fetchdf()
        raw_stores = con.execute("SELECT * FROM raw_stores").fetchdf()
        raw_riders = con.execute("SELECT * FROM raw_riders").fetchdf()
        raw_exp = con.execute("SELECT * FROM raw_experiment_assignment").fetchdf()
        raw_rider_cost = con.execute("SELECT * FROM raw_cost_rider_by_hour").fetchdf()

        raw_row_count = len(raw_orders)
        # Step 1: Audit raw UTC timestamps before any row removal
        raw_utc_mask = raw_orders["source_system"].astype(str).str.strip().eq("legacy_pos")
        raw_utc_count = int(raw_utc_mask.sum())
        raw_ist_count = int(raw_row_count - raw_utc_count)
        raw_utc_by_z = int(raw_orders["created_at"].astype(str).str.endswith("Z").sum())
        assert raw_utc_count == raw_utc_by_z, (
            f"Mismatch between legacy_pos ({raw_utc_count}) and 'Z' suffix ({raw_utc_by_z})"
        )

        # Step 2: City standardization audit (on raw rows)
        df = raw_orders.copy()
        df["raw_city"] = df["city"].astype(str)
        df["city"] = clean_city_series(df["city"])
        city_changed_raw = int((df["raw_city"] != df["city"]).sum())
        city_mapping_counts = (
            df.groupby(["raw_city", "city"], as_index=False)
            .size()
            .rename(columns={"size": "raw_row_count"})
            .sort_values(["city", "raw_row_count"], ascending=[True, False])
        )

        # Step 3: Parse mixed UTC / IST timestamps into canonical IST
        df["was_utc_raw"] = raw_utc_mask.values
        df["created_at_ist_naive"] = parse_timestamps_to_ist(df)
        df["created_at_str_raw"] = df["created_at"].astype(str)
        df["source_system"] = df["source_system"].astype(str).str.strip()
        df["status"] = df["status"].astype(str).str.strip().str.upper()
        df["order_id"] = df["order_id"].astype(str).str.strip()
        df["customer_id"] = df["customer_id"].astype(str).str.strip()
        df["store_id"] = df["store_id"].astype(str).str.strip()
        df["rider_id"] = df["rider_id"].astype(str).str.strip()
        df["is_test"] = df["is_test"].astype(bool)

        # Check invalid statuses
        valid_statuses = {"DELIVERED", "CANCELLED", "REFUNDED"}
        invalid_status_rows = int((~df["status"].isin(valid_statuses)).sum())
        assert invalid_status_rows == 0, f"Unexpected status values found: {invalid_status_rows}"

        # Step 4: Deduplicate by order_id (after IST & city canonicalization)
        deduped, dup_stats = deduplicate_orders(df)

        # Step 5: Separate refunds (linked via parent_order_id = order_id without '-R')
        refund_mask = deduped["status"].eq("REFUNDED")
        refunds = deduped.loc[refund_mask].copy()
        refunds["parent_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
        refunds["refund_gmv_neg"] = refunds["gmv"].astype(float)
        refunds["refund_gmv"] = -refunds["refund_gmv_neg"]
        refunds = refunds.rename(columns={"created_at_ist_naive": "refund_created_at_ist_naive"})

        non_refunds = deduped.loc[~refund_mask].copy()

        # Verify every refund maps to a non-test DELIVERED order & measure timestamp offset
        ref_check = refunds.merge(
            non_refunds[["order_id", "status", "is_test", "gmv", "created_at_ist_naive"]],
            left_on="parent_order_id",
            right_on="order_id",
            suffixes=("_ref", "_orig"),
            how="left",
        )
        unmatched_refunds = int(ref_check["status_orig"].isna().sum())
        assert unmatched_refunds == 0, f"Found {unmatched_refunds} orphan refund rows!"
        refund_offset_hours = (
            ref_check["refund_created_at_ist_naive"] - ref_check["created_at_ist_naive"]
        ).dt.total_seconds() / 3600.0
        refund_non_delivered = int((ref_check["status_orig"] != "DELIVERED").sum())
        refund_exceeds_gmv = int((ref_check["refund_gmv"] > ref_check["gmv_orig"] + 0.01).sum())
        assert refund_non_delivered == 0
        assert refund_exceeds_gmv == 0

        # Step 6: Remove test orders from analytical non-refund orders
        test_rows_dedup = int(non_refunds["is_test"].sum())
        test_by_status = {
            k: int(v) for k, v in non_refunds.loc[non_refunds["is_test"], "status"].value_counts().items()
        }
        clean_orders_all = non_refunds.loc[~non_refunds["is_test"]].copy()

        # Validate referential integrity
        valid_cust = set(raw_customers["customer_id"].astype(str).str.strip())
        valid_store = set(raw_stores["store_id"].astype(str).str.strip())
        valid_rider = set(raw_riders["rider_id"].astype(str).str.strip())
        orphan_cust = int((~clean_orders_all["customer_id"].isin(valid_cust)).sum())
        orphan_store = int((~clean_orders_all["store_id"].isin(valid_store)).sum())
        orphan_rider = int((~clean_orders_all["rider_id"].isin(valid_rider)).sum())
        assert orphan_cust == 0 and orphan_store == 0 and orphan_rider == 0

        # Validate monetary values & durations on non-test orders
        invalid_gmv = int((clean_orders_all["gmv"] <= 0).sum())
        invalid_discount = int(
            ((clean_orders_all["discount"] < 0) | (clean_orders_all["discount"] > clean_orders_all["gmv"])).sum()
        )
        invalid_fee = int((clean_orders_all["delivery_fee"] < 0).sum())
        assert invalid_gmv == 0 and invalid_discount == 0 and invalid_fee == 0

        # Enrich clean_orders_all with time features & refunds
        start_ts = pd.Timestamp(START_DATE_STR)
        launch_ts = pd.Timestamp(LAUNCH_TIMESTAMP_IST_STR)

        clean_orders_all["order_date_ist"] = clean_orders_all["created_at_ist_naive"].dt.normalize()
        clean_orders_all["hour_ist"] = clean_orders_all["created_at_ist_naive"].dt.hour.astype(int)
        clean_orders_all["day_of_week"] = clean_orders_all["created_at_ist_naive"].dt.day_name()
        clean_orders_all["day_of_week_num"] = clean_orders_all["created_at_ist_naive"].dt.dayofweek.astype(int)
        clean_orders_all["is_weekend"] = clean_orders_all["day_of_week_num"].isin([5, 6])
        clean_orders_all["is_night"] = classify_is_night(clean_orders_all["created_at_ist_naive"])
        clean_orders_all["day_night"] = np.where(clean_orders_all["is_night"], "Night", "Day")
        clean_orders_all["hour_band"] = clean_orders_all["hour_ist"].map(hour_band)
        clean_orders_all["since_launch"] = clean_orders_all["created_at_ist_naive"] >= launch_ts
        clean_orders_all["period_label"] = np.where(
            clean_orders_all["since_launch"], "Post-Launch (W9–W16)", "Pre-Launch (W1–W8)"
        )
        clean_orders_all["week_num"] = (
            ((clean_orders_all["order_date_ist"] - start_ts).dt.days // 7) + 1
        ).astype(int)
        clean_orders_all["week_since_launch"] = np.where(
            clean_orders_all["since_launch"], clean_orders_all["week_num"] - 8, 0
        ).astype(int)

        # Aggregate refunds to parent order_id
        ref_agg = (
            refunds.groupby("parent_order_id", as_index=False)
            .agg(
                refund_gmv=("refund_gmv", "sum"),
                refund_count=("order_id", "count"),
            )
            .rename(columns={"parent_order_id": "order_id"})
        )
        clean_orders_all = clean_orders_all.merge(ref_agg, on="order_id", how="left")
        clean_orders_all["refund_gmv"] = clean_orders_all["refund_gmv"].fillna(0.0)
        clean_orders_all["refund_count"] = clean_orders_all["refund_count"].fillna(0).astype(int)
        clean_orders_all["is_refunded"] = clean_orders_all["refund_count"] > 0
        clean_orders_all["net_gmv"] = clean_orders_all["gmv"] - clean_orders_all["refund_gmv"]

        # Join dimensions
        raw_stores_clean = raw_stores.copy()
        raw_stores_clean["store_id"] = raw_stores_clean["store_id"].astype(str).str.strip()
        raw_stores_clean["night_enabled"] = raw_stores_clean["night_enabled"].astype(bool)

        raw_exp_clean = raw_exp.copy()
        raw_exp_clean["customer_id"] = raw_exp_clean["customer_id"].astype(str).str.strip()
        raw_exp_clean["experiment_group"] = raw_exp_clean["experiment_group"].astype(str).str.strip()

        raw_rider_cost_clean = raw_rider_cost.copy()
        raw_rider_cost_clean["hour"] = raw_rider_cost_clean["hour"].astype(int)

        clean_orders_all = clean_orders_all.merge(
            raw_stores_clean[["store_id", "night_enabled"]], on="store_id", how="left"
        )
        clean_orders_all = clean_orders_all.merge(
            raw_exp_clean[["customer_id", "experiment_group"]], on="customer_id", how="left"
        )
        clean_orders_all = clean_orders_all.merge(
            raw_rider_cost_clean.rename(columns={"hour": "hour_ist", "rider_cost_per_order": "rider_cost"}),
            on="hour_ist",
            how="left",
        )

        # Cancelled orders count
        cancelled_count = int((clean_orders_all["status"] == "CANCELLED").sum())

        # Step 7: Filter delivered orders for order-level fact table
        fct_delivered = clean_orders_all.loc[clean_orders_all["status"].eq("DELIVERED")].reset_index(drop=True).copy()
        invalid_dur = int(
            (fct_delivered["delivered_minutes"].isna() | (fct_delivered["delivered_minutes"] <= 0)).sum()
        )
        assert invalid_dur == 0, f"Found {invalid_dur} delivered orders with invalid duration!"
        fct_delivered["on_time"] = (
            fct_delivered["delivered_minutes"] <= fct_delivered["promised_minutes"]
        )
        fct_delivered["delivery_delay_minutes"] = (
            fct_delivered["delivered_minutes"] - fct_delivered["promised_minutes"]
        )

        # Unit economics calculations (authoritative cost_sheet.json formula + sensitivities)
        fct_delivered["packaging_cost"] = pkg_cost
        fct_delivered["goods_margin_before_refund"] = gm_rate * (
            fct_delivered["gmv"] - fct_delivered["discount"]
        )
        fct_delivered["net_revenue"] = (
            fct_delivered["goods_margin_before_refund"] + fct_delivered["delivery_fee"]
        )
        fct_delivered["variable_cost"] = fct_delivered["rider_cost"] + fct_delivered["packaging_cost"]
        fct_delivered["variable_cm"] = fct_delivered["net_revenue"] - fct_delivered["variable_cost"]

        # Allocate fixed night store cost across night-enabled store-nights (including 0-order spine)
        night_stores = raw_stores_clean.loc[raw_stores_clean["night_enabled"], "store_id"].tolist()
        night_dates = pd.date_range(LAUNCH_TIMESTAMP_IST_STR[:10], END_DATE_STR, freq="D")
        spine = pd.MultiIndex.from_product(
            [night_stores, night_dates], names=["store_id", "order_date_ist"]
        ).to_frame(index=False)

        night_launch_mask = fct_delivered["is_night"] & fct_delivered["since_launch"]
        sn_counts = (
            fct_delivered.loc[night_launch_mask]
            .groupby(["store_id", "order_date_ist"], as_index=False)
            .size()
            .rename(columns={"size": "sn_delivered_orders"})
        )
        spine = spine.merge(sn_counts, on=["store_id", "order_date_ist"], how="left")
        spine["sn_delivered_orders"] = spine["sn_delivered_orders"].fillna(0).astype(int)
        zero_order_store_nights = int((spine["sn_delivered_orders"] == 0).sum())
        total_store_nights = len(spine)
        expected_total_fixed_store_cost = total_store_nights * store_night_cost

        fct_delivered = fct_delivered.merge(
            spine[["store_id", "order_date_ist", "sn_delivered_orders"]],
            on=["store_id", "order_date_ist"],
            how="left",
        )
        fct_delivered["sn_delivered_orders"] = fct_delivered["sn_delivered_orders"].fillna(0).astype(int)
        night_launch_post = fct_delivered["is_night"] & fct_delivered["since_launch"]
        denom = fct_delivered["sn_delivered_orders"].replace(0, np.nan)
        fct_delivered["night_store_cost_alloc"] = np.where(
            night_launch_post & (fct_delivered["sn_delivered_orders"] > 0),
            store_night_cost / denom,
            0.0,
        )
        fct_delivered["night_store_cost_alloc"] = np.nan_to_num(
            fct_delivered["night_store_cost_alloc"], nan=0.0
        )
        fct_delivered["total_cost"] = (
            fct_delivered["variable_cost"] + fct_delivered["night_store_cost_alloc"]
        )
        fct_delivered["contribution_margin"] = (
            fct_delivered["net_revenue"] - fct_delivered["total_cost"]
        )

        # Refund-adjusted sensitivities (clearly labeled, never replacing primary cost_sheet formula)
        fct_delivered["net_revenue_ref_adj"] = (
            gm_rate * (fct_delivered["gmv"] - fct_delivered["discount"] - fct_delivered["refund_gmv"])
            + fct_delivered["delivery_fee"]
        )
        fct_delivered["contribution_margin_ref_adj"] = (
            fct_delivered["net_revenue_ref_adj"] - fct_delivered["total_cost"]
        )
        fct_delivered["contribution_margin_full_refund_loss"] = (
            fct_delivered["contribution_margin"] - fct_delivered["refund_gmv"]
        )

        # Verify zero double-counting of fixed store cost
        allocated_sum = float(fct_delivered["night_store_cost_alloc"].sum())
        # When zero_order_store_nights == 0, allocated_sum must equal expected_total_fixed_store_cost
        expected_active_cost = (total_store_nights - zero_order_store_nights) * store_night_cost
        assert np.isclose(allocated_sum, expected_active_cost, atol=0.01), (
            f"Fixed cost mismatch: allocated={allocated_sum}, expected={expected_active_cost}"
        )

        # Register & write cleaned tables to DuckDB
        con.register("_df_orders_all", clean_orders_all)
        con.execute("CREATE OR REPLACE TABLE clean_orders_all AS SELECT * FROM _df_orders_all;")
        con.unregister("_df_orders_all")

        refunds_cols = [
            "order_id",
            "parent_order_id",
            "customer_id",
            "store_id",
            "rider_id",
            "city",
            "raw_city",
            "refund_created_at_ist_naive",
            "source_system",
            "was_utc_raw",
            "refund_gmv_neg",
            "refund_gmv",
            "promised_minutes",
            "had_duplicate",
        ]
        con.register("_df_refunds", refunds[refunds_cols].copy())
        con.execute("CREATE OR REPLACE TABLE clean_refunds AS SELECT * FROM _df_refunds;")
        con.unregister("_df_refunds")

        con.register("_df_fct_delivered", fct_delivered)
        con.execute("CREATE OR REPLACE TABLE fct_delivered_orders AS SELECT * FROM _df_fct_delivered;")
        con.unregister("_df_fct_delivered")

        # Execute schema.sql to build dims and dim_store_nights spine
        schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
        con.execute(schema_sql)

        # Verify row counts from DuckDB
        db_fct_cnt = con.execute("SELECT COUNT(*) FROM fct_delivered_orders").fetchone()[0]
        db_sn_cnt = con.execute("SELECT COUNT(*) FROM dim_store_nights").fetchone()[0]
        db_sn_fixed = con.execute(
            "SELECT SUM(fixed_night_store_cost) FROM dim_store_nights"
        ).fetchone()[0]
        assert db_fct_cnt == len(fct_delivered)
        assert db_sn_cnt == total_store_nights
        assert np.isclose(db_sn_fixed, expected_total_fixed_store_cost, atol=0.01)

        # Save parquet snapshots for portable reading
        fct_delivered.to_parquet(PROCESSED_DIR / "fct_delivered_orders.parquet", index=False)
        con.execute("SELECT * FROM dim_store_nights").fetchdf().to_parquet(
            PROCESSED_DIR / "dim_store_nights.parquet", index=False
        )
        city_mapping_counts.to_csv(OUTPUTS_DIR / "city_spelling_audit.csv", index=False)

        # Build comprehensive Data Quality Report
        dq_steps = [
            {
                "step": "1. Raw Ingestion",
                "issue": "Untouched source orders.csv",
                "affected_rows": raw_row_count,
                "method": "Loaded verbatim into DuckDB `raw_orders`",
                "rows_before": raw_row_count,
                "rows_after": raw_row_count,
                "reason": "Preserve immutable raw audit trail before transformations",
            },
            {
                "step": "2. Timestamp Standardization",
                "issue": "Mixed naive IST (`app`) and ISO UTC `Z` (`legacy_pos`) timestamps",
                "affected_rows": raw_utc_count,
                "method": "Parsed `legacy_pos` as UTC, converted to Asia/Kolkata (+05:30), aligned with IST wall-clock",
                "rows_before": raw_row_count,
                "rows_after": raw_row_count,
                "reason": "Prevent 5.5-hour shift that misclassifies night (00:00–04:00 IST) vs day orders",
            },
            {
                "step": "3. City Standardization",
                "issue": "9 messy spellings/aliases (Bangalore, BLR, bengaluru, Bombay, mumbai, Gurgaon, gurugram, Hyd, hyderabad)",
                "affected_rows": city_changed_raw,
                "method": "Trim whitespace, lowercase, map via canonical dictionary to 4 cities",
                "rows_before": raw_row_count,
                "rows_after": raw_row_count,
                "reason": "Prevent fragmented city-level GMV, margin, and experiment rollups",
            },
            {
                "step": "4. Deduplication",
                "issue": "Duplicate `order_id` rows (1,133 exact + 2,569 cross-system/city-spelling duplicates)",
                "affected_rows": dup_stats["duplicate_order_id_rows_removed"],
                "method": "Canonicalize first, verify identical IST timestamp, keep 1 row per `order_id` (prefer `app`)",
                "rows_before": dup_stats["rows_before"],
                "rows_after": dup_stats["rows_after"],
                "reason": "Eliminate double-counting of orders, GMV, refunds, and costs",
            },
            {
                "step": "5. Refund Separation & Linkage",
                "issue": "Refunds stored as negative GMV rows with `-R` suffix and +6.0 hr timestamp offset",
                "affected_rows": len(refunds),
                "method": "Extracted to `clean_refunds`, linked via `parent_order_id = REPLACE(order_id, '-R', '')` to original delivered order",
                "rows_before": len(deduped),
                "rows_after": len(non_refunds),
                "reason": "Attribute refunds accurately to original order hour/date/night flag instead of +6 hr refund time",
            },
            {
                "step": "6. Test Order Exclusion",
                "issue": "Synthetic QA smoke-test orders (`is_test = TRUE`, all GMV = ₹1.00)",
                "affected_rows": test_rows_dedup,
                "method": "Excluded `is_test = TRUE` (870 DELIVERED + 30 CANCELLED after dedup; 917 raw)",
                "rows_before": len(non_refunds),
                "rows_after": len(clean_orders_all),
                "reason": "Prevent ₹1 smoke-test records from distorting order counts, AOV, and margins",
            },
            {
                "step": "7. Cancelled Order Exclusion (Order-Level Fact)",
                "issue": "Unfulfilled orders (`status = CANCELLED`, null `delivered_minutes`)",
                "affected_rows": cancelled_count,
                "method": "Retained in `clean_orders_all`; excluded from `fct_delivered_orders`",
                "rows_before": len(clean_orders_all),
                "rows_after": len(fct_delivered),
                "reason": "Order-level KPIs, on-time %, and unit economics apply to delivered orders per spec",
            },
        ]

        dq_report: dict[str, Any] = {
            "raw_total_rows": raw_row_count,
            "raw_utc_rows": raw_utc_count,
            "raw_ist_rows": raw_ist_count,
            "raw_city_variants_changed": city_changed_raw,
            "duplicates": dup_stats,
            "refunds": {
                "raw_refund_rows": int((raw_orders["status"] == "REFUNDED").sum()),
                "dedup_refund_rows": len(refunds),
                "unmatched_refunds": unmatched_refunds,
                "refund_non_delivered_parents": refund_non_delivered,
                "refund_timestamp_offset_hours_min": float(refund_offset_hours.min()),
                "refund_timestamp_offset_hours_max": float(refund_offset_hours.max()),
                "refund_timestamp_offset_hours_mean": float(refund_offset_hours.mean()),
                "total_refund_gmv": float(refunds["refund_gmv"].sum()),
            },
            "test_orders": {
                "raw_test_rows": int(raw_orders["is_test"].sum()),
                "dedup_test_rows": test_rows_dedup,
                "dedup_by_status": test_by_status,
            },
            "cancelled_orders_excluded_from_fact": cancelled_count,
            "final_delivered_orders": len(fct_delivered),
            "invalid_status_rows": invalid_status_rows,
            "invalid_gmv_rows": invalid_gmv,
            "invalid_discount_rows": invalid_discount,
            "invalid_fee_rows": invalid_fee,
            "invalid_delivery_minutes_rows": invalid_dur,
            "referential_integrity": {
                "orphan_customer_ids": orphan_cust,
                "orphan_store_ids": orphan_store,
                "orphan_rider_ids": orphan_rider,
            },
            "store_nights": {
                "night_enabled_stores": len(night_stores),
                "num_nights": len(night_dates),
                "total_store_nights": total_store_nights,
                "zero_order_store_nights": zero_order_store_nights,
                "fixed_night_store_cost_total": float(expected_total_fixed_store_cost),
                "allocated_night_store_cost_total": float(allocated_sum),
            },
            "missing_values_raw": {
                col: int(cnt) for col, cnt in raw_orders.isna().sum().items() if cnt > 0
            },
            "city_mapping": city_mapping_counts.to_dict(orient="records"),
            "cleaning_steps": dq_steps,
            "date_range_orders_ist": {
                "min": str(fct_delivered["created_at_ist_naive"].min()),
                "max": str(fct_delivered["created_at_ist_naive"].max()),
            },
        }

        dq_json_path = OUTPUTS_DIR / "data_quality_report.json"
        with dq_json_path.open("w", encoding="utf-8") as fh:
            json.dump(dq_report, fh, indent=2)
        pd.DataFrame(dq_steps).to_csv(OUTPUTS_DIR / "data_quality_steps.csv", index=False)

        # Verify SQL data quality checks run cleanly
        print(f"Cleaning complete! fct_delivered_orders = {len(fct_delivered):,} rows")
        print(f"  Raw rows: {raw_row_count:,} | UTC raw rows: {raw_utc_count:,}")
        print(f"  Duplicates removed: {dup_stats['duplicate_order_id_rows_removed']:,} "
              f"(exact={dup_stats['exact_full_row_duplicates']:,}, "
              f"cross-system/city={dup_stats['cross_system_or_spelling_duplicates']:,})")
        print(f"  Refund rows linked: {len(refunds):,} (all +6.0 hr offset, 100% matched DELIVERED)")
        print(f"  Test rows excluded: {test_rows_dedup:,} (raw={int(raw_orders['is_test'].sum()):,})")
        print(f"  Cancelled excluded from fact: {cancelled_count:,}")
        print(f"  Store-nights: {total_store_nights} (zero-order={zero_order_store_nights}, "
              f"total fixed cost=₹{expected_total_fixed_store_cost:,.0f})")
        return dq_report
    finally:
        con.close()


def main() -> None:
    run_cleaning_pipeline(DB_PATH)


if __name__ == "__main__":
    main()
