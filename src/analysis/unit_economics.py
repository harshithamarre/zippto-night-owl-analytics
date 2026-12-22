"""Unit economics analysis, breakeven modeling, and scenario simulation."""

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

from src.utils.helpers import DB_PATH, OUTPUTS_DIR, get_duckdb_connection, load_cost_sheet


def compute_unit_economics(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Compute comprehensive unit economics across dimensions and restructuring scenarios."""
    cost_sheet = load_cost_sheet()
    store_night_fixed = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    con = get_duckdb_connection(db_path, read_only=True)
    try:
        # 1. Night vs Day full P&L waterfall
        night_vs_day = con.execute(
            """
            SELECT
                day_night,
                COUNT(*) AS orders,
                ROUND(SUM(gmv), 2) AS gmv,
                ROUND(SUM(discount), 2) AS discount,
                ROUND(SUM(refund_gmv), 2) AS refunds,
                ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv,
                ROUND(SUM(delivery_fee), 2) AS delivery_fee,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(rider_cost), 2) AS rider_cost,
                ROUND(SUM(packaging_cost), 2) AS packaging_cost,
                ROUND(SUM(night_store_cost_alloc), 2) AS night_store_cost,
                ROUND(SUM(total_cost), 2) AS total_cost,
                ROUND(SUM(variable_cm), 2) AS variable_cm,
                ROUND(SUM(contribution_margin), 2) AS contribution_margin,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(discount), 2) AS discount_per_order,
                ROUND(AVG(delivery_fee), 2) AS fee_per_order,
                ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
                ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
                ROUND(AVG(packaging_cost), 2) AS pkg_cost_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
                ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(AVG(contribution_margin_ref_adj), 2) AS cm_per_order_ref_adj,
                ROUND(AVG(contribution_margin_full_refund_loss), 2) AS cm_per_order_full_refund_loss
            FROM fct_delivered_orders
            WHERE since_launch = TRUE
            GROUP BY day_night
            ORDER BY day_night DESC
            """
        ).fetchdf()

        # 2. By hour of day
        by_hour = con.execute(
            """
            SELECT
                hour_ist,
                day_night,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
                ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
                ROUND(AVG(packaging_cost), 2) AS pkg_cost_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
                ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(SUM(contribution_margin), 2) AS total_cm
            FROM fct_delivered_orders
            WHERE since_launch = TRUE
            GROUP BY hour_ist, day_night
            ORDER BY hour_ist
            """
        ).fetchdf()

        # 3. Night by city
        by_city_night = con.execute(
            """
            SELECT
                city,
                COUNT(*) AS night_orders,
                COUNT(DISTINCT store_id) AS active_night_stores,
                ROUND(COUNT(*) * 1.0 / (COUNT(DISTINCT store_id) * 56), 2) AS orders_per_store_night,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(discount), 2) AS discount_per_order,
                ROUND(AVG(delivery_fee), 2) AS fee_per_order,
                ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
                ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
                ROUND(AVG(packaging_cost), 2) AS pkg_cost_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
                ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(SUM(contribution_margin), 2) AS total_cm,
                ROUND(AVG(contribution_margin_ref_adj), 2) AS cm_per_order_ref_adj
            FROM fct_delivered_orders
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY city
            ORDER BY cm_per_order ASC
            """
        ).fetchdf()

        # 4. Night by city x experiment group
        by_city_group = con.execute(
            """
            SELECT
                city,
                experiment_group,
                COUNT(*) AS night_orders,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
                ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(SUM(contribution_margin), 2) AS total_cm
            FROM fct_delivered_orders
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY city, experiment_group
            ORDER BY city, experiment_group
            """
        ).fetchdf()

        # 5. Night by store (from dim_store_nights spine)
        by_store = con.execute(
            """
            SELECT
                city,
                store_id,
                COUNT(*) AS store_nights,
                SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights,
                SUM(delivered_night_orders) AS night_orders,
                ROUND(SUM(delivered_night_orders) * 1.0 / COUNT(*), 2) AS avg_orders_per_night,
                ROUND(SUM(night_net_revenue), 2) AS net_revenue,
                ROUND(SUM(night_rider_cost), 2) AS rider_cost,
                ROUND(SUM(night_packaging_cost), 2) AS packaging_cost,
                ROUND(SUM(fixed_night_store_cost), 2) AS fixed_store_cost,
                ROUND(SUM(night_variable_cm), 2) AS variable_cm,
                ROUND(SUM(store_night_cm), 2) AS total_cm,
                ROUND(SUM(store_night_cm) / NULLIF(SUM(delivered_night_orders), 0), 2) AS cm_per_order,
                ROUND(SUM(store_night_cm_ref_adj) / NULLIF(SUM(delivered_night_orders), 0), 2) AS cm_per_order_ref_adj
            FROM dim_store_nights
            GROUP BY city, store_id
            ORDER BY total_cm ASC
            """
        ).fetchdf()

        # 6. Weekly trend
        by_week = con.execute(
            """
            SELECT
                week_num,
                day_night,
                COUNT(*) AS orders,
                ROUND(SUM(gmv), 2) AS gmv,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(total_cost), 2) AS total_cost,
                ROUND(SUM(contribution_margin), 2) AS total_cm,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order
            FROM fct_delivered_orders
            WHERE since_launch = TRUE
            GROUP BY week_num, day_night
            ORDER BY week_num, day_night DESC
            """
        ).fetchdf()

        # 7. Experiment group night overall
        by_group = con.execute(
            """
            SELECT
                experiment_group,
                COUNT(*) AS night_orders,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
                ROUND(AVG(variable_cm), 2) AS variable_cm_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(SUM(contribution_margin), 2) AS total_cm
            FROM fct_delivered_orders
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY experiment_group
            ORDER BY experiment_group
            """
        ).fetchdf()

        # 8. Breakeven orders per store-night calculation
        grp_map = by_group.set_index("experiment_group")["variable_cm_per_order"].to_dict()
        blended_var_cm = float(
            night_vs_day.loc[night_vs_day["day_night"] == "Night", "variable_cm_per_order"].iloc[0]
        )
        paid_var_cm = float(grp_map["control"])
        free_var_cm = float(grp_map["free_delivery"])

        breakeven = {
            "fixed_cost_per_store_night_inr": store_night_fixed,
            "blended_var_cm_per_order": blended_var_cm,
            "blended_breakeven_orders_per_store_night": round(store_night_fixed / blended_var_cm, 2),
            "paid_25_fee_var_cm_per_order": paid_var_cm,
            "paid_25_fee_breakeven_orders_per_store_night": round(store_night_fixed / paid_var_cm, 2),
            "free_delivery_var_cm_per_order": free_var_cm,
            "free_delivery_breakeven_orders_per_store_night": round(store_night_fixed / free_var_cm, 2),
        }

        # 9. Illustrative 8-week CFO scenarios (assuming control-group demand & fee = ₹25 where retained)
        # Note: uses steady-state control order count x 2 (scaling control half-sample to full 100% population)
        # so the scenario is conservative (zero novelty lift assumed).
        ctrl_city = by_city_group[by_city_group["experiment_group"] == "control"].copy()
        ctrl_city["full_pop_est_orders"] = ctrl_city["night_orders"] * (42000 / 20902)
        ctrl_city["full_pop_var_cm"] = ctrl_city["full_pop_est_orders"] * ctrl_city["variable_cm_per_order"]
        ctrl_city["fixed_4_stores"] = 4 * 56 * store_night_fixed
        ctrl_city["fixed_2_stores"] = 2 * 56 * store_night_fixed

        s1_actual_8w = float(by_city_night["total_cm"].sum())
        s2_end_free_all_4_stores = float((ctrl_city["full_pop_var_cm"] - ctrl_city["fixed_4_stores"]).sum())
        s3_end_free_blr_mum_only = float(
            (
                ctrl_city.loc[ctrl_city["city"].isin(["Bengaluru", "Mumbai"]), "full_pop_var_cm"]
                - ctrl_city.loc[ctrl_city["city"].isin(["Bengaluru", "Mumbai"]), "fixed_4_stores"]
            ).sum()
        )
        # Consolidating Gurugram & Hyderabad from 4 -> 2 dark stores (assuming 100% demand retained; sensitivity at 85%)
        s4_consolidate_100 = s3_end_free_blr_mum_only + float(
            (
                ctrl_city.loc[ctrl_city["city"].isin(["Gurugram", "Hyderabad"]), "full_pop_var_cm"]
                - ctrl_city.loc[ctrl_city["city"].isin(["Gurugram", "Hyderabad"]), "fixed_2_stores"]
            ).sum()
        )
        s5_consolidate_85 = s3_end_free_blr_mum_only + float(
            (
                0.85 * ctrl_city.loc[ctrl_city["city"].isin(["Gurugram", "Hyderabad"]), "full_pop_var_cm"]
                - ctrl_city.loc[ctrl_city["city"].isin(["Gurugram", "Hyderabad"]), "fixed_2_stores"]
            ).sum()
        )

        scenarios = [
            {
                "scenario": "Status Quo (actual W9–W16, 50% free delivery, 16 stores)",
                "est_8wk_cm_inr": round(s1_actual_8w, 0),
                "annualized_cm_inr": round(s1_actual_8w * (52 / 8), 0),
                "notes": "Observed historical result",
            },
            {
                "scenario": "End Free Delivery (₹25 fee, keep all 16 stores)",
                "est_8wk_cm_inr": round(s2_end_free_all_4_stores, 0),
                "annualized_cm_inr": round(s2_end_free_all_4_stores * (52 / 8), 0),
                "notes": "Scaled control-group unit economics across 42K users",
            },
            {
                "scenario": "End Free Delivery + Consolidate GUR/HYD (4→2 stores, 100% retained)",
                "est_8wk_cm_inr": round(s4_consolidate_100, 0),
                "annualized_cm_inr": round(s4_consolidate_100 * (52 / 8), 0),
                "notes": "Assumes 2 dark stores per city can absorb ~45 orders/store-night",
            },
            {
                "scenario": "End Free Delivery + Consolidate GUR/HYD (4→2 stores, 85% retained)",
                "est_8wk_cm_inr": round(s5_consolidate_85, 0),
                "annualized_cm_inr": round(s5_consolidate_85 * (52 / 8), 0),
                "notes": "Conservative stress test with 15% demand drop from wider radius",
            },
            {
                "scenario": "End Free Delivery + Operate BLR & MUM Only (8 stores)",
                "est_8wk_cm_inr": round(s3_end_free_blr_mum_only, 0),
                "annualized_cm_inr": round(s3_end_free_blr_mum_only * (52 / 8), 0),
                "notes": "Immediately profitable baseline; exits GUR/HYD night window",
            },
        ]

        summary = {
            "night_vs_day": night_vs_day.to_dict(orient="records"),
            "by_hour": by_hour.to_dict(orient="records"),
            "by_city_night": by_city_night.to_dict(orient="records"),
            "by_city_group": by_city_group.to_dict(orient="records"),
            "by_store": by_store.to_dict(orient="records"),
            "by_week": by_week.to_dict(orient="records"),
            "by_group": by_group.to_dict(orient="records"),
            "breakeven": breakeven,
            "cfo_scenarios": scenarios,
            "negative_margin_stores_count": int((by_store["total_cm"] < 0).sum()),
            "total_night_stores": int(len(by_store)),
        }

        out_json = OUTPUTS_DIR / "unit_economics_summary.json"
        with out_json.open("w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)

        by_store.to_csv(OUTPUTS_DIR / "unit_economics_by_store.csv", index=False)
        by_city_night.to_csv(OUTPUTS_DIR / "unit_economics_by_city_night.csv", index=False)
        by_hour.to_csv(OUTPUTS_DIR / "unit_economics_by_hour.csv", index=False)
        pd.DataFrame(scenarios).to_csv(OUTPUTS_DIR / "cfo_scenarios.csv", index=False)

        print("Unit economics summary complete:")
        print(f"  Night CM/order: ₹{night_vs_day.loc[night_vs_day['day_night']=='Night','cm_per_order'].iloc[0]:,.2f} | "
              f"Day CM/order: ₹{night_vs_day.loc[night_vs_day['day_night']=='Day','cm_per_order'].iloc[0]:,.2f}")
        print(f"  Breakeven @ ₹25 fee: {breakeven['paid_25_fee_breakeven_orders_per_store_night']} orders/store-night | "
              f"@ ₹0 fee: {breakeven['free_delivery_breakeven_orders_per_store_night']} orders/store-night")
        print(f"  Negative-margin stores: {summary['negative_margin_stores_count']} / {summary['total_night_stores']}")
        for sc in scenarios:
            print(f"  Scenario | {sc['scenario']}: ₹{sc['est_8wk_cm_inr']:,.0f} (8 wk)")
        return summary
    finally:
        con.close()


if __name__ == "__main__":
    compute_unit_economics()
