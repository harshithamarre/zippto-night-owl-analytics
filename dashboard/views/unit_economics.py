"""Page 3: Unit Economics, Cost Allocation & Store Drill-Down."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import build_where_clause, load_json_output, query_df
from dashboard.components.theme import CITY_COLORS, COLORS, render_kpi_card, style_figure
from src.utils.helpers import format_inr, format_inr_compact


def render(filters: dict) -> None:
    where_sql, params = build_where_clause(filters)
    st.subheader("Unit Economics & Profitability Waterfall")
    st.caption(
        "Cost Sheet Formula: Net Revenue = 22% × (GMV − Discount) + Delivery Fee · "
        "CM = Net Revenue − Rider Cost − Packaging (₹7) − Night Store Cost (₹2,300/store-night allocated)."
    )

    pnl = query_df(
        f"""
        SELECT
            COUNT(*) AS orders,
            COALESCE(SUM(gmv), 0) AS gmv,
            COALESCE(SUM(discount), 0) AS discount,
            COALESCE(SUM(refund_gmv), 0) AS refunds,
            COALESCE(SUM(delivery_fee), 0) AS delivery_fee,
            COALESCE(SUM(net_revenue), 0) AS net_revenue,
            COALESCE(SUM(rider_cost), 0) AS rider_cost,
            COALESCE(SUM(packaging_cost), 0) AS packaging_cost,
            COALESCE(SUM(night_store_cost_alloc), 0) AS store_cost,
            COALESCE(SUM(variable_cm), 0) AS variable_cm,
            COALESCE(SUM(contribution_margin), 0) AS total_cm,
            COALESCE(AVG(contribution_margin), 0) AS cm_per_order,
            COALESCE(AVG(contribution_margin_ref_adj), 0) AS cm_ref_adj_per_order
        FROM fct_delivered_orders
        WHERE {where_sql}
        """,
        params,
    )
    p = pnl.iloc[0]
    if int(p["orders"]) == 0:
        st.warning("No orders match the current filters.")
        return

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Net Revenue", format_inr_compact(float(p["net_revenue"])), f"{format_inr(p['net_revenue']/p['orders'], 2)}/order")
    with c2:
        var_cost = float(p["rider_cost"]) + float(p["packaging_cost"])
        render_kpi_card("Variable Cost", format_inr_compact(var_cost), f"Rider + Pkg ({format_inr(var_cost/p['orders'], 2)}/ord)")
    with c3:
        render_kpi_card("Fixed Store Cost", format_inr_compact(float(p["store_cost"])), f"{format_inr(p['store_cost']/p['orders'], 2)}/order")
    with c4:
        cm_val = float(p["total_cm"])
        render_kpi_card(
            "Contribution Margin",
            format_inr_compact(cm_val),
            f"{format_inr(float(p['cm_per_order']), 2)}/order",
            sentiment="pos" if cm_val >= 0 else "neg",
        )
    with c5:
        ref_adj = float(p["cm_ref_adj_per_order"])
        render_kpi_card(
            "Refund-Adj CM / Ord",
            format_inr(ref_adj, 2),
            "Sensitivity (−22% of refund GMV)",
            sentiment="pos" if ref_adj >= 0 else "neg",
        )

    # Row 1: Waterfall + Hourly CM
    col1, col2 = st.columns(2)
    with col1:
        wf_fig = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["absolute", "relative", "relative", "relative", "total"],
                x=["Net Revenue", "Rider Cost", "Packaging Cost", "Night Store Cost", "Contribution Margin"],
                y=[
                    float(p["net_revenue"]),
                    -float(p["rider_cost"]),
                    -float(p["packaging_cost"]),
                    -float(p["store_cost"]),
                    float(p["total_cm"]),
                ],
                text=[
                    format_inr_compact(float(p["net_revenue"])),
                    format_inr_compact(-float(p["rider_cost"])),
                    format_inr_compact(-float(p["packaging_cost"])),
                    format_inr_compact(-float(p["store_cost"])),
                    format_inr_compact(float(p["total_cm"])),
                ],
                textposition="outside",
                increasing=dict(marker=dict(color=COLORS["positive"])),
                decreasing=dict(marker=dict(color=COLORS["negative"])),
                totals=dict(marker=dict(color=COLORS["night"] if float(p["total_cm"]) >= 0 else COLORS["negative"])),
            )
        )
        wf_fig.update_yaxes(title="INR (₹)")
        st.plotly_chart(style_figure(wf_fig, height=370, title="Revenue vs Operating Cost Waterfall"), use_container_width=True)

    with col2:
        hr_cm = query_df(
            f"""
            SELECT
                hour_ist,
                day_night,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(AVG(variable_cm), 2) AS var_cm_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_alloc,
                COUNT(*) AS orders
            FROM fct_delivered_orders
            WHERE {where_sql}
            GROUP BY hour_ist, day_night
            ORDER BY hour_ist
            """,
            params,
        )
        fig_hr = go.Figure()
        bar_colors = [COLORS["positive"] if v >= 0 else COLORS["negative"] for v in hr_cm["cm_per_order"]]
        fig_hr.add_bar(
            x=hr_cm["hour_ist"],
            y=hr_cm["cm_per_order"],
            name="CM / Order (incl. fixed store)",
            marker_color=bar_colors,
        )
        fig_hr.add_scatter(
            x=hr_cm["hour_ist"],
            y=hr_cm["var_cm_per_order"],
            name="Variable CM / Order",
            mode="lines+markers",
            line=dict(color=COLORS["warning"], width=2),
        )
        fig_hr.add_hline(y=0, line_color="#94A3B8", line_dash="dot")
        fig_hr.update_xaxes(dtick=1, title="Hour of Day (IST)")
        fig_hr.update_yaxes(title="CM per Order (₹)")
        st.plotly_chart(style_figure(fig_hr, height=370, title="Contribution Margin by Hour (Fixed vs Variable)"), use_container_width=True)

    # Row 2: City Night CM split by Experiment Group + Store Profitability
    col3, col4 = st.columns(2)
    with col3:
        cg = query_df(
            f"""
            SELECT
                city,
                experiment_group,
                COUNT(*) AS night_orders,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(SUM(contribution_margin), 2) AS total_cm
            FROM fct_delivered_orders
            WHERE {where_sql} AND is_night = TRUE
            GROUP BY city, experiment_group
            ORDER BY city, experiment_group
            """,
            params,
        )
        if not cg.empty:
            fig_cg = px.bar(
                cg,
                x="city",
                y="cm_per_order",
                color="experiment_group",
                barmode="group",
                color_discrete_map={"control": COLORS["positive"], "free_delivery": COLORS["negative"]},
                text=[format_inr(v, 2) for v in cg["cm_per_order"]],
                labels={"cm_per_order": "Night CM / Order (₹)", "city": "", "experiment_group": "Group"},
            )
            fig_cg.add_hline(y=0, line_color="#94A3B8", line_dash="dot")
            fig_cg.update_traces(textposition="outside")
            st.plotly_chart(
                style_figure(fig_cg, height=370, title="Night CM/Order by City & Delivery Fee Group"),
                use_container_width=True,
            )
        else:
            st.info("Select night hours to inspect city × experiment-group night profitability.")

    with col4:
        st_df = query_df(
            f"""
            SELECT
                store_id,
                city,
                COUNT(*) AS orders,
                ROUND(SUM(contribution_margin), 2) AS total_cm,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(AVG(night_store_cost_alloc), 2) AS store_alloc_per_order
            FROM fct_delivered_orders
            WHERE {where_sql} AND is_night = TRUE
            GROUP BY store_id, city
            ORDER BY total_cm ASC
            """,
            params,
        )
        if not st_df.empty:
            fig_st = px.bar(
                st_df,
                y="store_id",
                x="total_cm",
                orientation="h",
                color="city",
                color_discrete_map=CITY_COLORS,
                labels={"total_cm": "Total Night CM (₹)", "store_id": "Store"},
            )
            fig_st.add_vline(x=0, line_color="#94A3B8", line_dash="dot")
            st.plotly_chart(
                style_figure(fig_st, height=370, title="Store-Level Night Contribution Margin (Drill-Down)"),
                use_container_width=True,
            )
        else:
            st.info("Select night hours to view store-level night profitability.")

    # CFO Restructuring Scenarios & Breakeven (full-dataset model)
    ue = load_json_output("unit_economics_summary.json")
    if ue.get("breakeven"):
        be = ue["breakeven"]
        st.markdown("#### Breakeven Density & Restructuring Scenarios (Full Post-Launch Dataset)")
        b1, b2, b3 = st.columns(3)
        with b1:
            render_kpi_card(
                "Breakeven @ ₹25 Fee (Control)",
                f"{be['paid_25_fee_breakeven_orders_per_store_night']:.1f} ord/night",
                f"Var CM ₹{be['paid_25_fee_var_cm_per_order']:.2f} vs ₹2,300 fixed",
                sentiment="pos",
            )
        with b2:
            render_kpi_card(
                "Breakeven Blended (50/50)",
                f"{be['blended_breakeven_orders_per_store_night']:.1f} ord/night",
                f"Var CM ₹{be['blended_var_cm_per_order']:.2f} vs ₹2,300 fixed",
            )
        with b3:
            render_kpi_card(
                "Breakeven @ ₹0 Fee (Free Deliv)",
                f"{be['free_delivery_breakeven_orders_per_store_night']:.1f} ord/night",
                f"Var CM ₹{be['free_delivery_var_cm_per_order']:.2f} vs ₹2,300 fixed",
                sentiment="neg",
            )

        if ue.get("cfo_scenarios"):
            st.dataframe(ue["cfo_scenarios"], use_container_width=True, hide_index=True)
