# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

An end-to-end, production-grade **Data Analytics, Statistical Experimentation, Time-Series Forecasting & GenAI Business Intelligence Platform** evaluating Zippto's midnight-to-4 AM IST grocery delivery service across 16 weeks (340,249 raw rows → **316,981** cleaned delivered orders).

---

## Executive Verdict

> **Selective Continuation & Restructuring — NOT full shutdown, NOT free night delivery.**
>
> - Blended night orders lose **`−₹21.52/order`** (`−₹631,513` across W9–W16) vs Day **`+₹97.17/order`** (`+₹14.03M`).
> - **82.1% of night losses (`−₹518,522`) come from the free-delivery arm**, whose demand lift decayed from **+36.57% in Week 9 to −0.03% in Week 16** (classic novelty effect).
> - On paid **₹25 delivery fee** (`control`), **Bengaluru (`+₹10.58/order`) and Mumbai (`+₹4.31/order`) are already profitable**, while **Gurugram (`−₹37.14/order`) and Hyderabad (`−₹38.24/order`)** suffer from low store-night density (~23 orders/store-night vs **37.1 breakeven**).
> - **Action:** End free night delivery immediately, keep Bengaluru & Mumbai active (8 stores), and pilot 4→2 dark-store consolidation in Gurugram & Hyderabad.

---

## Key Verified Findings (12 SQL Business Questions)

| # | Business Question | Verified Result |
|---|---|---|
| **Q1** | Delivered orders after cleaning (16 weeks) | **316,981** |
| **Q2** | Net GMV by city since launch (ranked) | 1. **Bengaluru** `₹32.12M` · 2. **Mumbai** `₹29.16M` · 3. **Gurugram** `₹17.02M` · 4. **Hyderabad** `₹16.82M` |
| **Q3** | Night order share since launch | **16.89%** (29,343 of 173,726) |
| **Q4** | AOV (GMV) since launch | Night **₹475.08** vs Day **₹575.30** |
| **Q5** | On-time delivery % since launch | Night **80.31%** vs Day **66.58%** |
| **Q6** | Contribution margin / order since launch | Night **−₹21.52** vs Day **₹97.17** *(refund-adj: −₹24.36 vs ₹94.88)* |
| **Q7** | Most negative night CM/order city | **Hyderabad (`−₹52.14/order`)** |
| **Q8** | Night repeat rate (≥2 night orders) | **85.72%** (7,687 / 8,968 customers) |
| **Q9** | Refund rate (`Refunded GMV / GMV`) | Night **2.72%** vs Day **1.81%** *(linked via parent order)* |
| **Q10** | Duplicate order rows removed | **3,702** (1,133 exact + 2,569 cross-system/city-spelling) |
| **Q11** | Raw rows with UTC timestamps | **102,224** (`legacy_pos`, ISO `'Z'`) |
| **Q12** | Experiment night orders / user lift | T=`0.7467` vs C=`0.6501` (**+14.85%** avg; decayed W9 `+36.57%` → W16 `−0.03%`) |

Full SQL queries: [`sql/business_questions.sql`](sql/business_questions.sql) · Full analysis: [`reports/business_analysis.md`](reports/business_analysis.md) · 1-Page CFO Memo: [`reports/cfo_memo.pdf`](reports/cfo_memo.pdf).

---

## Project Architecture

```text
ZIPPTO/
├── data/
│   ├── raw/                     # Immutable downloaded zip + extracted CSV/JSON (gitignored)
│   ├── processed/               # DuckDB warehouse + Parquet snapshots (gitignored)
│   └── outputs/                 # Validated JSON/CSV/MD analytical summaries & manifests
├── notebooks/                   # 5 modular Jupyter notebooks (exploration → experiment)
│   ├── 01_data_exploration.ipynb
│   ├── 02_data_cleaning.ipynb
│   ├── 03_exploratory_analysis.ipynb
│   ├── 04_unit_economics.ipynb
│   └── 05_experiment_analysis.ipynb
├── src/
│   ├── ingestion/load_data.py   # Download, SHA-256 manifest, raw DuckDB load (VARCHAR dates)
│   ├── cleaning/clean_data.py   # IST conversion, city map, dedup, refund link, store-night spine
│   ├── analysis/
│   │   ├── business_metrics.py  # All 12 SQL queries + independent Pandas cross-validation
│   │   ├── unit_economics.py    # P&L waterfall, breakeven, CFO restructuring scenarios
│   │   └── experiment_analysis.py # SRM/balance, Welch/MW/bootstrap CIs, novelty, Bonus A & B
│   ├── genai/ask_data.py        # Safe read-only NL-to-SQL (Gemini / OpenAI + fallback router)
│   └── utils/helpers.py         # Shared config, canonical mappings, formatters
├── sql/
│   ├── schema.sql               # Dimensions + dim_store_nights CROSS JOIN spine
│   ├── data_quality.sql         # Audit & integrity check SQL queries
│   ├── business_questions.sql   # All 12 tagged [Q1]–[Q12] SQL queries
│   ├── unit_economics.sql       # P&L, hourly, store, city×group queries
│   └── experiment_analysis.sql  # Customer-level view + weekly novelty queries
├── dashboard/
│   ├── app.py                   # Streamlit BI entry point with persistent global filters
│   ├── components/              # Shared theme CSS, KPI cards, cached DuckDB loaders
│   └── pages/                   # 7 views: Executive, Night, Unit Econ, Experiment, DQ, GenAI, Forecast
├── reports/
│   ├── generate_pdfs.py         # ReportLab generator for CFO memo & Final report PDFs
│   ├── cfo_memo.md / .pdf       # One-page executive decision memo
│   ├── methodology.md           # Cleaning, accounting, stats, forecasting & AI judgment
│   ├── business_analysis.md     # Complete quantitative findings
│   └── final_report.pdf         # Multi-page compiled PDF report
├── tests/                       # Automated Pytest suite (cleaning, metrics, experiment, forecast)
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## Technology Stack

- **Data Engineering & SQL:** Python 3.12, DuckDB, Pandas, NumPy, PyArrow, SQLAlchemy
- **Statistics & Forecasting:** SciPy, Statsmodels (`SARIMAX`, `ExponentialSmoothing`), Scikit-learn
- **BI Dashboard:** Streamlit, Plotly (7 interactive pages + persistent global DuckDB filters)
- **GenAI NL-to-SQL:** Google GenAI (`gemini-2.5-flash`) / OpenAI (`gpt-4o-mini`) with read-only SQL guardrails + deterministic fallback router
- **Reporting & Testing:** ReportLab (PDF), Pytest, Jupyter Notebook (`nbformat`)

---

## Quickstart & Reproduction

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) Configure GenAI API key for live LLM NL-to-SQL
cp .env.example .env
# Edit .env to add GEMINI_API_KEY or OPENAI_API_KEY

# 3. Run the complete reproducible pipeline
python src/ingestion/load_data.py
python src/cleaning/clean_data.py
python src/analysis/business_metrics.py
python src/analysis/unit_economics.py
python src/analysis/experiment_analysis.py
python reports/generate_pdfs.py

# 4. Run automated verification tests
pytest -v

# 5. Launch the interactive Streamlit BI dashboard
streamlit run dashboard/app.py
```

*Note:* `load_data.py` automatically downloads and extracts `zippto_night_owl_v1.1.zip` if `data/raw/` is empty.

---

## GenAI "Ask the Data" Feature

The **Ask the Data (GenAI)** dashboard page converts natural-language business questions into **validated, read-only DuckDB SQL** with:
- Single-statement enforcement (`SELECT` / `WITH` only).
- Keyword blocklist against destructive SQL, file I/O (`COPY`, `read_csv`, etc.), and `raw_*` table access.
- Read-only DuckDB connection + 500-row cap.
- Automatic Plotly chart rendering alongside the exact executed SQL query.
- **Zero hard dependency on external APIs:** if neither `GEMINI_API_KEY` nor `OPENAI_API_KEY` is configured, it runs a deterministic read-only SQL router with a clear notice.

---

## Bonus Analyses

- **Bonus A — Daytime Halo Effect:** Night adopters (`n = 8,968`) vs non-night users (`n = 33,032`) show virtually identical daytime order counts pre-launch (`3.454` vs `3.399`) and post-launch (`3.439` vs `3.437`; diff `+0.0018`, `p = 0.9602`). No daytime halo observed.
- **Bonus B — 4-Week Night Demand Forecast:** `SARIMA(1,0,1)×(1,0,1,7)` beat Holt-Winters and Seasonal Naive on a 14-day holdout (`MAE = 14.33`, `RMSE = 21.46`, `MAPE = 2.90%`), forecasting **13,771 night orders** (`491.8/night`) over Nov 23 – Dec 20, 2026 with 80% & 95% prediction intervals.

---

## Limitations & Next Steps

1. Only 8 weeks of post-launch night history exist (no holiday/weather seasonality observed).
2. Store consolidation scenarios assume Gurugram/Hyderabad demand retention between 85–100% — validate via an 8-week pilot with a ≥75% on-time SLA guardrail.
3. Corporate overhead, marketing spend, and rider idle guarantees beyond the hourly cost sheet are excluded.
4. Night refund rate (`2.72%`) is 0.91 pp higher than Day (`1.81%`) — conduct root-cause audit on missing/damaged items.
