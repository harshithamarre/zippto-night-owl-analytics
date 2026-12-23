"""Page 7: Bonus B — 4-Week Night Demand Forecast."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import load_json_output
from dashboard.components.theme import COLORS, render_kpi_card, style_figure


def render(filters: dict) -> None:
    st.subheader("4-Week Night Order Demand Forecast (Bonus B)")
    st.caption("Trained on historical daily night orders (56 post-launch days) with 14-day time-based holdout validation.")

    fc = load_json_output("demand_forecast.json")
    if not fc:
        st.warning("Run `python src/analysis/experiment_analysis.py` to generate forecast outputs.")
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Selected Model", fc["best_model"].split("(")[0].strip(), "Lowest holdout RMSE")
    with c2:
        render_kpi_card("28-Day Total Forecast", f"{int(fc['total_forecast_28d_orders']):,}", "Next 4 weeks (Nov 23–Dec 20)")
    with c3:
        render_kpi_card("Avg Daily Forecast", f"{fc['avg_daily_forecast_orders']:.1f}", f"Recent 14d actual: {fc['recent_14d_avg_actual']:.1f}")
    with c4:
        best_eval = fc["model_evaluation"][0]
        render_kpi_card("Holdout MAPE", f"{best_eval['mape_pct']:.2f}%", f"RMSE {best_eval['rmse']} · MAE {best_eval['mae']}")

    hist_df = pd.DataFrame(fc["history"])
    fc_df = pd.DataFrame(fc["forecast_28d"])
    hold_df = pd.DataFrame(fc["holdout_comparison"])

    # Forecast chart with 80% & 95% PIs
    fig = go.Figure()
    fig.add_scatter(
        x=hist_df["date"],
        y=hist_df["actual_orders"],
        name="Actual Night Orders",
        mode="lines+markers",
        line=dict(color=COLORS["day"], width=2.2),
    )
    fig.add_scatter(
        x=fc_df["date"],
        y=fc_df["pi95_high"],
        mode="lines",
        line=dict(width=0),
        showlegend=False,
        hoverinfo="skip",
    )
    fig.add_scatter(
        x=fc_df["date"],
        y=fc_df["pi95_low"],
        mode="lines",
        line=dict(width=0),
        fill="tonexty",
        fillcolor="rgba(99,102,241,0.16)",
        name="95% Prediction Interval",
    )
    fig.add_scatter(
        x=fc_df["date"],
        y=fc_df["pi80_high"],
        mode="lines",
        line=dict(width=0),
        showlegend=False,
        hoverinfo="skip",
    )
    fig.add_scatter(
        x=fc_df["date"],
        y=fc_df["pi80_low"],
        mode="lines",
        line=dict(width=0),
        fill="tonexty",
        fillcolor="rgba(99,102,241,0.28)",
        name="80% Prediction Interval",
    )
    fig.add_scatter(
        x=fc_df["date"],
        y=fc_df["forecast_orders"],
        name=f"Forecast ({fc['best_model']})",
        mode="lines+markers",
        line=dict(color=COLORS["night"], width=2.8, dash="dash"),
    )
    fig.update_yaxes(title="Daily Night Orders")
    st.plotly_chart(style_figure(fig, height=400, title="Daily Night Demand: History + 28-Day Forecast"), use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### Holdout Model Comparison (Last 14 Days)")
        st.dataframe(pd.DataFrame(fc["model_evaluation"]), use_container_width=True, hide_index=True)
    with col2:
        st.markdown("#### Holdout Actual vs Predictions")
        fig_h = go.Figure()
        fig_h.add_scatter(x=hold_df["date"], y=hold_df["actual"], name="Actual", line=dict(color="#E2E8F0", width=2.5))
        fig_h.add_scatter(x=hold_df["date"], y=hold_df["seasonal_naive"], name="Seasonal Naive", line=dict(dash="dot"))
        fig_h.add_scatter(x=hold_df["date"], y=hold_df["holt_winters"], name="Holt-Winters")
        fig_h.add_scatter(x=hold_df["date"], y=hold_df["sarima"], name="SARIMA")
        st.plotly_chart(style_figure(fig_h, height=280, title="14-Day Backtest"), use_container_width=True)

    st.markdown("#### Forecast Assumptions")
    for a in fc.get("assumptions", []):
        st.markdown(f"- {a}")
