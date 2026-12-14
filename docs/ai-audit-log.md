# AI-Native Engineering Audit Log

This log documents real instances where agentic coding tools (Claude Code / Google Antigravity / Cursor) accelerated scaffolding, and where **critical human review** caught subtle data-engineering defects before they reached the warehouse.

---

## Audit 01 — Unbounded `MERGE` Scan in Incremental Fact Model
- **Agent Proposal:** The initial draft of `warehouse/dbt/models/marts/fct_app_events.sql` used dbt's `incremental_strategy='merge'` on `unique_key='event_id'` without partition pruning on the target table.
- **Defect Caught:** In BigQuery, a `MERGE` joining on `event_id` without a static or dynamic partition predicate scans **every historical partition** of the target table on every daily run—turning a ~200 MB incremental refresh into a full multi-GB scan as the table grows.
- **Human Fix:** Switched to `incremental_strategy='insert_overwrite'` with `partition_by={'field': 'event_date', 'data_type': 'date'}` + `require_partition_filter=true`, and added a static `unpruned_merge` rule to [`scripts/bq_cost_guard.py`](../scripts/bq_cost_guard.py) so CI blocks any future PR introducing an unpruned `MERGE`.

---

## Audit 02 — Naive Watermark Dropping 3% Late-Arriving Offline Mobile Events
- **Agent Proposal:** Incremental filter `WHERE event_ts > (SELECT MAX(event_ts) FROM {{ this }})`.
- **Defect Caught:** Mobile apps frequently buffer telemetry offline (flights, subway, background kill) and flush events **24–72 hours after `event_ts`**. Filtering by `MAX(event_ts)` permanently drops late-arriving events whenever a newer online event has already landed.
- **Human Fix:**
  1. Partitioned `fct_app_events` by `event_date` and replaced the watermark filter with a **3-day lookback window** (`WHERE e.event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 3 DAY)`).
  2. Added intentional 1–3 day delayed events into `pipelines/src/pulse_pipelines/generators/synthetic_data.py` so automated E2E tests verify late events survive ingestion and reconciliation.

---

## Audit 03 — Double-Counting Gross Revenue After Apple/Google Refunds
- **Agent Proposal:** Initial `stg_subscriptions` SQL filtered `WHERE event_type IN ('converted', 'renewed')` to calculate LTV and ROAS.
- **Defect Caught:** Excluding `refunded` rows ignores chargebacks/refunds after initial conversion, inflating reported ROAS by ~5% and breaking reconciliation with App Store / Play Console payouts.
- **Human Fix:** Kept `refunded` events in `stg_subscriptions` as negative `net_revenue_usd` (`-gross_amount_usd * (1 - store_fee_pct)`), enforced the same rule in the TypeScript `ReceiptStateMachine`, and added `revenue_reconciliation` in `pipelines/src/pulse_pipelines/warehouse/quality.py` to assert zero drift (`< $0.01`) between staging receipts and mart unit economics.
