# Warehouse Performance & Cost Optimization Benchmark

## 1. Local DuckDB ELT Benchmark (Observed Run)
Executed via `python -m pulse_pipelines run --start-date 2026-12-01 --end-date 2026-12-14 --users 15000`:

| Metric | Observed Value |
| :--- | ---: |
| Target Window | `2026-12-01` .. `2026-12-14` |
| End-to-End Runtime (Extract + Load + ELT + Quality) | `32.42 s` |
| Raw Mobile Events Loaded | `54,829` |
| Deduplicated Events (`QUALIFY ROW_NUMBER()`) | `52,737` |
| Exact Duplicates Stripped | `2,092` (`3.82%`) |
| Late-Arriving Offline Events Preserved (>1h lag) | `1,597` |
| IAP Subscription Receipts Processed | `4,530` |
| Ad Spend Records (Meta / TikTok / Google × 3 Apps × 10 Countries) | `1,260` |
| Total Ad Spend Reconciled | `$556,236.43` |
| Total Net IAP Revenue Reconciled (after store fee & refunds) | `$12,577.20` |
| Data Quality & Reconciliation Suite (`5/5` Checks) | **ALL PASS** (`$0.00` revenue drift) |

---

## 2. BigQuery Sandbox 30,000,000-Row Partition & Cluster Benchmark

[`scripts/bigquery_benchmark.sql`](../scripts/bigquery_benchmark.sql) generates **30,000,000 synthetic mobile app events** across 90 days directly inside **BigQuery Sandbox** (zero credit card required, within the 10 GB free storage / 1 TB monthly query tier) and compares identical 7-day app-filtered analytics queries:

1. **Baseline (`pulse_benchmark.events_unpartitioned`):** Heap table — forces BigQuery to scan all 90 days of `event_date`, `app_id`, `event_name`, `country_code`, and `user_id` columns.
2. **Optimized (`pulse_benchmark.events_partitioned_clustered`):**
   - `PARTITION BY event_date` (prunes 83 of 90 daily partitions for a 7-day lookback)
   - `CLUSTER BY app_id, event_name, country_code` (skips non-matching storage blocks inside the 7 remaining partitions)
   - `OPTIONS (require_partition_filter = TRUE)` (prevents accidental full-table scans)

### How to Reproduce & Record Live BigQuery Job Stats
1. Open [BigQuery Studio](https://console.cloud.google.com/bigquery) in a free BigQuery Sandbox project and create dataset `pulse_benchmark`.
2. Run Steps 1–2 of [`scripts/bigquery_benchmark.sql`](../scripts/bigquery_benchmark.sql).
3. Disable query cache (`More -> Query settings -> Uncheck "Use cached results"`), run Step 3A then Step 3B, and inspect **Job Information → Bytes processed**:

| Table Layout | Query Scope | Partition Pruning | Clustering Keys | Bytes Scanned (Run in BigQuery Sandbox) |
| :--- | :--- | :--- | :--- | :--- |
| `events_unpartitioned` | 7 days, 1 app, 1 event | None (90/90 days) | None | *Record from BigQuery Job Info* |
| `events_partitioned_clustered` | 7 days, 1 app, 1 event | 7/90 days + `require_partition_filter` | `app_id, event_name, country_code` | *Record from BigQuery Job Info* |

4. You can also estimate bytes scanned before running any SQL change via CI:
   ```bash
   python scripts/bq_cost_guard.py warehouse/dbt/models --dry-run --project <YOUR_GCP_PROJECT> --max-gb 5.0
   ```
