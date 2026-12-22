"""Shared visual theme, CSS styling, and formatting helpers for Zippto Night Owl dashboard."""

from __future__ import annotations

import streamlit as st

COLORS = {
    "night": "#6366F1",      # Indigo
    "day": "#0EA5E9",        # Sky blue
    "positive": "#10B981",   # Emerald
    "negative": "#EF4444",   # Crimson
    "warning": "#F59E0B",    # Amber
    "control": "#475569",    # Slate
    "treatment": "#8B5CF6",  # Violet
    "muted": "#94A3B8",      # Cool gray
    "accent": "#F97316",     # Orange highlight
}

CITY_COLORS = {
    "Bengaluru": "#10B981",
    "Mumbai": "#0EA5E9",
    "Gurugram": "#F59E0B",
    "Hyderabad": "#EF4444",
}

PLOTLY_LAYOUT = dict(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, Segoe UI, sans-serif", size=12),
    margin=dict(l=32, r=24, t=44, b=36),
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)


def apply_custom_css() -> None:
    """Inject lightweight CSS that works gracefully in both light and dark Streamlit themes."""
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2rem;
            max-width: 1400px;
        }
        .kpi-card {
            background: rgba(99, 102, 241, 0.06);
            border: 1px solid rgba(148, 163, 184, 0.25);
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            margin-bottom: 0.6rem;
        }
        .kpi-label {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            opacity: 0.72;
            margin-bottom: 0.25rem;
        }
        .kpi-value {
            font-size: 1.45rem;
            font-weight: 700;
            line-height: 1.2;
        }
        .kpi-sub {
            font-size: 0.76rem;
            opacity: 0.72;
            margin-top: 0.25rem;
        }
        .pos { color: #10B981; font-weight: 600; }
        .neg { color: #EF4444; font-weight: 600; }
        .hero-banner {
            background: linear-gradient(135deg, rgba(99,102,241,0.16), rgba(14,165,233,0.10));
            border: 1px solid rgba(99, 102, 241, 0.3);
            border-radius: 14px;
            padding: 1rem 1.35rem;
            margin-bottom: 1.1rem;
        }
        .hero-title {
            font-size: 1.55rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            margin: 0;
        }
        .hero-sub {
            font-size: 0.92rem;
            opacity: 0.82;
            margin: 0.2rem 0 0 0;
        }
        .callout-box {
            background: rgba(16, 185, 129, 0.08);
            border-left: 4px solid #10B981;
            border-radius: 6px;
            padding: 0.8rem 1rem;
            margin: 0.6rem 0;
        }
        .callout-warn {
            background: rgba(239, 68, 68, 0.08);
            border-left: 4px solid #EF4444;
            border-radius: 6px;
            padding: 0.8rem 1rem;
            margin: 0.6rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, sub: str = "", sentiment: str | None = None) -> None:
    """Render a compact themed KPI card."""
    val_cls = ""
    if sentiment == "pos":
        val_cls = " pos"
    elif sentiment == "neg":
        val_cls = " neg"
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value{val_cls}">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_figure(fig, height: int = 380, title: str | None = None):
    """Apply consistent Plotly styling across all dashboard charts."""
    fig.update_layout(**PLOTLY_LAYOUT, height=height)
    if title:
        fig.update_layout(title=dict(text=title, font=dict(size=15, weight=700)))
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(gridcolor="rgba(148,163,184,0.16)", zerolinecolor="rgba(148,163,184,0.35)")
    return fig
