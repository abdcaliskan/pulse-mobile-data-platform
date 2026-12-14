# AGENTS.md — Repository Engineering Standards for AI Coding Agents

All AI agents (Claude Code, Google Antigravity, Cursor) and human contributors modifying SQL, dbt models, or pipelines in this repository MUST follow these warehouse and reliability guardrails.

## 1. BigQuery Cost & Partitioning Rules
1. **No `SELECT *` in production models or queries.** Always project explicit columns to preserve columnar scan efficiency.
2. **Every mart / fact table (`warehouse/dbt/models/marts/*.sql`) MUST define:**
   - `partition_by` on a `DATE` or `TIMESTAMP` column
   - `cluster_by` aligned with high-cardinality filter/join keys (`app_id`, `event_name`, `country_code`, `attributed_channel`)
   - `require_partition_filter=true`
3. **Every staging / downstream query against raw or mart event tables MUST prune by partition date** (e.g., `WHERE event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL ... DAY)`).
4. **Never write unpruned `MERGE` statements** against partitioned tables. Always constrain both target and source on the partition column or prefer dbt's `insert_overwrite` strategy over a bounded lookback window.

## 2. Mobile Data Correctness Rules
1. **At-least-once delivery:** Raw mobile events can arrive duplicated. Staging MUST deduplicate via `QUALIFY ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY received_ts ASC) = 1`.
2. **Late-arriving offline events:** Mobile users generate events offline that flush 24–72 hours later. Incremental models MUST use a **minimum 3-day lookback window** based on `event_date` rather than `event_ts > MAX(event_ts)`.
3. **Net revenue & refunds:** Always compute net IAP revenue after store fees (`1 - store_fee_pct`) and reverse refunded transactions negatively so cohort LTV reconciles with finance ledgers.
4. **Idempotent backfills:** Re-running any pipeline or Airflow DAG for an already-processed date window MUST yield identical row counts and dollar totals.

## 3. Verification Checklist Before Merging
- [ ] `services/event-router`: `npm run typecheck && npm test`
- [ ] `pipelines`: `pytest pipelines/tests scripts/tests`
- [ ] SQL Cost Guard: `python scripts/bq_cost_guard.py warehouse/dbt/models` exits `0`
- [ ] Any subtle AI-generated bug caught during review is documented in `docs/ai-audit-log.md`.
