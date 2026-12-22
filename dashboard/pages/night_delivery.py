"""Page 2: Night Delivery Deep-Dive Analysis."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import build_where_clause, query_df
from dashboard.components.theme import COLORS, render_kpi_card, style_figure
from src.utils.helpers import format_inr, format_inr_compact


def render(filters: dict) -> None:
    where_sql, params = build_where_clause(filters)

    st.subheader("Night Delivery Operations & Customer Behavior")
    st.caption("Night = 00:00:00–03:59:59 IST · Day = all other hours · Refunds linked to parent order timestamp.")

    # Side-by-side KPI comparison
    nd = query_df(
        f"""
        SELECT
            day_night,
            COUNT(*) AS orders,
            ROUND(SUM(gmv), 2) AS gmv,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
            ROUND(100.0 * SUM(refund_gmv) / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct,
            COUNT(DISTINCT customer_id) AS unique_customers
        FROM fct_delivered_orders
        WHERE {where_sql}
        GROUP BY day_night
        ORDER BY day_night DESC
        """,
        params,
    )
    if nd.empty:
        st.warning("No records match the current filters.")
        return

    rep_df = query_df(
        f"""
        WITH cust AS (
            SELECT day_night, customer_id, COUNT(*) AS cnt
            FROM fct_delivered_orders
            WHERE {where_sql}
            GROUP BY day_night, customer_id
        )
        SELECT
            day_night,
            COUNT(*) AS customers,
            ROUND(100.0 * AVG(CASE WHEN cnt >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_rate_pct
        FROM cust
        GROUP BY day_night
        """,
        params,
    )
    rep_map = dict(zip(rep_df["day_night"], rep_df["repeat_rate_pct"]))

    cols = st.columns(len(nd) * 2)
    idx = 0
    for _, row in nd.iterrows():
        lbl = row["day_night"]
        with cols[idx]:
            render_kpi_card(
                f"{lbl} Orders",
                f"{int(row['orders']):,}",
                f"Net GMV {format_inr_compact(float(row['net_gmv']))}",
            )
        with cols[idx + 1]:
            render_kpi_card(
                f"{lbl} Repeat / On-Time",
                f"{rep_map.get(lbl, 0):.1f}% / {row['on_time_pct']:.1f}%",
                f"AOV {format_inr(float(row['aov']), 2)} · Refund {row['refund_rate_pct']:.2f}%",
            )
        idx += 2

    # Hourly order volume & GMV
    hr_df = query_df(
        f"""
        SELECT
            hour_ist,
            day_night,
            COUNT(*) AS orders,
            ROUND(SUM(gmv), 2) AS gmv,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_gmv) / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct
        FROM fct_delivered_orders
        WHERE {where_sql}
        GROUP BY hour_ist, day_night
        ORDER BY hour_ist
        """,
        params,
    )
    c1, c2 = st.columns(2)
    with c1:
        fig_hr = px.bar(
            hr_df,
            x="hour_ist",
            y="orders",
            color="day_night",
            color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]},
            labels={"hour_ist": "Hour of Day (IST)", "orders": "Delivered Orders", "day_night": "Window"},
        )
        fig_hr.update_xaxes(dtick=1)
        st.plotly_chart(style_figure(fig_hr, height=370, title="Orders by Hour of Day (IST)"), use_container_width=True)

    with c2:
        fig_ont = go.Figure()
        for dn, color in [("Night", COLORS["night"]), ("Day", COLORS["day"])]:
            sub = hr_df[hr_df["day_night"] == dn]
            if not sub.empty:
                fig_ont.add_scatter(
                    x=sub["hour_ist"],
                    y=sub["on_time_pct"],
                    mode="lines+markers",
                    name=f"{dn} On-Time %",
                    line=dict(color=color, width=2.5),
                )
        fig_ont.update_xaxes(dtick=1, title="Hour of Day (IST)")
        fig_ont.update_yaxes(title="On-Time Delivery %")
        st.plotly_chart(style_figure(fig_ont, height=370, title="On-Time Delivery % by Hour"), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        fig_aov = px.bar(
            nd,
            x="day_night",
            y="aov",
            color="day_night",
            color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]},
            text=[format_inr(v, 2) for v in nd["aov"]],
            labels={"day_night": "", "aov": "Average Order Value (₹)"},
        )
        fig_aov.update_traces(textposition="outside")
        fig_aov.update_layout(showlegend=False)
        st.plotly_chart(style_figure(fig_aov, height=330, title="Average Order Value (GMV)"), use_container_width=True)

    with c4:
        fig_ref = px.bar(
            nd,
            x="day_night",
            y="refund_rate_pct",
            color="day_night",
            color_discrete_map={"Night": COLORS["negative"], "Day": COLORS["warning"]},
            text=[f"{v:.2f}%" for v in nd["refund_rate_pct"]],
            labels={"day_night": "", "refund_rate_pct": "Refund Rate (% of GMV)"},
        )
        fig_ref.update_traces(textposition="outside")
        fig_ref.update_layout(showlegend=False)
        st.plotly_chart(style_figure(fig_ref, height=330, title="Refund Rate (Attributed to Parent Order)"), use_container_width=True)

    # Drill-down by City & Day of Week
    dow_df = query_df(
        f"""
        SELECT
            day_of_week,
            day_of_week_num,
            city,
            COUNT(*) AS orders
        FROM fct_delivered_orders
        WHERE {where_sql} AND is_night = TRUE
        GROUP BY day_of_week, day_of_week_num, city
        ORDER BY day_of_week_num
        """,
        params,
    )
    if not dow_df.empty:
        piv = dow_df.pivot(index="city", columns="day_of_week", values="orders").fillna(0)
        ordered_days = [d for d in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] if d in piv.columns]
        piv = piv[ordered_days]
        fig_hm = px.imshow(
            piv,
            text_auto=True,
            aspect="auto",
            color_continuous_scale="Purples",
            labels={"x": "Day of Week", "y": "City", "color": "Night Orders"},
        )
        st.plotly_chart(style_figure(fig_hm, height=290, title="Night Order Demand Heatmap (City × Day of Week)"), use_container_width=True)
