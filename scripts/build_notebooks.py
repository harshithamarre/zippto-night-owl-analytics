"""Generate the 5 clean, executable Jupyter notebooks in `notebooks/`."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

NB_DIR = Path(__file__).resolve().parents[1] / "notebooks"


def make_nb(title: str, cells: list[tuple[str, str]]) -> nbf.NotebookNode:
    nb = nbf.v4.new_notebook()
    nb.cells = [nbf.v4.new_markdown_cell(f"# {title}")]
    for kind, src in cells:
        if kind == "md":
            nb.cells.append(nbf.v4.new_markdown_cell(src))
        else:
            nb.cells.append(nbf.v4.new_code_cell(src))
    nb.metadata = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
    }
    return nb


def build_all() -> None:
    NB_DIR.mkdir(parents=True, exist_ok=True)

    notebooks = {
        "01_data_exploration.ipynb": make_nb(
            "01 — Zippto Night Owl: Data Exploration",
            [
                ("md", "Inspect untouched raw files, schemas, missing values, duplicates, UTC/IST timestamps, and cost sheet."),
                ("code", "import json\nimport pandas as pd\nfrom pathlib import Path\n\nRAW = Path('../data/raw/extracted')\nfor f in ['orders.csv','customers.csv','stores.csv','riders.csv','experiment_assignment.csv','cost_rider_by_hour.csv']:\n    df = pd.read_csv(RAW / f, low_memory=False)\n    print(f'=== {f}: {df.shape} ===')\n    print(df.dtypes.to_dict())\n    nulls = df.isna().sum()\n    print('Nulls:', nulls[nulls > 0].to_dict())\nprint('Cost sheet:', json.loads((RAW / 'cost_sheet.json').read_text()))"),
                ("code", "orders = pd.read_csv(RAW / 'orders.csv', low_memory=False)\nprint('Exact full-row duplicates:', orders.duplicated().sum())\nprint('Duplicate order_id rows:', orders.duplicated('order_id').sum())\nprint('Raw cities:', orders['city'].value_counts().to_dict())\nprint('source_system:', orders['source_system'].value_counts().to_dict())\nprint('is_test x status:\\n', pd.crosstab(orders['is_test'], orders['status'], margins=True))"),
                ("code", "orders[orders['order_id'].duplicated(keep=False)].sort_values('order_id').head(10)"),
            ],
        ),
        "02_data_cleaning.ipynb": make_nb(
            "02 — Zippto Night Owl: Data Cleaning & Quality Audit",
            [
                ("md", "Run the reproducible ingestion + cleaning pipeline and inspect before/after audit metrics and DuckDB assertions."),
                ("code", "import json, sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path('..').resolve()))\nfrom src.utils.helpers import get_duckdb_connection, OUTPUTS_DIR\n\ndq = json.loads((OUTPUTS_DIR / 'data_quality_report.json').read_text())\nimport pandas as pd\npd.DataFrame(dq['cleaning_steps'])"),
                ("code", "con = get_duckdb_connection(read_only=True)\nprint(con.execute('SELECT COUNT(*) AS fct_rows, COUNT(DISTINCT order_id) AS uniq_ids FROM fct_delivered_orders').fetchdf())\nprint(con.execute('SELECT city, COUNT(*) AS orders FROM fct_delivered_orders GROUP BY city ORDER BY orders DESC').fetchdf())\ncon.close()"),
                ("code", "pd.DataFrame(dq['city_mapping'])"),
            ],
        ),
        "03_exploratory_analysis.ipynb": make_nb(
            "03 — Zippto Night Owl: Exploratory Analysis & All 12 Business Questions",
            [
                ("md", "Review all 12 SQL business question answers, night vs day patterns, hourly profiles, and refund attribution."),
                ("code", "import json, pandas as pd\nfrom pathlib import Path\nOUTPUTS = Path('../data/outputs')\nbq = json.loads((OUTPUTS / 'business_questions_results.json').read_text())\npd.DataFrame([{'#': r['question_number'], 'Question': r['question'], 'Result': r['result_summary']} for r in bq['answers']])"),
                ("code", "import plotly.express as px, sys\nsys.path.insert(0, str(Path('..').resolve()))\nfrom src.utils.helpers import get_duckdb_connection\ncon = get_duckdb_connection(read_only=True)\nhr = con.execute(\"SELECT hour_ist, day_night, COUNT(*) AS orders, ROUND(100.0*AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END),2) AS on_time_pct FROM fct_delivered_orders WHERE since_launch=TRUE GROUP BY 1,2 ORDER BY 1\").fetchdf()\ncon.close()\npx.bar(hr, x='hour_ist', y='orders', color='day_night', title='Delivered Orders by IST Hour (Post-Launch)')"),
            ],
        ),
        "04_unit_economics.ipynb": make_nb(
            "04 — Zippto Night Owl: Unit Economics & Breakeven Analysis",
            [
                ("md", "Full P&L waterfall, hourly/city/store contribution margin, breakeven store-night density, and CFO restructuring scenarios."),
                ("code", "import json, pandas as pd, plotly.express as px\nfrom pathlib import Path\nOUTPUTS = Path('../data/outputs')\nue = json.loads((OUTPUTS / 'unit_economics_summary.json').read_text())\npd.DataFrame(ue['night_vs_day'])[['day_night','orders','aov','net_rev_per_order','rider_cost_per_order','pkg_cost_per_order','store_cost_per_order','variable_cm_per_order','cm_per_order','contribution_margin']]"),
                ("code", "cg = pd.DataFrame(ue['by_city_group'])\npx.bar(cg, x='city', y='cm_per_order', color='experiment_group', barmode='group', title='Night CM/Order by City & Delivery Fee Group')"),
                ("code", "print('Breakeven:', ue['breakeven'])\npd.DataFrame(ue['cfo_scenarios'])"),
            ],
        ),
        "05_experiment_analysis.ipynb": make_nb(
            "05 — Zippto Night Owl: Free-Delivery Experiment, Novelty Decay & Forecast",
            [
                ("md", "Customer-level randomization checks, hypothesis tests with bootstrap CIs, weekly novelty decay, Bonus A daytime halo check, and Bonus B 4-week demand forecast."),
                ("code", "import json, pandas as pd, plotly.express as px\nfrom pathlib import Path\nOUTPUTS = Path('../data/outputs')\nexp = json.loads((OUTPUTS / 'experiment_analysis.json').read_text())\nprint('Balance checks:', {k:v for k,v in exp['balance_checks'].items() if k not in ('city_distribution','pre_launch_orders_balance','pre_launch_gmv_balance')})\npd.DataFrame(exp['metrics'])"),
                ("code", "wk = pd.DataFrame(exp['novelty_effect']['weekly_results'])\nprint(exp['novelty_effect']['conclusion'])\npx.bar(wk, x='week_num', y='rel_lift_pct', color='significant_5pct', title='Weekly Free-Delivery Lift % (Novelty Decay)')"),
                ("code", "fc = json.loads((OUTPUTS / 'demand_forecast.json').read_text())\nprint('Best model:', fc['best_model'], '| 28d total:', fc['total_forecast_28d_orders'])\npd.DataFrame(fc['model_evaluation'])"),
            ],
        ),
    }

    for fname, nb in notebooks.items():
        path = NB_DIR / fname
        with path.open("w", encoding="utf-8") as fh:
            nbf.write(nb, fh)
        print(f"Created notebook: {path}")


if __name__ == "__main__":
    build_all()
