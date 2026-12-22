# Zippto Night Owl — Detailed Business Analysis

## 1. All 12 Business Questions (Verified DuckDB SQL + Pandas)

| # | Business Question | Result | Interpretation |
|---|---|---|---|
| **Q1** | Delivered orders after cleaning (all 16 weeks) | `316,981` | Non-test, deduplicated delivered orders (Aug 3 – Nov 22, 2026 IST). |
| **Q2** | Net GMV by city since launch (ranked) | `1. Bengaluru: ₹32,123,771.74 \| 2. Mumbai: ₹29,164,027.49 \| 3. Gurugram: ₹17,017,372.66 \| 4. Hyderabad: ₹16,815,852.52` | Bengaluru + Mumbai drive 64.4% of post-launch net GMV. |
| **Q3** | Night order share since launch (%) | `16.89%` | 29,343 night orders out of 173,726 post-launch delivered orders. |
| **Q4** | Average order value (GMV), night vs day | `Night: ₹475.08 \| Day: ₹575.30` | Night baskets are 17.4% smaller than daytime baskets. |
| **Q5** | On-time delivery %, night vs day | `Night: 80.31% \| Day: 66.58%` | Night deliveries outperform Day by +13.73 pp (lower traffic). |
| **Q6** | Contribution margin / order, night vs day | `Night: ₹-21.52 \| Day: ₹97.17` | Night total: `−₹631,513.43`; Day total: `+₹14,030,313.76`. Refund-adjusted (−22% of refund GMV): Night `−₹24.36`, Day `₹94.88`. |
| **Q7** | City with most negative night CM / order | `Hyderabad: ₹-52.14/order` | Total `−₹263,896.17`; only `22.59` orders/store-night (`₹101.79` fixed cost/order). |
| **Q8** | Night repeat rate | `85.72%` | 7,687 of 8,968 night customers placed ≥2 night orders since launch. |
| **Q9** | Refund rate (Refunded GMV / GMV × 100) | `Night: 2.72% \| Day: 1.81%` | Night refund rate is +0.91 pp higher (linked via parent order timestamp). |
| **Q10** | Duplicate order rows removed | `3,702 rows` | 1,133 exact full-row + 2,569 cross-system/city-spelling duplicates. |
| **Q11** | Raw rows with timestamps stamped in UTC | `102,224 rows` | 30.04% of raw orders (all `source_system = 'legacy_pos'`, ISO `'Z'`). |
| **Q12** | Experiment: night orders per assigned user | `T=0.7467 \| C=0.6501 \| Diff=+0.0966 \| Lift=+14.85%` | Customer-level 8-week lift is positive overall, but decayed to −0.03% by W16. |

Full SQL queries are stored in [`sql/business_questions.sql`](../sql/business_questions.sql).

---

## 2. Unit Economics Decomposition

- **Why Night loses `₹21.52/order` overall:**
  - Smaller basket: `₹475.08` vs `₹575.30` day (`−₹22.05` goods margin delta before discounts).
  - Higher rider cost: `₹58.00` vs `₹34–₹42` day (`+₹22–₹24` cost penalty).
  - Fixed night dark store cost: `₹2,300/store-night` = `₹70.23/order` average (`₹51.16` in BLR, `₹57.42` in MUM, `₹98.34` in GUR, `₹101.79` in HYD).
  - Free-delivery subsidy: 53.7% of night orders paid `₹0` delivery fee instead of `₹25`.
- **15 of 16 night-enabled stores** are negative in blended total CM across W9–W16; **only `SBEN` high-volume stores approach breakeven blended**, while **all 8 Bengaluru & Mumbai stores turn profitable at ₹25 fee** (`control` average: BLR `+₹10.58/order`, MUM `+₹4.31/order`).

---

## 3. Free-Delivery Experiment & Novelty Decay

- **Randomization verified:** 42,000 customers (`21,098` `free_delivery`, `20,902` `control`; SRM binomial `p = 0.3413`; city chi-square `p = 0.4925`).
- **8-Week Effect:** Significant lift in conversion and night order frequency (`+14.85%`), but **severely negative CM impact** because free delivery gives away `₹25/order` on both incremental and inframarginal orders.
- **Weekly Novelty Decay:** Lift declined monotonically from **+36.57% in Week 9** to **−0.03% in Week 16** (linear slope `−4.26 pp/week`, `p = 0.0022`). By Week 16, free delivery produces **zero incremental demand** while still burning ₹25 per order!

---

## 4. Bonus Analyses Summary

- **Bonus A (Daytime Halo Effect):** Night adopters (`n = 8,968`) vs non-night users (`n = 33,032`) placed virtually identical daytime orders both pre-launch (`3.454` vs `3.399`) and post-launch (`3.439` vs `3.437`, diff `+0.0018`, `p = 0.9602`). Correlation caveat: observational self-selection; no evidence of daytime halo.
- **Bonus B (4-Week Demand Forecast):** On a 14-day time-based holdout, **`SARIMA(1,0,1)×(1,0,1,7)`** achieved the lowest RMSE (`21.46`, `MAE = 14.33`, `MAPE = 2.90%`), beating Seasonal Naive (`RMSE = 27.33`) and Holt-Winters (`RMSE = 26.70`). Projected 28-day demand (Nov 23 – Dec 20, 2026): **13,771 night orders** (`491.8/night`).
