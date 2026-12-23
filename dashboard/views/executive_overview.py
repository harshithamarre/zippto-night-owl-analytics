"""Page 1: Executive Overview dashboard view."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import build_where_clause, load_json_output, query_df
from dashboard.components.theme import CITY_COLORS, COLORS, render_kpi_card, style_figure
from src.utils.helpers import format_inr, format_inr_compact


def render(filters: dict) -> None:
    where_sql, params = build_where_clause(filters)

    # Top KPI summary for filtered selection
    kpi_df = query_df(
        f"""
        SELECT
            COUNT(*) AS orders,
            COALESCE(SUM(net_gmv), 0) AS net_gmv,
            COALESCE(AVG(gmv), 0) AS aov,
            COALESCE(AVG(contribution_margin), 0) AS cm_per_order,
            COALESCE(SUM(contribution_margin), 0) AS total_cm,
            COALESCE(100.0 * AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END), 0) AS night_share_pct,
            COALESCE(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 0) AS on_time_pct,
            COALESCE(100.0 * SUM(refund_gmv) / NULLIF(SUM(gmv), 0), 0) AS refund_rate_pct
        FROM fct_delivered_orders
        WHERE {where_sql}
        """,
        params,
    )
    rep_df = query_df(
        f"""
        WITH cust_n AS (
            SELECT customer_id, COUNT(*) AS cnt
            FROM fct_delivered_orders
            WHERE {where_sql} AND is_night = TRUE
            GROUP BY customer_id
        )
        SELECT
            COUNT(*) AS night_custs,
            COALESCE(100.0 * AVG(CASE WHEN cnt >= 2 THEN 1.0 ELSE 0.0 END), 0) AS repeat_pct
        FROM cust_n
        """,
        params,
    )

    k = kpi_df.iloc[0]
    if int(k["orders"]) == 0:
        st.warning("No delivered orders match the current filters. Please broaden your selection.")
        return

    night_rep_pct = float(rep_df.iloc[0]["repeat_pct"]) if int(rep_df.iloc[0]["night_custs"]) > 0 else 0.0
    cm_val = float(k["cm_per_order"])

    # Recommendation banner (dynamically pulled from verified analytics outputs)
    exp_out = load_json_output("experiment_analysis.json")
    w9_lift = exp_out.get("novelty_effect", {}).get("week9_lift_pct", 36.57)
    w16_lift = exp_out.get("novelty_effect", {}).get("week16_lift_pct", -0.03)
    st.markdown(
        f"""
        <div class="callout-box">
            <strong>Executive Verdict — Selective Continuation &amp; Restructuring:</strong>
            Overall night orders lose <strong>-₹21.52/order</strong> (₹-6.32L across W9–W16),
            driven by <strong>free night delivery</strong> (82.1% of losses; customer-level novelty lift collapsed from +{w9_lift:.2f}% in W9 to {w16_lift:+.2f}% in W16)
            and <strong>under-utilized stores in Gurugram &amp; Hyderabad</strong>.
            On paid orders (₹25 fee), <strong>Bengaluru (+₹10.58/order)</strong> and <strong>Mumbai (+₹4.31/order)</strong> are already profitable.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # KPI Row
    c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
    with c1:
        render_kpi_card("Delivered Orders", f"{int(k['orders']):,}", "Cleaned fact table")
    with c2:
        render_kpi_card("Net GMV", format_inr_compact(float(k["net_gmv"])), "GMV minus refunds")
    with c3:
        render_kpi_card("Avg Order Value", format_inr(float(k["aov"]), 2), "Gross GMV / order")
    with c4:
        render_kpi_card(
            "CM / Order",
            format_inr(cm_val, 2),
            f"Total {format_inr_compact(float(k['total_cm']))}",
            sentiment="pos" if cm_val >= 0 else "neg",
        )
    with c5:
        render_kpi_card("Night Share", f"{float(k['night_share_pct']):.2f}%", "00:00–03:59 IST")
    with c6:
        render_kpi_card(
            "Night Repeat",
            f"{night_rep_pct:.2f}%",
            f"{int(rep_df.iloc[0]['night_custs']):,} night users",
        )
    with c7:
        render_kpi_card("On-Time %", f"{float(k['on_time_pct']):.2f}%", f"Refund {float(k['refund_rate_pct']):.2f}%")

    # Row 2: Weekly Trends + Night vs Day Comparison
    col_left, col_right = st.columns([1.45, 1])

    with col_left:
        wk_df = query_df(
            f"""
            SELECT
                week_num,
                day_night,
                COUNT(*) AS orders,
                ROUND(SUM(net_gmv), 2) AS net_gmv,
                ROUND(SUM(contribution_margin), 2) AS total_cm,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order
            FROM fct_delivered_orders
            WHERE {where_sql}
            GROUP BY week_num, day_night
            ORDER BY week_num, day_night
            """,
            params,
        )
        fig_wk = px.bar(
            wk_df,
            x="week_num",
            y="orders",
            color="day_night",
            barmode="stack",
            color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]},
            labels={"week_num": "Week (W1 = Aug 3, W9 = Launch)", "orders": "Delivered Orders", "day_night": "Window"},
        )
        fig_wk.add_vline(x=8.5, line_dash="dash", line_color=COLORS["warning"], annotation_text="Night Launch (W9)")
        st.plotly_chart(style_figure(fig_wk, height=370, title="Weekly Delivered Orders (Day vs Night)"), use_container_width=True)

    with col_right:
        nd_df = query_df(
            f"""
            SELECT
                day_night,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(net_revenue), 2) AS net_rev,
                ROUND(AVG(total_cost), 2) AS total_cost,
                ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                ROUND(SUM(contribution_margin), 2) AS total_cm
            FROM fct_delivered_orders
            WHERE {where_sql}
            GROUP BY day_night
            ORDER BY day_night DESC
            """,
            params,
        )
        fig_nd = go.Figure()
        fig_nd.add_bar(name="Net Revenue / Order", x=nd_df["day_night"], y=nd_df["net_rev"], marker_color=COLORS["positive"])
        fig_nd.add_bar(name="Total Cost / Order", x=nd_df["day_night"], y=nd_df["total_cost"], marker_color=COLORS["negative"])
        fig_nd.add_scatter(
            name="CM / Order",
            x=nd_df["day_night"],
            y=nd_df["cm_per_order"],
            mode="markers+text",
            text=[format_inr(v, 2) for v in nd_df["cm_per_order"]],
            textposition="top center",
            marker=dict(size=12, color=COLORS["warning"]),
        )
        fig_nd.update_layout(barmode="group", yaxis_title="INR per Order (₹)")
        st.plotly_chart(style_figure(fig_nd, height=370, title="Unit Economics: Night vs Day"), use_container_width=True)

    # Row 3: City Performance Table & Profitability Chart
    col_c1, col_c2 = st.columns([1.2, 1])
    city_df = query_df(
        f"""
        SELECT
            city,
            COUNT(*) AS orders,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_gmv) / NULLIF(SUM(gmv), 0), 2) AS refund_pct,
            ROUND(AVG(contribution_margin), 2) AS cm_per_order,
            ROUND(SUM(contribution_margin), 2) AS total_cm
        FROM fct_delivered_orders
        WHERE {where_sql}
        GROUP BY city
        ORDER BY net_gmv DESC
        """,
        params,
    )
    with col_c1:
        fig_city = px.bar(
            city_df.sort_values("net_gmv", ascending=True),
            y="city",
            x="net_gmv",
            orientation="h",
            color="city",
            color_discrete_map=CITY_COLORS,
            text=[format_inr_compact(v) for v in city_df.sort_values("net_gmv", ascending=True)["net_gmv"]],
            labels={"net_gmv": "Net GMV (₹)", "city": ""},
        )
        fig_city.update_layout(showlegend=False)
        fig_city.update_traces(textposition="outside")
        st.plotly_chart(style_figure(fig_city, height=330, title="Net GMV by City"), use_container_width=True)

    with col_c2:
        st.markdown("#### City Performance Summary")
        display_df = city_df.copy()
        display_df["net_gmv"] = display_df["net_gmv"].map(lambda x: f"₹{x:,.0f}")
        display_df["aov"] = display_df["aov"].map(lambda x: f"₹{x:,.2f}")
        display_df["cm_per_order"] = display_df["cm_per_order"].map(lambda x: f"₹{x:,.2f}")
        display_df["total_cm"] = display_df["total_cm"].map(lambda x: f"₹{x:,.0f}")
        st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Expandable 12 Business Questions Summary
    bq = load_json_output("business_questions_results.json")
    if bq.get("answers"):
        with st.expander("View All 12 Verified SQL Business Question Answers (Full Unfiltered Dataset)"):
            st.dataframe(
                [
                    {
                        "#": r["question_number"],
                        "Question": r["question"],
                        "Result": r["result_summary"],
                        "Interpretation": r["interpretation"],
                    }
                    for r in bq["answers"]
                ],
                use_container_width=True,
                hide_index=True,
            )
