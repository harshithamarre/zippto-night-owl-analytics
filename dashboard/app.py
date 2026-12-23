
"""ZIPPTO NIGHT OWL — Enterprise Business Intelligence Dashboard."""

from __future__ import annotations

import sys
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
# NAVIGATION CALLBACK
# =========================================================

def select_page(page: str) -> None:
    """Update the selected dashboard page."""
    st.session_state["selected_page"] = page


# =========================================================
# MAIN APPLICATION
# =========================================================

def main() -> None:

    # -----------------------------------------------------
    # MAIN DASHBOARD HEADER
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

    # -----------------------------------------------------
    # SIDEBAR
    # -----------------------------------------------------

    with st.sidebar:

        # BRANDING
        st.markdown("## 🦉 ZIPPTO")

        st.caption(
            "NIGHT OWL · BUSINESS INTELLIGENCE"
        )

        st.divider()

        # -------------------------------------------------
        # NAVIGATION
        # -------------------------------------------------

        st.markdown("### Navigation")

        # Initialize default page
        if "selected_page" not in st.session_state:
            st.session_state["selected_page"] = "Executive Overview"

        page_name = st.session_state["selected_page"]

        # Validate selected page
        if page_name not in PAGES:
            page_name = "Executive Overview"
            st.session_state["selected_page"] = page_name

        # Render navigation groups
        for group_name, group_pages in NAV_GROUPS.items():

            # GROUP HEADING
            st.markdown(
                f"**{group_name}**"
            )

            # NAVIGATION BUTTONS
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
        preset = st.selectbox(
            "Period Preset",
            [
                "Post-Launch (W9–W16)",
                "All 16 Weeks (W1–W16)",
                "Pre-Launch (W1–W8)",
            ],
            index=0,
            key="period_preset",
        )

        # DETERMINE DEFAULT WEEKS
        if preset == "Post-Launch (W9–W16)":

            default_weeks = [
                week
                for week in opts["weeks"]
                if week >= 9
            ]

        elif preset == "Pre-Launch (W1–W8)":

            default_weeks = [
                week
                for week in opts["weeks"]
                if week <= 8
            ]

        else:

            default_weeks = opts["weeks"]

        # CITY FILTER
        sel_cities = st.multiselect(
            "City",
            options=opts["cities"],
            default=opts["cities"],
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
            default=default_weeks,
            key="filter_weeks",
        )

        # HOUR BAND FILTER
        sel_bands = st.multiselect(
            "Hour Band",
            options=opts["hour_bands"],
            default=opts["hour_bands"],
            key="filter_hour_bands",
        )

        # EXPERIMENT GROUP FILTER
        sel_groups = st.multiselect(
            "Experiment Group",
            options=opts["experiment_groups"],
            default=opts["experiment_groups"],
            key="filter_experiment_groups",
        )

        # DATE RANGE FILTER
        sel_dates = st.date_input(
            "Date Range (IST)",
            value=(
                opts["min_date"],
                opts["max_date"],
            ),
            min_value=opts["min_date"],
            max_value=opts["max_date"],
            key="filter_date_range",
        )

        st.divider()

        # SIDEBAR FOOTER
        st.caption(
            "Zippto Night Owl v1.1 · DuckDB + Plotly + Streamlit"
        )

    # =====================================================
    # GLOBAL FILTER DICTIONARY
    # =====================================================

    filters = {
        "cities": sel_cities,
        "day_night": sel_day_night,
        "weeks": sel_weeks,
        "hour_bands": sel_bands,
        "experiment_groups": sel_groups,

        "date_range": (
            sel_dates
            if isinstance(sel_dates, tuple)
            else (
                opts["min_date"],
                opts["max_date"],
            )
        ),
    }

    # =====================================================
    # RENDER SELECTED DASHBOARD PAGE
    # =====================================================

    render_page = PAGES[page_name]

    render_page(filters)


# =========================================================
# APPLICATION ENTRY POINT
# =========================================================

if __name__ == "__main__":
    main()
