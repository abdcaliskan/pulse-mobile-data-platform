# Pulse Mobile Growth Pipeline — Daily KPI & Quality Report

- **Window:** `2026-12-01..2026-12-14`
- **Execution Time:** `33362.6 ms`
- **Raw Events Loaded:** `54,878`
- **Deduplicated Events:** `52,772` (`2,106` duplicates stripped)
- **Late-Arriving Events (>1h lag):** `1,597`
- **Total Installs / Paid Conversions:** `15,000` / `1,410`
- **Total Ad Spend (USD):** `$556,236.43`
- **Total Net IAP Revenue (USD):** `$12,577.20`

## Data Quality & Reconciliation Checks

| Check | Status | Observed | Details |
| :--- | :---: | ---: | :--- |
| `zero_duplicate_events` | **PASS** | `0.0` | stg_app_events must contain zero duplicate event_id keys |
| `non_null_primary_keys` | **PASS** | `0.0` | Primary identifiers and event_ts in stg_app_events must be non-null |
| `revenue_reconciliation` | **PASS** | `0.0` | Staging subscription net revenue must reconcile with mart unit economics within $0.01 |
| `funnel_monotonicity` | **PASS** | `0.0` | Funnel stages must be monotonically non-increasing across cohorts |
| `retention_bounds` | **PASS** | `0.0` | D1 and D7 retention rates must remain within [0.0, 1.0] |
