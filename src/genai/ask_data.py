"""Safe GenAI Natural-Language-to-SQL interface for Zippto Night Owl (DuckDB)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv

from src.utils.helpers import DB_PATH, get_duckdb_connection

load_dotenv()

ALLOWED_TABLES = {
    "fct_delivered_orders",
    "dim_store_nights",
    "dim_customers",
    "dim_stores",
    "dim_riders",
    "dim_experiment",
    "dim_cost_rider_by_hour",
    "dim_cost_sheet",
    "clean_refunds",
    "clean_orders_all",
    "vw_experiment_customer_metrics",
}

FORBIDDEN_PATTERNS = [
    r"\bDROP\b",
    r"\bDELETE\b",
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bALTER\b",
    r"\bCREATE\b",
    r"\bREPLACE\b",
    r"\bTRUNCATE\b",
    r"\bMERGE\b",
    r"\bATTACH\b",
    r"\bDETACH\b",
    r"\bCOPY\b",
    r"\bEXPORT\b",
    r"\bIMPORT\b",
    r"\bPRAGMA\b",
    r"\bSET\b",
    r"\bCALL\b",
    r"\bLOAD\b",
    r"\bINSTALL\b",
    r"\bCHECKPOINT\b",
    r"\bVACUUM\b",
    r"\bread_csv\w*",
    r"\bread_parquet\w*",
    r"\bread_json\w*",
    r"\bgetenv\b",
    r"\bsystem\b",
    r"\braw_orders\b",
    r"\braw_customers\b",
    r"\braw_stores\b",
    r"\braw_riders\b",
    r"\braw_experiment_assignment\b",
]

SCHEMA_CONTEXT = """
You are a senior DuckDB SQL analyst for Zippto Night Owl (grocery delivery, 16 weeks: 2026-08-03 to 2026-11-22 IST).
Night delivery (00:00:00–03:59:59 IST) launched on 2026-09-28 00:00:00 IST (Weeks 9–16).
Use ONLY these cleaned read-only tables/views:

1. fct_delivered_orders (316,981 rows; delivered, deduplicated, non-test orders):
   - order_id (VARCHAR), customer_id, store_id, rider_id, city ('Bengaluru','Mumbai','Gurugram','Hyderabad')
   - created_at_ist_naive (TIMESTAMP), order_date_ist (DATE), hour_ist (INT 0-23), day_of_week (VARCHAR), is_weekend (BOOL)
   - is_night (BOOL), day_night ('Night' or 'Day'), hour_band (VARCHAR), since_launch (BOOL), week_num (INT 1-16), week_since_launch (INT 0-8)
   - gmv (DOUBLE), discount (DOUBLE), delivery_fee (DOUBLE), promo_code (VARCHAR), refund_gmv (DOUBLE), is_refunded (BOOL), net_gmv (DOUBLE)
   - promised_minutes (INT), delivered_minutes (DOUBLE), on_time (BOOL), delivery_delay_minutes (DOUBLE)
   - night_enabled (BOOL), experiment_group ('free_delivery' or 'control')
   - rider_cost (DOUBLE), packaging_cost (DOUBLE), net_revenue (DOUBLE), variable_cost (DOUBLE), variable_cm (DOUBLE)
   - night_store_cost_alloc (DOUBLE), total_cost (DOUBLE), contribution_margin (DOUBLE), contribution_margin_ref_adj (DOUBLE)

2. dim_store_nights (896 rows; 16 night-enabled stores x 56 nights 2026-09-28..2026-11-22):
   - store_id, city, order_date_ist, week_num, delivered_night_orders, is_zero_order_store_night
   - fixed_night_store_cost (2300.0), allocated_store_cost_per_order, night_gmv, night_refund_gmv
   - night_net_revenue, night_rider_cost, night_packaging_cost, night_variable_cm, store_night_cm, store_night_cm_ref_adj

3. dim_experiment (42,000 rows; authoritative assignment):
   - customer_id, experiment_group ('free_delivery' or 'control'), assigned_at (DATE)

4. dim_customers (42,000 rows): customer_id, city, signup_date
5. dim_stores (28 rows): store_id, city, night_enabled
6. dim_cost_rider_by_hour (24 rows): hour, rider_cost_per_order
7. vw_experiment_customer_metrics (42,000 rows): customer_id, experiment_group, city, pre_orders, pre_gmv, post_night_orders, night_converted, night_repeat, post_night_gmv, post_night_net_revenue, post_night_cm, post_day_orders, post_total_orders, post_total_cm

Rules:
- Return ONLY a single valid DuckDB SELECT (or WITH ... SELECT) query. No markdown fences, no commentary.
- For post-launch metrics ("since launch", "night orders", "profitability"), filter `since_launch = TRUE`.
- Always round currency metrics to 2 decimals.
- Never reference raw_* tables.
"""

FALLBACK_TEMPLATES: list[tuple[list[str], str, str]] = [
    (
        ["city", "loses", "most", "negative", "worst"],
        """SELECT
    city,
    COUNT(*) AS night_orders,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm,
    ROUND(AVG(night_store_cost_alloc), 2) AS avg_store_cost_per_order
FROM fct_delivered_orders
WHERE since_launch = TRUE AND is_night = TRUE
GROUP BY city
ORDER BY cm_per_order ASC""",
        "City-level night profitability ranked from most negative to least negative CM per order.",
    ),
    (
        ["hour", "highest", "best", "margin"],
        """SELECT
    hour_ist,
    day_night,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY hour_ist, day_night
ORDER BY cm_per_order DESC""",
        "Contribution margin per order by IST hour of day since launch.",
    ),
    (
        ["store", "negative"],
        """SELECT
    store_id,
    city,
    SUM(delivered_night_orders) AS night_orders,
    ROUND(SUM(delivered_night_orders) * 1.0 / COUNT(*), 2) AS avg_orders_per_night,
    ROUND(SUM(store_night_cm), 2) AS total_cm,
    ROUND(SUM(store_night_cm) / NULLIF(SUM(delivered_night_orders), 0), 2) AS cm_per_order
FROM dim_store_nights
GROUP BY store_id, city
HAVING SUM(store_night_cm) < 0
ORDER BY total_cm ASC""",
        "Night-enabled stores with negative cumulative contribution margin since launch.",
    ),
    (
        ["free delivery", "experiment", "frequency", "lift", "control"],
        """SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(post_night_orders) AS night_orders,
    ROUND(AVG(post_night_orders), 4) AS night_orders_per_user,
    ROUND(100.0 * AVG(night_converted), 2) AS conversion_pct,
    ROUND(AVG(post_night_cm), 2) AS night_cm_per_user
FROM vw_experiment_customer_metrics
GROUP BY experiment_group
ORDER BY experiment_group""",
        "Customer-level free-delivery experiment comparison (all 42,000 assigned users).",
    ),
    (
        ["repeat"],
        """WITH cust AS (
    SELECT customer_id, COUNT(*) AS n_orders
    FROM fct_delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN n_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(100.0 * SUM(CASE WHEN n_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust""",
        "Percentage of night customers who placed two or more night orders since launch.",
    ),
    (
        ["compare", "night", "day", "behavior", "profitable"],
        """SELECT
    day_night,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov,
    ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct,
    ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM fct_delivered_orders
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC""",
        "Side-by-side comparison of night vs day unit economics and customer behavior since launch.",
    ),
    (
        ["week", "novelty", "trend"],
        """SELECT
    week_num,
    experiment_group,
    COUNT(*) AS night_orders,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM fct_delivered_orders
WHERE since_launch = TRUE AND is_night = TRUE
GROUP BY week_num, experiment_group
ORDER BY week_num, experiment_group""",
        "Weekly night orders and contribution margin split by experiment group (novelty decay).",
    ),
]


@dataclass
class AskDataResponse:
    question: str
    sql: str
    answer_text: str
    dataframe: pd.DataFrame
    mode: str  # "gemini", "openai", or "built-in-fallback"
    chart_spec: dict[str, Any] | None = None
    error: str | None = None


def _strip_sql_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip().rstrip(";").strip()


def validate_readonly_sql(sql: str) -> tuple[bool, str]:
    """Validate that SQL is a single safe read-only SELECT/WITH query on cleaned tables."""
    if not sql or not sql.strip():
        return False, "Empty SQL query."

    # Strip SQL line/block comments before inspection
    no_comments = re.sub(r"--[^\n]*", " ", sql)
    no_comments = re.sub(r"/\*.*?\*/", " ", no_comments, flags=re.DOTALL).strip()

    # Reject multiple statements
    stripped = no_comments.rstrip(";").strip()
    if ";" in stripped:
        return False, "Multiple SQL statements are not allowed."

    # Must begin with SELECT or WITH
    if not re.match(r"^(SELECT|WITH)\b", stripped, flags=re.IGNORECASE):
        return False, "Only read-only SELECT or WITH queries are allowed."

    # Check forbidden keywords and raw tables
    for pat in FORBIDDEN_PATTERNS:
        if re.search(pat, stripped, flags=re.IGNORECASE):
            return False, f"Blocked unsafe or restricted SQL pattern: {pat}"

    return True, "OK"


def _active_llm_provider() -> str | None:
    if os.getenv("GEMINI_API_KEY", "").strip():
        return "gemini"
    if os.getenv("OPENAI_API_KEY", "").strip():
        return "openai"
    return None


def _generate_sql_gemini(question: str) -> str:
    from google import genai

    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    prompt = f"{SCHEMA_CONTEXT}\n\nUser question: {question}\nDuckDB SQL:"
    resp = client.models.generate_content(model=model, contents=prompt)
    return _strip_sql_fences(resp.text or "")


def _generate_sql_openai(question: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SCHEMA_CONTEXT},
            {"role": "user", "content": f"User question: {question}\nReturn only DuckDB SQL."},
        ],
        temperature=0.0,
    )
    return _strip_sql_fences(resp.choices[0].message.content or "")


def _summarize_with_llm(question: str, sql: str, df: pd.DataFrame, provider: str) -> str:
    preview = df.head(20).to_markdown(index=False) if not df.empty else "(0 rows returned)"
    prompt = (
        f"Question: {question}\n"
        f"SQL executed:\n{sql}\n"
        f"Result preview:\n{preview}\n\n"
        "Write a concise, accurate business answer in 2-4 sentences using ONLY numbers from the table above. "
        "Format INR with ₹. Never invent missing values."
    )
    if provider == "gemini":
        from google import genai

        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        resp = client.models.generate_content(model=model, contents=prompt)
        return (resp.text or "").strip()
    if provider == "openai":
        from openai import OpenAI

        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
        )
        return (resp.choices[0].message.content or "").strip()
    return _fallback_summary(df, "Query result from cleaned DuckDB warehouse.")


def _fallback_route(question: str) -> tuple[str, str]:
    q_low = question.lower()
    best_score = 0
    best_pair = FALLBACK_TEMPLATES[5][1:]  # default: night vs day comparison
    for keywords, sql, desc in FALLBACK_TEMPLATES:
        score = sum(1 for kw in keywords if kw in q_low)
        if score > best_score:
            best_score = score
            best_pair = (sql, desc)
    return best_pair


def _fallback_summary(df: pd.DataFrame, desc: str) -> str:
    if df.empty:
        return "No matching rows returned from the cleaned analytical database."
    if len(df) == 1:
        parts = [f"**{col}**: {df.iloc[0][col]}" for col in df.columns]
        return f"{desc}\n\n" + " · ".join(parts)
    return f"{desc} Returned **{len(df)}** rows — see the table and chart below."


def _infer_chart_spec(df: pd.DataFrame) -> dict[str, Any] | None:
    if df.empty or len(df) < 2 or len(df.columns) < 2:
        return None
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat_cols = [c for c in df.columns if c not in num_cols]
    if not num_cols:
        return None
    x_col = cat_cols[0] if cat_cols else num_cols[0]
    y_candidates = [c for c in num_cols if c != x_col]
    if not y_candidates:
        return None
    # Prefer contribution margin / total_cm / orders / rate
    preferred = [c for c in y_candidates if any(k in c.lower() for k in ("cm", "order", "gmv", "lift", "pct", "rate"))]
    y_col = preferred[0] if preferred else y_candidates[0]
    chart_type = "line" if any(k in x_col.lower() for k in ("week", "date", "hour")) else "bar"
    return {"type": chart_type, "x": x_col, "y": y_col}


def ask_data(question: str, db_path: Path = DB_PATH, max_rows: int = 500) -> AskDataResponse:
    """Answer a natural-language analytics question against the cleaned DuckDB warehouse."""
    provider = _active_llm_provider()
    mode = "built-in-fallback"
    desc = ""

    if provider == "gemini":
        try:
            sql = _generate_sql_gemini(question)
            mode = "gemini"
        except Exception as exc:
            sql, desc = _fallback_route(question)
            desc = f"Gemini call failed ({exc}); fell back to built-in SQL router. {desc}"
    elif provider == "openai":
        try:
            sql = _generate_sql_openai(question)
            mode = "openai"
        except Exception as exc:
            sql, desc = _fallback_route(question)
            desc = f"OpenAI call failed ({exc}); fell back to built-in SQL router. {desc}"
    else:
        sql, desc = _fallback_route(question)
        desc = (
            "LLM API key not configured (`GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env`). "
            f"Running built-in read-only SQL router: {desc}"
        )

    is_safe, reason = validate_readonly_sql(sql)
    if not is_safe:
        return AskDataResponse(
            question=question,
            sql=sql,
            answer_text=f"Blocked query execution for safety: {reason}",
            dataframe=pd.DataFrame(),
            mode=mode,
            error=reason,
        )

    wrapped_sql = f"SELECT * FROM ({sql.rstrip(';')}) AS _q LIMIT {int(max_rows)}"
    con = get_duckdb_connection(db_path, read_only=True)
    try:
        df = con.execute(wrapped_sql).fetchdf()
    except Exception as exc:
        return AskDataResponse(
            question=question,
            sql=sql,
            answer_text=f"SQL execution error: {exc}",
            dataframe=pd.DataFrame(),
            mode=mode,
            error=str(exc),
        )
    finally:
        con.close()

    if mode in ("gemini", "openai"):
        try:
            answer = _summarize_with_llm(question, sql, df, mode)
        except Exception:
            answer = _fallback_summary(df, "Result from LLM-generated DuckDB SQL.")
    else:
        answer = _fallback_summary(df, desc)

    return AskDataResponse(
        question=question,
        sql=sql,
        answer_text=answer,
        dataframe=df,
        mode=mode,
        chart_spec=_infer_chart_spec(df),
    )
