"""Page 5: Data Quality Audit & Cleaning Transparency."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import load_json_output
from dashboard.components.theme import COLORS, render_kpi_card, style_figure


def render(filters: dict) -> None:
    st.subheader("Data Quality Audit & Cleaning Pipeline")
    st.caption("All raw data is preserved verbatim inside DuckDB `raw_*` tables. Counts are computed directly from the dataset.")

    dq = load_json_output("data_quality_report.json")
    if not dq:
        st.warning("Run `python src/cleaning/clean_data.py` to generate the data quality report.")
        return

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        render_kpi_card("Raw Rows", f"{dq['raw_total_rows']:,}", "orders.csv verbatim")
    with c2:
        render_kpi_card("Raw UTC Rows", f"{dq['raw_utc_rows']:,}", "legacy_pos ISO 'Z'", sentiment="neg")
    with c3:
        render_kpi_card("Duplicates Removed", f"{dq['duplicates']['duplicate_order_id_rows_removed']:,}", "1,133 exact + 2,569 cross-sys")
    with c4:
        render_kpi_card("City Spellings Fixed", f"{dq['raw_city_variants_changed']:,}", "9 messy aliases → 4 cities")
    with c5:
        render_kpi_card("Refunds Linked", f"{dq['refunds']['dedup_refund_rows']:,}", "All +6.0 hr offset!")
    with c6:
        render_kpi_card("Final Delivered", f"{dq['final_delivered_orders']:,}", "Clean analytical fact", sentiment="pos")

    # Cleaning waterfall funnel
    steps_df = pd.DataFrame(dq["cleaning_steps"])
    col1, col2 = st.columns([1.25, 1])
    with col1:
        fig_f = go.Figure(
            go.Bar(
                x=["Raw Rows", "After Dedup", "Excl. Refunds\n(Linked)", "Excl. Test\nOrders", "Final Delivered\n(Excl. Cancelled)"],
                y=[
                    dq["raw_total_rows"],
                    dq["duplicates"]["rows_after"],
                    dq["duplicates"]["rows_after"] - dq["refunds"]["dedup_refund_rows"],
                    dq["duplicates"]["rows_after"] - dq["refunds"]["dedup_refund_rows"] - dq["test_orders"]["dedup_test_rows"],
                    dq["final_delivered_orders"],
                ],
                marker_color=[COLORS["muted"], COLORS["day"], COLORS["warning"], COLORS["accent"], COLORS["positive"]],
                text=[
                    f"{dq['raw_total_rows']:,}",
                    f"{dq['duplicates']['rows_after']:,}",
                    f"{dq['duplicates']['rows_after'] - dq['refunds']['dedup_refund_rows']:,}",
                    f"{dq['duplicates']['rows_after'] - dq['refunds']['dedup_refund_rows'] - dq['test_orders']['dedup_test_rows']:,}",
                    f"{dq['final_delivered_orders']:,}",
                ],
                textposition="outside",
            )
        )
        fig_f.update_yaxes(title="Row Count", range=[0, dq["raw_total_rows"] * 1.15])
        st.plotly_chart(style_figure(fig_f, height=360, title="Row Count Waterfall: Raw to Cleaned Fact Table"), use_container_width=True)

    with col2:
        city_df = pd.DataFrame(dq["city_mapping"])
        messy = city_df[city_df["raw_city"] != city_df["city"]].sort_values("raw_row_count", ascending=True)
        fig_city = px.bar(
            messy,
            y="raw_city",
            x="raw_row_count",
            color="city",
            orientation="h",
            labels={"raw_row_count": "Raw Rows Standardized", "raw_city": "Messy Raw Value", "city": "Canonical City"},
        )
        st.plotly_chart(style_figure(fig_city, height=360, title="Messy City Spellings Standardized"), use_container_width=True)

    # Full step-by-step audit table
    st.markdown("#### Step-by-Step Cleaning Audit Log")
    st.dataframe(steps_df, use_container_width=True, hide_index=True)

    # Key data engineering findings
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("#### UTC vs IST Source Systems (Raw)")
        tz_df = pd.DataFrame(
            [
                {"Source System": "app (IST naive)", "Raw Rows": dq["raw_ist_rows"]},
                {"Source System": "legacy_pos (UTC 'Z')", "Raw Rows": dq["raw_utc_rows"]},
            ]
        )
        fig_tz = px.pie(
            tz_df,
            names="Source System",
            values="Raw Rows",
            hole=0.48,
            color_discrete_sequence=[COLORS["day"], COLORS["warning"]],
        )
        st.plotly_chart(style_figure(fig_tz, height=290, title="Timestamp Format Mix in Raw Orders"), use_container_width=True)

    with col_b:
        st.markdown("#### Referential Integrity & Store-Night Spine Checks")
        st.json(
            {
                "referential_integrity": dq["referential_integrity"],
                "store_nights_spine": dq["store_nights"],
                "refund_timestamp_offset_hours": {
                    "min": dq["refunds"]["refund_timestamp_offset_hours_min"],
                    "max": dq["refunds"]["refund_timestamp_offset_hours_max"],
                    "mean": dq["refunds"]["refund_timestamp_offset_hours_mean"],
                },
                "invalid_values": {
                    "invalid_status_rows": dq["invalid_status_rows"],
                    "invalid_gmv_rows": dq["invalid_gmv_rows"],
                    "invalid_discount_rows": dq["invalid_discount_rows"],
                    "invalid_delivery_minutes_rows": dq["invalid_delivery_minutes_rows"],
                },
            }
        )
