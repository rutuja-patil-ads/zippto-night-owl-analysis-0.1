# Zippto Night Owl — Data Analyst (Gen AI) Build

This repository contains a reproducible analysis, SQL answer queries, a Streamlit dashboard, and report artifacts for the Zippto Night Owl case.

## Results snapshot
- Clean delivered orders, all 16 weeks: **316,981**
- Delivered orders since launch: **173,726**
- Night share since launch: **16.89%**
- Night contribution margin/order: **−₹21.52**
- Day contribution margin/order: **₹97.17**
- Free-delivery lift in night orders per assigned user: **14.85%**

## Repository layout
- `analysis.py` — reusable Python cleaning and analysis pipeline.
- `analysis.ipynb` — notebook entry point.
- `sql/answers.sql` — PostgreSQL query set for the 12 questions.
- `app.py` — Streamlit dashboard.
- `outputs/answer_table.csv` — answers and query descriptions.
- `outputs/data_quality_audit.csv` — row counts and fixes.
- `outputs/dashboard_orders.csv` — cleaned order-level dashboard data since launch.
- `outputs/margin_by_hour_city.csv` — contribution margin by hour band and city.
- `outputs/experiment_weekly.csv` — weekly experiment lift / novelty check.
- `reports/Zippto_CFO_Memo.pdf` — one-page CFO memo.
- `reports/Zippto_Analysis_Report.pdf` — full analysis report.

## Re-run the analysis
1. Create a `data/` folder.
2. Put the original challenge files in `data/`: `orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_rider_by_hour.csv`, and `cost_sheet.json`.
3. Install dependencies: `pip install -r requirements.txt`.
4. Run: `python analysis.py` (the notebook imports the same pipeline).

The precomputed `outputs/dashboard_orders.csv` is included so the dashboard can be previewed without re-running the raw-data pipeline.

## Run the dashboard
`streamlit run app.py`

## Deploy
Push this folder to a public GitHub repository, then deploy `app.py` using Streamlit Community Cloud. Set the app file path to `app.py`. Ensure the repository contains `outputs/dashboard_orders.csv`.

## Methodology notes
- `legacy_pos` rows with timestamps ending in `Z` are UTC; convert to Asia/Kolkata before applying the night window. `app` timestamps are already IST.
- Deduplicate by `order_id`, preferring the app row for cross-system duplicates.
- Exclude test and non-delivered rows from the 12 business answers.
- Refund rows are negative GMV adjustments linked by the base order ID.
- Primary contribution margin follows the supplied cost sheet: `0.22 * (GMV - discount) + delivery_fee - rider_cost - packaging - night_store_cost`.
- Night store cost is counted for every night-enabled store-night since launch, including store-nights with no orders.
- Experiment denominators include all assigned users, including those with zero night orders.
