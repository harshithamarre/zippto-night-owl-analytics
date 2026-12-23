"""Page 6: GenAI Ask the Data (Natural-Language-to-SQL over DuckDB)."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.components.theme import COLORS, style_figure
from src.genai.ask_data import ask_data

SUGGESTIONS = [
    "Which city loses the most money at night?",
    "Are night orders profitable?",
    "Which hour has the highest contribution margin?",
    "Is free delivery increasing order frequency?",
    "What is the night repeat rate?",
    "Which stores have negative contribution margins?",
    "Show the weekly novelty trend by experiment group.",
]


def render(filters: dict) -> None:
    st.subheader("Ask the Data (GenAI Natural-Language-to-SQL)")
    st.caption(
        "Queries execute read-only against the cleaned DuckDB analytical warehouse. "
        "Destructive SQL, multiple statements, and raw_* table access are strictly blocked. "
        "Set `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env` to enable live LLM generation; otherwise the built-in deterministic SQL router runs."
    )

    # Quick-select prompt buttons
    st.markdown("**Try an example question:**")
    btn_cols = st.columns(4)
    selected_prompt = None
    for idx, q in enumerate(SUGGESTIONS):
        if btn_cols[idx % 4].button(q, key=f"sugg_{idx}", use_container_width=True):
            selected_prompt = q

    user_question = st.text_input(
        "Ask a question about Zippto Night Owl:",
        value=selected_prompt or st.session_state.get("last_ask_q", ""),
        placeholder="e.g., Which city loses the most money at night?",
    )

    run_clicked = st.button("Run Query", type="primary") or (selected_prompt is not None)
    if run_clicked and user_question.strip():
        st.session_state["last_ask_q"] = user_question.strip()
        with st.spinner("Generating & validating safe read-only DuckDB SQL..."):
            resp = ask_data(user_question.strip())

        st.markdown(f"**Execution Mode:** `{resp.mode}`")
        if resp.error:
            st.error(resp.answer_text)
        else:
            st.success(resp.answer_text)

        st.markdown("**Validated SQL Executed:**")
        st.code(resp.sql, language="sql")

        if not resp.dataframe.empty:
            st.dataframe(resp.dataframe, use_container_width=True, hide_index=True)

            if resp.chart_spec:
                spec = resp.chart_spec
                try:
                    if spec["type"] == "line":
                        fig = px.line(resp.dataframe, x=spec["x"], y=spec["y"], markers=True, color_discrete_sequence=[COLORS["night"]])
                    else:
                        fig = px.bar(resp.dataframe, x=spec["x"], y=spec["y"], color_discrete_sequence=[COLORS["night"]])
                    st.plotly_chart(style_figure(fig, height=340, title=f"{spec['y']} by {spec['x']}"), use_container_width=True)
                except Exception:
                    pass
