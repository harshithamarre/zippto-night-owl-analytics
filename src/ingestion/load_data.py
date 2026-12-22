"""Ingest the raw Zippto Night Owl v1.1 dataset into the analytical DuckDB database."""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.helpers import (
    DATASET_URL,
    DB_PATH,
    EXPECTED_RAW_FILES,
    OUTPUTS_DIR,
    RAW_EXTRACTED_DIR,
    RAW_ZIP_PATH,
    ensure_directories,
    get_duckdb_connection,
    load_cost_sheet,
)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hash of a file for reproducibility checks."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_and_extract(force_download: bool = False) -> Path:
    """Download the zip archive if missing and extract raw files safely."""
    ensure_directories()

    if force_download or not RAW_ZIP_PATH.exists():
        print(f"Downloading dataset from {DATASET_URL} ...")
        urllib.request.urlretrieve(DATASET_URL, RAW_ZIP_PATH)
        print(f"Downloaded to {RAW_ZIP_PATH} ({RAW_ZIP_PATH.stat().st_size:,} bytes)")

    missing = [f for f in EXPECTED_RAW_FILES if not (RAW_EXTRACTED_DIR / f).exists()]
    if missing or force_download:
        print(f"Extracting {RAW_ZIP_PATH} to {RAW_EXTRACTED_DIR} ...")
        with zipfile.ZipFile(RAW_ZIP_PATH, "r") as zf:
            zf.extractall(RAW_EXTRACTED_DIR)

    still_missing = [f for f in EXPECTED_RAW_FILES if not (RAW_EXTRACTED_DIR / f).exists()]
    if still_missing:
        raise FileNotFoundError(f"Expected raw files missing after extraction: {still_missing}")

    return RAW_EXTRACTED_DIR


def load_raw_tables_to_duckdb(
    extracted_dir: Path = RAW_EXTRACTED_DIR,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Load untouched raw CSV/JSON files into DuckDB `raw_*` tables."""
    ensure_directories()
    con = get_duckdb_connection(db_path)

    table_files = {
        "raw_orders": "orders.csv",
        "raw_customers": "customers.csv",
        "raw_stores": "stores.csv",
        "raw_riders": "riders.csv",
        "raw_experiment_assignment": "experiment_assignment.csv",
        "raw_cost_rider_by_hour": "cost_rider_by_hour.csv",
    }

    summary: dict[str, Any] = {
        "raw_zip_sha256": sha256_file(RAW_ZIP_PATH) if RAW_ZIP_PATH.exists() else None,
        "tables": {},
    }

    try:
        for table_name, filename in table_files.items():
            file_path = extracted_dir / filename
            file_sql = file_path.as_posix().replace("'", "''")
            if table_name == "raw_orders":
                # Preserve original raw timestamp strings (mix of naive IST and UTC 'Z')
                # so DuckDB read_csv_auto does not silently interpret naive strings using OS TZ.
                con.execute(
                    f"""
                    CREATE OR REPLACE TABLE {table_name} AS
                    SELECT * FROM read_csv_auto(
                        '{file_sql}',
                        header = true,
                        sample_size = -1,
                        types = {{'created_at': 'VARCHAR', 'city': 'VARCHAR', 'promo_code': 'VARCHAR'}}
                    );
                    """
                )
            else:
                con.execute(
                    f"""
                    CREATE OR REPLACE TABLE {table_name} AS
                    SELECT * FROM read_csv_auto('{file_sql}', header = true, sample_size = -1);
                    """
                )
            row_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
            cols = [
                {"name": r[0], "type": r[1]}
                for r in con.execute(f"DESCRIBE {table_name}").fetchall()
            ]
            summary["tables"][table_name] = {
                "source_file": filename,
                "row_count": int(row_count),
                "columns": cols,
                "sha256": sha256_file(file_path),
            }
            print(f"Loaded {table_name}: {row_count:,} rows ({len(cols)} columns)")

        cost_sheet = load_cost_sheet(extracted_dir / "cost_sheet.json")
        con.execute(
            """
            CREATE OR REPLACE TABLE raw_cost_sheet (
                gross_margin_on_goods DOUBLE,
                packaging_cost_per_order DOUBLE,
                night_store_cost_per_store_per_night_inr DOUBLE,
                notes VARCHAR
            );
            """
        )
        con.execute(
            "INSERT INTO raw_cost_sheet VALUES (?, ?, ?, ?);",
            [
                float(cost_sheet["gross_margin_on_goods"]),
                float(cost_sheet["packaging_cost_per_order"]),
                float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
                str(cost_sheet["notes"]),
            ],
        )
        summary["tables"]["raw_cost_sheet"] = {
            "source_file": "cost_sheet.json",
            "row_count": 1,
            "values": cost_sheet,
        }
        print("Loaded raw_cost_sheet: 1 row")
    finally:
        con.close()

    manifest_path = OUTPUTS_DIR / "ingestion_manifest.json"
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print(f"Saved ingestion manifest to {manifest_path}")
    return summary


def main() -> None:
    extracted = download_and_extract(force_download=False)
    load_raw_tables_to_duckdb(extracted_dir=extracted, db_path=DB_PATH)


if __name__ == "__main__":
    main()
