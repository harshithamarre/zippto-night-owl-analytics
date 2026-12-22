# CFO Executive Memo: Should Zippto Continue Midnight-to-4 AM Delivery?

**To:** Chief Financial Officer & Executive Leadership  
**From:** Zippto Night Owl Analytics Team  
**Period Analyzed:** Weeks 1–16 (Aug 3 – Nov 22, 2026 IST); Night Delivery Launched Week 9 (Sep 28, 2026)  
**Dataset:** 316,981 cleaned, deduplicated, non-test delivered orders (DuckDB validated)

---

## Executive Recommendation

**Selective Continuation & Restructuring — Do NOT shut down entirely, and Do NOT offer free night delivery.**

1. **End free night delivery immediately** and charge a flat ₹25 night delivery fee (with potential ₹30–35 / ₹399 MOV test in lower-density zones). Free delivery accounts for **82.1% (`-₹518,522`)** of all night losses while its demand lift collapsed to **−0.03% by Week 16**.
2. **Keep all 8 night dark stores operating in Bengaluru and Mumbai.** On paid control orders (₹25 fee), **Bengaluru earns `+₹10.58/order`** (`+₹50,076` across 8 wks) and **Mumbai earns `+₹4.31/order`** (`+₹17,513` across 8 wks).
3. **Consolidate Gurugram and Hyderabad from 4 to 2 night dark stores per city** (8-week pilot with SLA guardrail ≥75% on-time), lifting utilization from ~23 orders/store-night above the **37.1 orders/store-night breakeven** threshold.

---

## Three Strongest Pieces of Quantitative Evidence

1. **Free delivery burns ₹5.19L for a transient novelty effect:**
   - Blended night losses total **`-₹631,513`** (`-₹21.52/order`). `free_delivery` loses **`-₹32.91/order`** (`-₹518,522`), while `control` loses only **`-₹8.31/order`** (`-₹112,991`).
   - Although the 8-week headline experiment lift is **+14.85%** (`0.7467` vs `0.6501` night orders/assigned user), weekly customer-level lift decayed steadily from **+36.57% (Week 9)** down to **−0.03% (Week 16)** (slope = **−4.26 pp/week**, `p = 0.0022`, `R² = 0.81`).
2. **High-density cities are already margin-positive at a ₹25 delivery fee:**
   - Fixed dark-store cost is **₹2,300/store-night** (896 store-nights = `₹2,060,800` total; 0 zero-order nights).
   - At ₹25 fee (variable CM `₹61.99/order`), breakeven is **37.1 orders/store-night** — achieved by Bengaluru (`44.96`) and Mumbai (`40.06`), missed by Gurugram (`23.39`) and Hyderabad (`22.59`).
   - At ₹0 fee (variable CM `₹37.26/order`), breakeven jumps to **61.7 orders/store-night** — unachievable in every city.
3. **Strong night repeat habit, but zero daytime halo retention:**
   - Night repeat rate is **85.72%** (7,687 / 8,968 customers placed ≥2 night orders), and on-time delivery is **80.31%** (vs **66.58%** day).
   - However, night adopters did **not** order more during the day post-launch: **3.439 vs 3.437** daytime orders/user (diff = `+0.0018`, `p = 0.9602`). Night delivery must stand on its own P&L.

---

## Night vs. Day & City-Level Economics (Since Launch, W9–W16)

| Segment / City | Orders | Ord / Store-Night | AOV | Var CM / Ord | Fixed / Ord | Blended CM / Ord | Paid (₹25) CM / Ord | Total CM (8 wks) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Day Orders (All Cities)** | 144,383 | — | ₹575.30 | ₹97.17 | ₹0.00 | **₹97.17** | — | **₹14,030,314** |
| **Night Orders (All Cities)** | 29,343 | 32.75 | ₹475.08 | ₹48.71 | ₹70.23 | **−₹21.52** | **−₹8.31** | **−₹631,513** |
| Night — Bengaluru | 10,070 | 44.96 | ₹477.32 | ₹49.39 | ₹51.16 | −₹1.77 | **+₹10.58** | −₹17,816 |
| Night — Mumbai | 8,973 | 40.06 | ₹472.94 | ₹48.01 | ₹57.42 | −₹9.41 | **+₹4.31** | −₹84,422 |
| Night — Gurugram | 5,239 | 23.39 | ₹471.39 | ₹47.69 | ₹98.34 | −₹50.65 | −₹37.14 | −₹265,380 |
| Night — Hyderabad | 5,061 | 22.59 | ₹478.21 | ₹49.65 | ₹101.79 | −₹52.14 | −₹38.24 | −₹263,896 |

*Refund-adjusted sensitivity (−22% margin on refunded GMV):* Night CM/order drops from `−₹21.52` to `−₹24.36`; Day drops from `₹97.17` to `₹94.88`.

---

## Restructuring Scenarios (Conservative Control-Group Scaling)

| Scenario | Est. 8-Wk CM | Annualized CM | Key Assumption |
|---|---:|---:|---|
| Status Quo (actual W9–W16, 50% free delivery, 16 stores) | −₹631,513 | −₹4,104,837 | Observed historical result |
| End Free Delivery (₹25 fee, keep all 16 stores) | −₹368,272 | −₹2,393,769 | Scaled control-group economics |
| End Free Delivery + BLR & MUM Only (8 stores) | **+₹63,479** | **+₹412,616** | Exits GUR/HYD night window |
| End Free Delivery + Consolidate GUR/HYD (4→2 stores, 85% retained) | **+₹57,130** | **+₹371,346** | Stress test: 15% radius churn |
| End Free Delivery + Consolidate GUR/HYD (4→2 stores, 100% retained) | **+₹146,928** | **+₹955,031** | 2 stores absorb ~45 ord/store-night |

---

## Key Risks & 90-Day Action Plan

- **Radius / SLA risk:** Consolidating Gurugram & Hyderabad lengthens delivery trips; enforce a ≥75% on-time guardrail.
- **Higher night refund rate:** Night refunds (`2.72%`) exceed Day (`1.81%`) by +0.91 pp — audit missing-item and cold-chain defects.
- **Short history:** Only 8 post-launch weeks exist; holiday/weather seasonality is unobserved. Our **SARIMA(1,0,1)×(1,0,1,7)** forecast (holdout `MAPE = 2.9%`) projects **13,771 night orders** over the next 28 days (`491.8/night`).
- **Action plan:** (Days 1–7) Sunset free night delivery → (Weeks 2–4) Maintain BLR & MUM night ops → (Weeks 3–6) Pilot GUR & HYD 4→2 store consolidation → (Weeks 5–12) Night refund root-cause audit & fee elasticity test.
