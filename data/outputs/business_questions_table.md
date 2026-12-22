# Zippto Night Owl — 12 Business Questions (SQL Results)

| # | Business Question | Result | Interpretation |
|---|---|---|---|
| **Q1** | How many delivered orders are there after cleaning across all 16 weeks? | `316,981` | 316,981 delivered, non-test, deduplicated orders across 16 weeks (W1–W16, 2026-08-03 to 2026-11-22 IST). |
| **Q2** | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | `1. Bengaluru: ₹32,123,771.74 | 2. Mumbai: ₹29,164,027.49 | 3. Gurugram: ₹17,017,372.66 | 4. Hyderabad: ₹16,815,852.52` | Ranked net GMV since launch: #1 Bengaluru: ₹32,123,771.74 (33.77%); #2 Mumbai: ₹29,164,027.49 (30.66%); #3 Gurugram: ₹17,017,372.66 (17.89%); #4 Hyderabad: ₹16,815,852.52 (17.68%). |
| **Q3** | What share of orders since launch are night orders (%)? | `16.89%` | 16.89% of post-launch delivered orders are night orders (29,343 of 173,726). |
| **Q4** | What is the average order value (GMV) for night and day orders since launch? | `Night: ₹475.08 | Day: ₹575.30` | Night AOV is ₹475.08 vs Day AOV ₹575.30 (-17.4% smaller basket at night). |
| **Q5** | What is the on-time delivery % for night and day orders since launch? | `Night: 80.31% | Day: 66.58%` | Night on-time % is 80.31% vs Day 66.58% (+13.73 pp better at night due to lower traffic). |
| **Q6** | What is the contribution margin per order for night and day orders since launch? | `Night: ₹-21.52 | Day: ₹97.17` | Night CM/order is ₹-21.52 (total ₹-631,513.43) vs Day ₹97.17 (total ₹14,030,313.76). Refund-adjusted (22% margin loss): Night ₹-24.36, Day ₹94.88. |
| **Q7** | Which city has the most negative contribution margin per night order? | `Hyderabad: ₹-52.14/order` | Hyderabad has the most negative night CM/order at ₹-52.14 (total ₹-263,896.17; only 22.59 orders/store-night, pushing fixed store cost to ₹101.80/order). |
| **Q8** | What is the night repeat rate (customers with >=2 night orders / >=1 night order)? | `85.72%` | 85.72% of night customers placed ≥2 night orders (7,687 of 8,968 customers). |
| **Q9** | What is the refund rate (refunded GMV / GMV * 100) for night and day orders since launch? | `Night: 2.72% | Day: 1.81%` | Night refund rate is 2.72% vs Day 1.81% (+0.91 pp higher at night; attributed via parent order timestamp). |
| **Q10** | How many duplicate order rows were removed? | `3,702 rows` | 3,702 duplicate order_id rows removed (340,249 raw → 336,547 unique order IDs). |
| **Q11** | How many raw rows have timestamps stamped in UTC? | `102,224 rows` | 102,224 raw rows (30.04%) carry UTC 'Z' timestamps (all from source_system='legacy_pos'). |
| **Q12** | Experiment: night orders per assigned user (free_delivery vs control) and % lift? | `T=0.7467 | C=0.6501 | Diff=+0.0966 | Lift=+14.85%` | Treatment (`free_delivery`): 0.7467 night orders/user (15,754 / 21,098) vs Control: 0.6501 (13,589 / 20,902). Abs diff: +0.0966, Lift: +14.85% (but decays across weeks—see novelty analysis). |
