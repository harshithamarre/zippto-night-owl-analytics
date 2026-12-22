# Methodology, Accounting Assumptions & AI Judgment

## 1. Data Ingestion & Cleaning Methodology

All raw files are preserved untouched in `data/raw/extracted/` and loaded verbatim into DuckDB `raw_*` tables. SHA-256 checksums are stored in `data/outputs/ingestion_manifest.json`.

### Critical Ingestion Safeguard
- `raw_orders.created_at`, `city`, and `promo_code` are explicitly forced to `VARCHAR` in DuckDB `read_csv_auto(..., types=...)` so DuckDB does **not** silently coerce mixed naive IST and ISO UTC `'Z'` strings into a host-timezone-dependent `TIMESTAMPTZ`.

### Cleaning Pipeline Steps (340,249 raw → 316,981 delivered)
1. **Timestamp Standardization (102,224 UTC rows):** Rows from `source_system = 'legacy_pos'` (all ending in `'Z'`) are parsed as UTC and converted to `Asia/Kolkata` (+05:30). Rows from `source_system = 'app'` are parsed as IST wall-clock. Stored as timezone-naive IST (`created_at_ist_naive`) to eliminate silent local-TZ re-shifts across DuckDB, Pandas, and Plotly.
2. **City Standardization (78,359 raw rows normalized):** 9 spelling/case variants mapped cleanly (`BLR`, `Bangalore`, `bengaluru ` → `Bengaluru`; `Bombay`, `mumbai` → `Mumbai`; `Gurgaon`, `gurugram` → `Gurugram`; `Hyd`, `hyderabad` → `Hyderabad`). Zero unmapped cities.
3. **Deduplication (3,702 rows removed):** Exact full-row deduplication (`df.duplicated()`) detects only **1,133** rows because **2,569** duplicate pairs differ in raw city spelling or `source_system`/`created_at` format (one `app` IST, one `legacy_pos` UTC for the exact same instant). Deduplicating on `order_id` *after* canonicalizing city and verifying 0 conflicting IST timestamps removes all **3,702** duplicates (3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED; 17 test rows).
4. **Refund Linkage (10,005 rows):** Refunds appear as negative-GMV rows with `-R` suffix (`O0306630-R`). Every single refund matches a non-test `DELIVERED` parent order (`0` orphans), and **every refund row timestamp is exactly +6.0 hours after the original order timestamp**. Joining on `parent_order_id = REPLACE(order_id, '-R', '')` guarantees night refunds are never misclassified as daytime refunds.
5. **Test Orders (900 dedup / 917 raw):** All rows with `is_test = TRUE` have synthetic `gmv = ₹1.00` (870 DELIVERED, 30 CANCELLED) and are excluded.
6. **Cancelled Orders (8,661 rows):** Retained in `clean_orders_all`; excluded from `fct_delivered_orders` per order-level specification.

### Business Time Boundaries
- **Night:** `00:00:00` to `03:59:59` IST (`hour_ist IN (0, 1, 2, 3)`). `04:00:00` is Day.
- **Since Launch:** `created_at_ist_naive >= '2026-09-28 00:00:00'` (Weeks 9–16; 56 calendar nights through `2026-11-22`).

---

## 2. Unit Economics & Cost Allocation Rules

From `cost_sheet.json` and `cost_rider_by_hour.csv`:
- **Net Revenue (primary formula):** `0.22 × (GMV − Discount) + Delivery Fee`
- **Packaging Cost:** `₹7.00` per delivered order (variable)
- **Rider Cost (variable by IST order hour):** `₹58.00` (00:00–03:59), `₹42.00` (04:00–05:59, 22:00–23:59), `₹34.00` (06:00–21:59)
- **Night Store Cost (fixed):** `₹2,300.00` per night-enabled store per night since launch (`16 stores × 56 nights = 896 store-nights = ₹2,060,800`).
- **Store-Night Spine:** `dim_store_nights` uses a `CROSS JOIN` of all 16 `night_enabled = TRUE` stores and all 56 dates `2026-09-28..2026-11-22` so zero-order store-nights are structurally included (0 occurred in this dataset; `min = 10`, `max = 66` orders/store-night). Fixed cost is never double-counted; assertions confirm `SUM(night_store_cost_alloc) == ₹2,060,800.00`.
- **Refund-Adjusted Sensitivities (transparent secondary view):**
  - *Margin-loss sensitivity:* `0.22 × (GMV − Discount − Refund GMV) + Delivery Fee − Total Cost` (lowers Night CM/order by `₹2.84`, from `−₹21.52` to `−₹24.36`).
  - *Full-refund-loss sensitivity:* subtracts 100% of refunded GMV (assumes zero product recovery).

---

## 3. Experiment Methodology

- **Randomization Unit:** `customer_id` (`dim_experiment`, 42,000 users: 21,098 `free_delivery`, 20,902 `control`). All inference is performed at **customer level**, never treating orders as independent observations.
- **Compliance:** 100% — every post-launch night order in `control` paid `₹25.00`; every post-launch night order in `free_delivery` paid `₹0.00`.
- **Balance Checks:** Two-sided binomial SRM test (`p = 0.3413`), Chi-square city distribution (`p = 0.4925`), pre-launch orders per user (`Welch t` & `Mann–Whitney U`), pre-launch GMV per user.
- **Statistical Tests:** Two-proportion z-test (conversion & repeat proportions), Welch's t-test + Mann–Whitney U + reproducible percentile bootstrap 95% CIs (`seed = 42`, `n_boot = 1,000`).
- **Novelty Analysis:** Customer-level weekly night orders/user across W9–W16, plus OLS linear trend test on weekly relative lift % (`slope = −4.26 pp/week`, `p = 0.0022`).

---

## 4. Forecasting Methodology (Bonus B)

- **Target:** Daily delivered night orders across all 16 night-enabled stores (56 post-launch days: `2026-09-28..2026-11-22`).
- **Validation:** Time-based holdout split — first 42 days train, last 14 days test.
- **Models Compared:** Seasonal Naive (7-day lag), Holt-Winters Exponential Smoothing (additive trend + weekly seasonality), and `SARIMA(1,0,1)×(1,0,1,7)`.
- **Winner (lowest RMSE):** `SARIMA(1,0,1)×(1,0,1,7)` (`MAE = 14.33`, `RMSE = 21.46`, `MAPE = 2.90%`). Refit on all 56 days to forecast 28 days (`2026-11-23..2026-12-20`) with 80% and 95% prediction intervals.

---

## 5. AI Judgment & Actual Observed Errors Caught During Development

AI assisted in scaffolding SQL queries, Python modules, Streamlit UI, unit tests, and PDF formatting. Every analytical output was independently cross-verified with DuckDB SQL, Pandas, and automated Pytest assertions. Three **real** errors/pitfalls observed during development are documented below:

1. **Silent DuckDB auto-typing of mixed UTC/IST timestamps (caught by assertion):**
   - *What happened:* When `load_data.py` initially used `read_csv_auto()` without column type overrides, DuckDB inferred `raw_orders.created_at` as `TIMESTAMP WITH TIME ZONE` across a mixed file containing naive IST and UTC `'Z'` strings, stripping the `'Z'` suffix and risking host-OS timezone shifts.
   - *How detected:* Automated assertion `assert raw_utc_count == raw_utc_by_z` failed (`102,224` vs `0`).
   - *How fixed:* Forced `types={'created_at': 'VARCHAR', 'city': 'VARCHAR', 'promo_code': 'VARCHAR'}` in `load_data.py` so raw strings are preserved verbatim and converted deterministically in Python/IST.

2. **Pandas index-alignment broadcasting bug (caught by runtime error):**
   - *What happened:* Computing `night_launch_mask` on `fct_delivered` *before* `merge(spine)` caused sparse pre-filter indices (max `325,376`) to outer-align with post-merge `RangeIndex(0, 316981)` inside `np.where(...)`, raising `ValueError: operands could not be broadcast together with shapes (325377,) (316981,) ()`.
   - *How fixed:* Added `.reset_index(drop=True)` on `fct_delivered` creation and computed `night_launch_post` *after* the merge.

3. **Human analytical judgment calls (prevented silent business mistakes):**
   - *Exact vs canonical duplicates:* Naive `df.duplicated()` yields **1,133** duplicates vs **3,702** true `order_id` duplicates across raw city spellings & `app`/`legacy_pos` systems (a 2,569-row error).
   - *Refund +6.0 hr timestamp offset:* Classifying refund rows by their own timestamp would misattribute **100%** of night refunds to morning hours (06:00–10:00 IST). Joining on `parent_order_id` restored accurate night (`2.72%`) vs day (`1.81%`) refund rates.
   - *Aggregate vs weekly experiment lift:* Reporting only the 8-week aggregate `+14.85%` lift without checking weekly decay would have supported a value-destroying free-delivery rollout. Also caught a raw-order-ratio text discrepancy (`+37.9%`/`+0.9%`) in the dashboard banner and replaced it with dynamic customer-level reads (`+36.57%`/`−0.03%`).
