"""Page 4: Free-Delivery Experiment & Novelty Decay Analysis."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import load_json_output
from dashboard.components.theme import COLORS, render_kpi_card, style_figure


def render(filters: dict) -> None:
    st.subheader("Free-Delivery Experiment & Weekly Novelty Decay")
    st.caption(
        "Customer-level randomized A/B test (N = 42,000 assigned users in `dim_experiment`). "
        "All hypothesis tests use customer-level aggregation—never treating orders as independent draws."
    )

    exp = load_json_output("experiment_analysis.json")
    if not exp:
        st.warning("Run `python src/analysis/experiment_analysis.py` to generate experiment outputs.")
        return

    bal = exp["balance_checks"]
    nov = exp["novelty_effect"]
    metrics_df = pd.DataFrame(exp["metrics"])
    wk_df = pd.DataFrame(nov["weekly_results"])

    # Balance check KPI row
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Treatment (`free_delivery`)", f"{bal['treatment_users']:,}", f"{bal['treatment_share_pct']:.2f}% of assigned users")
    with c2:
        render_kpi_card("Control (₹25 fee)", f"{bal['control_users']:,}", f"{100 - bal['treatment_share_pct']:.2f}% of assigned users")
    with c3:
        srm_ok = not bal["srm_detected_at_1pct"]
        render_kpi_card(
            "SRM Check (Binomial)",
            f"p = {bal['srm_binomial_p_value']:.4f}",
            "Balanced (no SRM)" if srm_ok else "SRM Alert!",
            sentiment="pos" if srm_ok else "neg",
        )
    with c4:
        city_ok = bal["city_balance_ok"]
        render_kpi_card(
            "City Balance (Chi-Square)",
            f"p = {bal['city_chi2_p_value']:.4f}",
            "Balanced across cities" if city_ok else "Imbalanced!",
            sentiment="pos" if city_ok else "neg",
        )

    st.markdown(
        f"""
        <div class="callout-warn">
            <strong>Novelty Decay Detected:</strong>
            {nov['conclusion']}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Row 1: Weekly Orders/User + Weekly Relative Lift % with 95% CI
    col1, col2 = st.columns(2)
    with col1:
        fig_wk = go.Figure()
        fig_wk.add_scatter(
            x=wk_df["week_num"],
            y=wk_df["treatment_rate"],
            mode="lines+markers",
            name="Free Delivery (Treatment)",
            line=dict(color=COLORS["treatment"], width=3),
        )
        fig_wk.add_scatter(
            x=wk_df["week_num"],
            y=wk_df["control_rate"],
            mode="lines+markers",
            name="Paid ₹25 Fee (Control)",
            line=dict(color=COLORS["control"], width=3, dash="dash"),
        )
        fig_wk.update_xaxes(dtick=1, title="Week Number (W9 = Launch)")
        fig_wk.update_yaxes(title="Night Orders per Assigned User")
        st.plotly_chart(style_figure(fig_wk, height=370, title="Weekly Night Orders per Assigned User"), use_container_width=True)

    with col2:
        bar_colors = [COLORS["positive"] if s else COLORS["muted"] for s in wk_df["significant_5pct"]]
        fig_lift = go.Figure()
        fig_lift.add_bar(
            x=wk_df["week_num"],
            y=wk_df["rel_lift_pct"],
            marker_color=bar_colors,
            text=[f"+{v:.1f}%" if v >= 0 else f"{v:.1f}%" for v in wk_df["rel_lift_pct"]],
            textposition="outside",
            name="Weekly Lift % (Green = p<0.05)",
        )
        fig_lift.add_hline(y=0, line_color="#94A3B8", line_dash="dot")
        fig_lift.update_xaxes(dtick=1, title="Week Number (W9 = Launch)")
        fig_lift.update_yaxes(title="Relative Lift vs Control (%)")
        st.plotly_chart(style_figure(fig_lift, height=370, title="Weekly Treatment Lift % (Novelty Decay Curve)"), use_container_width=True)

    # Row 2: Hypothesis Test Results Table + Treatment vs Control Bar
    st.markdown("#### Customer-Level Hypothesis Test Results (8-Week Aggregate)")
    disp = metrics_df[
        [
            "metric",
            "treatment_mean",
            "control_mean",
            "abs_diff",
            "rel_lift_pct",
            "ci95_low_welch",
            "ci95_high_welch",
            "p_value",
            "statistically_significant_5pct",
        ]
    ].copy()
    disp["p_value"] = disp["p_value"].map(lambda p: f"{p:.4e}" if p < 0.001 else f"{p:.4f}")
    st.dataframe(disp, use_container_width=True, hide_index=True)

    # Randomization City Balance Chart
    city_bal = pd.DataFrame(bal["city_distribution"])
    if not city_bal.empty:
        melted = city_bal.melt(id_vars="city", var_name="experiment_group", value_name="users")
        fig_bal = px.bar(
            melted,
            x="city",
            y="users",
            color="experiment_group",
            barmode="group",
            color_discrete_map={"control": COLORS["control"], "free_delivery": COLORS["treatment"]},
            labels={"users": "Assigned Users", "city": ""},
        )
        st.plotly_chart(style_figure(fig_bal, height=300, title="Randomization Balance Check: Assigned Users by City"), use_container_width=True)

    # Bonus A Daytime Comparison
    ba = exp.get("bonus_a_daytime_comparison", {})
    if ba:
        with st.expander("Bonus A: Do Night Users Order More During the Day?"):
            st.info(ba.get("caveat", ""))
            st.dataframe(
                pd.DataFrame([ba["pre_launch_day_orders"], ba["post_launch_day_orders"]])[
                    ["metric", "treatment_mean", "control_mean", "abs_diff", "rel_lift_pct", "p_value"]
                ].rename(columns={"treatment_mean": "night_user_mean", "control_mean": "non_night_user_mean"}),
                use_container_width=True,
                hide_index=True,
            )
