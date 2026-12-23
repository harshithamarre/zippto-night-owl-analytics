
"""ZIPPTO NIGHT OWL — Enterprise Business Intelligence Dashboard."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import streamlit as st


# =========================================================
# PROJECT CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# =========================================================
# IMPORTS
# =========================================================

from dashboard.components.data_loader import load_filter_options
from dashboard.components.theme import apply_custom_css

from dashboard.views import (
    ask_the_data,
    bonus_forecast,
    data_quality,
    executive_overview,
    experiment_analysis,
    night_delivery,
    unit_economics,
)


# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="Zippto Night Owl | Analytics & GenAI BI",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_custom_css()


# =========================================================
# DASHBOARD PAGES
# =========================================================

PAGES = {
    "Executive Overview": executive_overview.render,
    "Night Delivery Analysis": night_delivery.render,
    "Unit Economics": unit_economics.render,
    "Experiment Analysis": experiment_analysis.render,
    "Data Quality": data_quality.render,
    "Ask the Data (GenAI)": ask_the_data.render,
    "Demand Forecast": bonus_forecast.render,
}


# =========================================================
# NAVIGATION GROUPS
# =========================================================

NAV_GROUPS = {
    "OVERVIEW": [
        "Executive Overview",
    ],
    "ANALYTICS": [
        "Night Delivery Analysis",
        "Unit Economics",
        "Experiment Analysis",
        "Data Quality",
    ],
    "INTELLIGENCE": [
        "Ask the Data (GenAI)",
        "Demand Forecast",
    ],
}


# =========================================================
# NAVIGATION LABELS
# =========================================================

NAV_LABELS = {
    "Executive Overview": "🏠  Executive Overview",
    "Night Delivery Analysis": "🌙  Night Delivery Analysis",
    "Unit Economics": "💰  Unit Economics",
    "Experiment Analysis": "🧪  Experiment Analysis",
    "Data Quality": "🛡️  Data Quality",
    "Ask the Data (GenAI)": "🤖  Ask the Data (GenAI)",
    "Demand Forecast": "📈  Demand Forecast",
}


# =========================================================
# PERIOD PRESET HELPERS
# =========================================================

PERIOD_PRESETS = [
    "Post-Launch (W9–W16)",
    "All 16 Weeks (W1–W16)",
    "Pre-Launch (W1–W8)",
]


def get_period_selection(opts: dict, preset: str):
    """
    Return the weeks and date range corresponding
    to the selected period preset.

    Assumption:
    W1 starts on opts['min_date'].
    Each project week contains seven consecutive days.
    """

    all_weeks = sorted(opts["weeks"])

    if preset == "Post-Launch (W9–W16)":
        start_week = 9
        end_week = 16

    elif preset == "Pre-Launch (W1–W8)":
        start_week = 1
        end_week = 8

    else:
        start_week = 1
        end_week = 16

    selected_weeks = [
        week
        for week in all_weeks
        if start_week <= week <= end_week
    ]

    min_date = opts["min_date"]
    max_date = opts["max_date"]

    start_date = min_date + timedelta(
        days=(start_week - 1) * 7
    )

    end_date = min(
        max_date,
        min_date + timedelta(days=end_week * 7 - 1),
    )

    start_date = max(start_date, min_date)

    return selected_weeks, (start_date, end_date)


def apply_period_preset(opts: dict):
    """
    Synchronize Weeks and Date Range whenever
    the Period Preset selection changes.
    """

    preset = st.session_state["period_preset"]

    selected_weeks, selected_dates = get_period_selection(
        opts,
        preset,
    )

    st.session_state["filter_weeks"] = selected_weeks

    st.session_state["filter_date_range"] = selected_dates


# =========================================================
# NAVIGATION CALLBACK
# =========================================================

def select_page(page: str) -> None:
    """Update the selected dashboard page."""

    st.session_state["selected_page"] = page


# =========================================================
# INITIALIZE FILTER STATE
# =========================================================

def initialize_filter_state(opts: dict) -> None:
    """
    Initialize global filter values only once.

    Existing user selections are preserved on reruns.
    """

    if "period_preset" not in st.session_state:
        st.session_state["period_preset"] = (
            "Post-Launch (W9–W16)"
        )

    if "filter_cities" not in st.session_state:
        st.session_state["filter_cities"] = opts["cities"]

    if "filter_day_night" not in st.session_state:
        st.session_state["filter_day_night"] = "All"

    if "filter_weeks" not in st.session_state:
        weeks, _ = get_period_selection(
            opts,
            st.session_state["period_preset"],
        )
        st.session_state["filter_weeks"] = weeks

    if "filter_hour_bands" not in st.session_state:
        st.session_state["filter_hour_bands"] = (
            opts["hour_bands"]
        )

    if "filter_experiment_groups" not in st.session_state:
        st.session_state["filter_experiment_groups"] = (
            opts["experiment_groups"]
        )

    if "filter_date_range" not in st.session_state:
        _, dates = get_period_selection(
            opts,
            st.session_state["period_preset"],
        )
        st.session_state["filter_date_range"] = dates


# =========================================================
# MAIN APPLICATION
# =========================================================

def main() -> None:

    # -----------------------------------------------------
    # MAIN HEADER
    # -----------------------------------------------------

    st.title("🦉 ZIPPTO NIGHT OWL")

    st.caption(
        "Night Delivery Profitability & Growth Intelligence"
        " · Midnight–4 AM IST"
        " · W1–W16 (Aug 3 – Nov 22, 2026)"
    )

    st.divider()

    # -----------------------------------------------------
    # LOAD FILTER OPTIONS
    # -----------------------------------------------------

    opts = load_filter_options()

    # Initialize state before creating widgets.
    initialize_filter_state(opts)

    # -----------------------------------------------------
    # SIDEBAR
    # -----------------------------------------------------

    with st.sidebar:

        st.markdown("## 🦉 ZIPPTO")

        st.caption("NIGHT OWL · BUSINESS INTELLIGENCE")

        st.divider()

        # -------------------------------------------------
        # NAVIGATION
        # -------------------------------------------------

        st.markdown("### Navigation")

        if "selected_page" not in st.session_state:
            st.session_state["selected_page"] = (
                "Executive Overview"
            )

        page_name = st.session_state["selected_page"]

        if page_name not in PAGES:
            page_name = "Executive Overview"
            st.session_state["selected_page"] = page_name

        for group_name, group_pages in NAV_GROUPS.items():

            st.markdown(f"**{group_name}**")

            for page in group_pages:

                st.button(
                    NAV_LABELS[page],
                    key=f"nav_{page}",
                    use_container_width=True,
                    type=(
                        "primary"
                        if page_name == page
                        else "secondary"
                    ),
                    on_click=select_page,
                    args=(page,),
                )

        st.divider()

        # -------------------------------------------------
        # GLOBAL FILTERS
        # -------------------------------------------------

        st.markdown("### Global Filters")

        st.caption(
            "Filters dynamically query the cleaned "
            "DuckDB analytical warehouse."
        )

        # PERIOD PRESET
        st.selectbox(
            "Period Preset",
            options=PERIOD_PRESETS,
            key="period_preset",
            on_change=apply_period_preset,
            args=(opts,),
        )

        # CITY FILTER
        sel_cities = st.multiselect(
            "City",
            options=opts["cities"],
            key="filter_cities",
        )

        # DAY / NIGHT FILTER
        sel_day_night = st.radio(
            "Day / Night Window",
            options=["All", "Night", "Day"],
            horizontal=True,
            key="filter_day_night",
        )

        # WEEK FILTER
        sel_weeks = st.multiselect(
            "Weeks",
            options=opts["weeks"],
            key="filter_weeks",
        )

        # HOUR BAND FILTER
        sel_bands = st.multiselect(
            "Hour Band",
            options=opts["hour_bands"],
            key="filter_hour_bands",
        )

        # EXPERIMENT GROUP FILTER
        sel_groups = st.multiselect(
            "Experiment Group",
            options=opts["experiment_groups"],
            key="filter_experiment_groups",
        )

        # DATE RANGE FILTER
        sel_dates = st.date_input(
            "Date Range (IST)",
            min_value=opts["min_date"],
            max_value=opts["max_date"],
            key="filter_date_range",
        )

        st.divider()

        st.caption(
            "Zippto Night Owl v1.1 · DuckDB + Plotly + Streamlit"
        )

    # -----------------------------------------------------
    # NORMALIZE DATE RANGE
    # -----------------------------------------------------

    if isinstance(sel_dates, (tuple, list)):

        if len(sel_dates) == 2:
            normalized_dates = (
                sel_dates[0],
                sel_dates[1],
            )

        elif len(sel_dates) == 1:
            normalized_dates = (
                sel_dates[0],
                sel_dates[0],
            )

        else:
            normalized_dates = (
                opts["min_date"],
                opts["max_date"],
            )

    else:
        normalized_dates = (
            sel_dates,
            sel_dates,
        )

    # -----------------------------------------------------
    # GLOBAL FILTER DICTIONARY
    # -----------------------------------------------------

    filters = {
        "cities": sel_cities,
        "day_night": sel_day_night,
        "weeks": sel_weeks,
        "hour_bands": sel_bands,
        "experiment_groups": sel_groups,
        "date_range": normalized_dates,
    }

    # -----------------------------------------------------
    # RENDER SELECTED DASHBOARD PAGE
    # -----------------------------------------------------

    render_page = PAGES[page_name]

    render_page(filters)


# =========================================================
# APPLICATION ENTRY POINT
# =========================================================

if __name__ == "__main__":
    main()
