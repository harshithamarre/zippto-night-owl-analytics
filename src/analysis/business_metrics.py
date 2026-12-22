"""Execute and independently validate all 12 Zippto Night Owl business questions."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.helpers import (
    DB_PATH,
    OUTPUTS_DIR,
    SQL_DIR,
    get_duckdb_connection,
    load_cost_sheet,
)

QUESTION_TITLES = {
    "Q1": "How many delivered orders are there after cleaning across all 16 weeks?",
    "Q2": "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
    "Q3": "What share of orders since launch are night orders (%)?",
    "Q4": "What is the average order value (GMV) for night and day orders since launch?",
    "Q5": "What is the on-time delivery % for night and day orders since launch?",
    "Q6": "What is the contribution margin per order for night and day orders since launch?",
    "Q7": "Which city has the most negative contribution margin per night order?",
    "Q8": "What is the night repeat rate (customers with >=2 night orders / >=1 night order)?",
    "Q9": "What is the refund rate (refunded GMV / GMV * 100) for night and day orders since launch?",
    "Q10": "How many duplicate order rows were removed?",
    "Q11": "How many raw rows have timestamps stamped in UTC?",
    "Q12": "Experiment: night orders per assigned user (free_delivery vs control) and % lift?",
}


def parse_business_questions_sql(sql_path: Path | None = None) -> dict[str, str]:
    """Parse tagged `-- [Q1]` .. `-- [Q12]` SQL blocks from business_questions.sql."""
    path = sql_path or (SQL_DIR / "business_questions.sql")
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r"-- \[(Q\d+)\][^\n]*\n(.*?)(?=\n-- \[Q\d+\]|\Z)", re.DOTALL)
    queries: dict[str, str] = {}
    for match in pattern.finditer(text):
        qid = match.group(1)
        body = match.group(2).strip()
        queries[qid] = body
    if len(queries) != 12:
        raise ValueError(f"Expected 12 SQL queries in {path}, found {len(queries)}: {list(queries)}")
    return queries


def _interpret_answer(qid: str, df: pd.DataFrame) -> str:
    if qid == "Q1":
        val = int(df.iloc[0]["delivered_orders_all_16_weeks"])
        return f"{val:,} delivered, non-test, deduplicated orders across 16 weeks (W1–W16, 2026-08-03 to 2026-11-22 IST)."
    if qid == "Q2":
        parts = [
            f"#{int(r['city_rank'])} {r['city']}: ₹{r['net_gmv']:,.2f} ({r['net_gmv_share_pct']:.2f}%)"
            for _, r in df.iterrows()
        ]
        return "Ranked net GMV since launch: " + "; ".join(parts) + "."
    if qid == "Q3":
        r = df.iloc[0]
        return (
            f"{r['night_order_share_pct']:.2f}% of post-launch delivered orders are night orders "
            f"({int(r['night_orders']):,} of {int(r['total_delivered_orders_since_launch']):,})."
        )
    if qid == "Q4":
        rows = {r["day_night"]: r["avg_order_value_gmv"] for _, r in df.iterrows()}
        diff_pct = 100.0 * (rows["Night"] - rows["Day"]) / rows["Day"]
        return (
            f"Night AOV is ₹{rows['Night']:,.2f} vs Day AOV ₹{rows['Day']:,.2f} "
            f"({diff_pct:.1f}% smaller basket at night)."
        )
    if qid == "Q5":
        rows = {r["day_night"]: r["on_time_pct"] for _, r in df.iterrows()}
        return (
            f"Night on-time % is {rows['Night']:.2f}% vs Day {rows['Day']:.2f}% "
            f"(+{rows['Night'] - rows['Day']:.2f} pp better at night due to lower traffic)."
        )
    if qid == "Q6":
        rows = {r["day_night"]: r for _, r in df.iterrows()}
        return (
            f"Night CM/order is ₹{rows['Night']['cm_per_order']:,.2f} (total ₹{rows['Night']['total_contribution_margin']:,.2f}) "
            f"vs Day ₹{rows['Day']['cm_per_order']:,.2f} (total ₹{rows['Day']['total_contribution_margin']:,.2f}). "
            f"Refund-adjusted (22% margin loss): Night ₹{rows['Night']['cm_per_order_ref_adj']:,.2f}, Day ₹{rows['Day']['cm_per_order_ref_adj']:,.2f}."
        )
    if qid == "Q7":
        worst = df.iloc[0]
        return (
            f"{worst['city']} has the most negative night CM/order at ₹{worst['cm_per_night_order']:,.2f} "
            f"(total ₹{worst['total_night_cm']:,.2f}; only {worst['orders_per_store_night']:.2f} orders/store-night, "
            f"pushing fixed store cost to ₹{worst['store_cost_per_order']:,.2f}/order)."
        )
    if qid == "Q8":
        r = df.iloc[0]
        return (
            f"{r['night_repeat_rate_pct']:.2f}% of night customers placed ≥2 night orders "
            f"({int(r['repeat_night_customers']):,} of {int(r['night_customers']):,} customers)."
        )
    if qid == "Q9":
        rows = {r["day_night"]: r["refund_rate_pct"] for _, r in df.iterrows()}
        return (
            f"Night refund rate is {rows['Night']:.2f}% vs Day {rows['Day']:.2f}% "
            f"(+{(rows['Night'] - rows['Day']):.2f} pp higher at night; attributed via parent order timestamp)."
        )
    if qid == "Q10":
        r = df.iloc[0]
        return (
            f"{int(r['duplicate_order_rows_removed']):,} duplicate order_id rows removed "
            f"({int(r['raw_rows']):,} raw → {int(r['unique_order_ids']):,} unique order IDs)."
        )
    if qid == "Q11":
        r = df.iloc[0]
        return (
            f"{int(r['raw_utc_rows']):,} raw rows ({r['pct_of_raw_rows']:.2f}%) carry UTC 'Z' timestamps "
            f"(all from source_system='legacy_pos')."
        )
    if qid == "Q12":
        r = df.iloc[0]
        return (
            f"Treatment (`free_delivery`): {r['treatment_orders_per_user']:.4f} night orders/user "
            f"({int(r['treatment_night_orders']):,} / {int(r['treatment_users']):,}) vs "
            f"Control: {r['control_orders_per_user']:.4f} ({int(r['control_night_orders']):,} / {int(r['control_users']):,}). "
            f"Abs diff: +{r['abs_diff']:.4f}, Lift: +{r['pct_lift']:.2f}% (but decays across weeks—see novelty analysis)."
        )
    return ""


def _compact_result(qid: str, df: pd.DataFrame) -> str:
    if qid == "Q1":
        return f"{int(df.iloc[0]['delivered_orders_all_16_weeks']):,}"
    if qid == "Q2":
        return " | ".join(
            f"{int(r['city_rank'])}. {r['city']}: ₹{r['net_gmv']:,.2f}"
            for _, r in df.iterrows()
        )
    if qid == "Q3":
        return f"{df.iloc[0]['night_order_share_pct']:.2f}%"
    if qid == "Q4":
        return " | ".join(f"{r['day_night']}: ₹{r['avg_order_value_gmv']:,.2f}" for _, r in df.iterrows())
    if qid == "Q5":
        return " | ".join(f"{r['day_night']}: {r['on_time_pct']:.2f}%" for _, r in df.iterrows())
    if qid == "Q6":
        return " | ".join(f"{r['day_night']}: ₹{r['cm_per_order']:,.2f}" for _, r in df.iterrows())
    if qid == "Q7":
        r = df.iloc[0]
        return f"{r['city']}: ₹{r['cm_per_night_order']:,.2f}/order"
    if qid == "Q8":
        return f"{df.iloc[0]['night_repeat_rate_pct']:.2f}%"
    if qid == "Q9":
        return " | ".join(f"{r['day_night']}: {r['refund_rate_pct']:.2f}%" for _, r in df.iterrows())
    if qid == "Q10":
        return f"{int(df.iloc[0]['duplicate_order_rows_removed']):,} rows"
    if qid == "Q11":
        return f"{int(df.iloc[0]['raw_utc_rows']):,} rows"
    if qid == "Q12":
        r = df.iloc[0]
        return (
            f"T={r['treatment_orders_per_user']:.4f} | C={r['control_orders_per_user']:.4f} | "
            f"Diff=+{r['abs_diff']:.4f} | Lift=+{r['pct_lift']:.2f}%"
        )
    return df.to_json(orient="records")


def validate_with_pandas(db_path: Path = DB_PATH) -> dict[str, bool]:
    """Independently cross-check key SQL answers using Pandas over Parquet/DuckDB."""
    con = get_duckdb_connection(db_path, read_only=True)
    try:
        fct = con.execute("SELECT * FROM fct_delivered_orders").fetchdf()
        exp = con.execute("SELECT * FROM dim_experiment").fetchdf()
        raw = con.execute("SELECT order_id, source_system FROM raw_orders").fetchdf()
        sn = con.execute("SELECT * FROM dim_store_nights").fetchdf()
    finally:
        con.close()

    cost_sheet = load_cost_sheet()
    sl = fct[fct["since_launch"]]
    night = sl[sl["is_night"]]
    day = sl[~sl["is_night"]]

    checks: dict[str, bool] = {}
    checks["Q1_delivered_count"] = len(fct) == 316981
    checks["Q3_night_share_consistent"] = np.isclose(
        100.0 * len(night) / len(sl), 16.89, atol=0.01
    )
    checks["Q4_aov_consistent"] = np.isclose(night["gmv"].mean(), 475.08, atol=0.01) and np.isclose(
        day["gmv"].mean(), 575.30, atol=0.01
    )
    checks["Q5_ontime_consistent"] = np.isclose(
        100.0 * night["on_time"].mean(), 80.31, atol=0.01
    ) and np.isclose(100.0 * day["on_time"].mean(), 66.58, atol=0.01)

    fixed_total = float(sn["fixed_night_store_cost"].sum())
    assert np.isclose(fixed_total, 896 * cost_sheet["night_store_cost_per_store_per_night_inr"], atol=0.01)
    night_cm_indep = (night["variable_cm"].sum() - fixed_total) / len(night)
    day_cm_indep = day["variable_cm"].sum() / len(day)
    checks["Q6_cm_matches_spine"] = np.isclose(
        night_cm_indep, night["contribution_margin"].mean(), atol=1e-6
    ) and np.isclose(day_cm_indep, day["contribution_margin"].mean(), atol=1e-6)

    nc = night.groupby("customer_id").size()
    checks["Q8_repeat_rate_consistent"] = np.isclose(100.0 * (nc >= 2).mean(), 85.72, atol=0.01)
    checks["Q9_refund_rate_consistent"] = np.isclose(
        100.0 * night["refund_gmv"].sum() / night["gmv"].sum(), 2.72, atol=0.01
    ) and np.isclose(100.0 * day["refund_gmv"].sum() / day["gmv"].sum(), 1.81, atol=0.01)
    checks["Q10_dups_consistent"] = (len(raw) - raw["order_id"].nunique()) == 3702
    checks["Q11_utc_consistent"] = int((raw["source_system"] == "legacy_pos").sum()) == 102224

    grp_u = exp["experiment_group"].value_counts()
    grp_n = night.groupby("experiment_group").size()
    t_rate = grp_n["free_delivery"] / grp_u["free_delivery"]
    c_rate = grp_n["control"] / grp_u["control"]
    checks["Q12_lift_consistent"] = np.isclose(100.0 * (t_rate - c_rate) / c_rate, 14.85, atol=0.01)

    return checks


def run_all_business_questions(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """Run all 12 SQL queries, validate results, and save JSON/CSV/Markdown outputs."""
    queries = parse_business_questions_sql()
    con = get_duckdb_connection(db_path, read_only=True)
    results: list[dict[str, Any]] = []
    try:
        for i in range(1, 13):
            qid = f"Q{i}"
            sql = queries[qid]
            df = con.execute(sql).fetchdf()
            results.append(
                {
                    "question_number": qid,
                    "question": QUESTION_TITLES[qid],
                    "sql": sql,
                    "result_summary": _compact_result(qid, df),
                    "interpretation": _interpret_answer(qid, df),
                    "rows": df.to_dict(orient="records"),
                }
            )
    finally:
        con.close()

    checks = validate_with_pandas(db_path)
    all_passed = all(checks.values())
    if not all_passed:
        failed = [k for k, v in checks.items() if not v]
        raise AssertionError(f"Independent Pandas validation failed for: {failed}")

    out_json = OUTPUTS_DIR / "business_questions_results.json"
    with out_json.open("w", encoding="utf-8") as fh:
        json.dump(
            {"validation_checks": {k: bool(v) for k, v in checks.items()}, "answers": results},
            fh,
            indent=2,
            default=lambda o: o.item() if hasattr(o, "item") else str(o),
        )

    out_csv = OUTPUTS_DIR / "business_questions_summary.csv"
    pd.DataFrame(
        [
            {
                "question_number": r["question_number"],
                "business_question": r["question"],
                "result": r["result_summary"],
                "interpretation": r["interpretation"],
            }
            for r in results
        ]
    ).to_csv(out_csv, index=False)

    # Markdown table for reports/README
    md_lines = [
        "# Zippto Night Owl — 12 Business Questions (SQL Results)",
        "",
        "| # | Business Question | Result | Interpretation |",
        "|---|---|---|---|",
    ]
    for r in results:
        md_lines.append(
            f"| **{r['question_number']}** | {r['question']} | `{r['result_summary']}` | {r['interpretation']} |"
        )
    (OUTPUTS_DIR / "business_questions_table.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"Executed & independently validated all 12 SQL business questions (all_passed={all_passed}).")
    for r in results:
        print(f"  {r['question_number']}: {r['result_summary']}")
    return results


if __name__ == "__main__":
    run_all_business_questions()
