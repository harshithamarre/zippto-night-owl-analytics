"""ZIPPTO NIGHT OWL — Enterprise Business Intelligence Dashboard (Streamlit)."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.components.data_loader import load_filter_options
from dashboard.components.theme import apply_custom_css
from dashboard.pages import (
    ask_the_data,
    bonus_forecast,
    data_quality,
    executive_overview,
    experiment_analysis,
    night_delivery,
    unit_economics,
)

st.set_page_config(
    page_title="Zippto Night Owl | Analytics & GenAI BI",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_custom_css()

PAGES = {
    "Executive Overview": executive_overview.render,
    "Night Delivery Analysis": night_delivery.render,
    "Unit Economics": unit_economics.render,
    "Experiment Analysis": experiment_analysis.render,
    "Data Quality": data_quality.render,
    "Ask the Data (GenAI)": ask_the_data.render,
    "Demand Forecast (Bonus)": bonus_forecast.render,
}


def main() -> None:
    st.markdown(
        """
        <div class="hero-banner">
            <p class="hero-title">🦉 ZIPPTO NIGHT OWL</p>
            <p class="hero-sub">Night Delivery Profitability &amp; Growth Intelligence · Midnight–4 AM IST (W1–W16, Aug 3 – Nov 22, 2026)</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    opts = load_filter_options()

    with st.sidebar:
        st.markdown("### Navigation")
        page_name = st.radio("Select View", list(PAGES.keys()), label_visibility="collapsed")

        st.markdown("---")
        st.markdown("### Global Filters")
        st.caption("Filters dynamically query the cleaned DuckDB analytical warehouse.")

        preset = st.selectbox(
            "Period Preset",
            ["Post-Launch (W9–W16)", "All 16 Weeks (W1–W16)", "Pre-Launch (W1–W8)"],
            index=0,
        )
        if preset == "Post-Launch (W9–W16)":
            default_weeks = [w for w in opts["weeks"] if w >= 9]
        elif preset == "Pre-Launch (W1–W8)":
            default_weeks = [w for w in opts["weeks"] if w <= 8]
        else:
            default_weeks = opts["weeks"]

        sel_cities = st.multiselect("City", opts["cities"], default=opts["cities"])
        sel_day_night = st.radio("Day / Night Window", ["All", "Night", "Day"], horizontal=True)
        sel_weeks = st.multiselect("Weeks", opts["weeks"], default=default_weeks)
        sel_bands = st.multiselect("Hour Band", opts["hour_bands"], default=opts["hour_bands"])
        sel_groups = st.multiselect(
            "Experiment Group", opts["experiment_groups"], default=opts["experiment_groups"]
        )
        sel_dates = st.date_input(
            "Date Range (IST)",
            value=(opts["min_date"], opts["max_date"]),
            min_value=opts["min_date"],
            max_value=opts["max_date"],
        )

        st.markdown("---")
        st.caption("Zippto Night Owl v1.1 · DuckDB + Plotly + Streamlit")

    filters = {
        "cities": sel_cities,
        "day_night": sel_day_night,
        "weeks": sel_weeks,
        "hour_bands": sel_bands,
        "experiment_groups": sel_groups,
        "date_range": sel_dates if isinstance(sel_dates, tuple) else (opts["min_date"], opts["max_date"]),
    }

    PAGES[page_name](filters)


if __name__ == "__main__":
    main()
