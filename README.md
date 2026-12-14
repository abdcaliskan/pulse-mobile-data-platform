# Pulse Mobile Data Platform

End-to-end **multi-app consumer AI analytics & marketing attribution platform** built across **TypeScript (Node.js)**, **Python**, **DuckDB / BigQuery SQL**, **dbt**, **Apache Airflow**, **LookML**, and **GitHub Actions**.

Designed around high-volume mobile product & growth data engineering workflows: at-least-once event deduplication, Apple/Google IAP receipt state transitions with refund reversal, 7-day click / 24-hour view attribution matching, late-arriving offline mobile telemetry, partition-pruned incremental warehouse modeling, and **AI-native SQL cost guardrails**.

---

## Architecture

```mermaid
flowchart LR
    A["Mobile Apps (photo_pulse, lingua_ai, fit_mind)"] -->|Events & IAP Receipts| B["TypeScript Event Router (services/event-router)"]
    B -->|Valid Events| C["Raw Landing (DuckDB / BigQuery)"]
    B -->|Invalid Payloads| DLQ["Dead-Letter Queue"]
    M["Ad Platforms (Meta, TikTok, Google Ads)"] -->|Python Extractors w/ Retry| C
    C -->|Airflow Daily DAG + 3d Lookback| D["dbt / SQL Staging & Intermediate"]
    D -->|insert_overwrite + Partition & Cluster| E["Analytics Marts (Retention, Funnel, ROAS, LTV)"]
    E --> F["LookML Semantic Layer (PDTs, Datagroups, Explores)"]
    CI["AI-Native Guardrails (AGENTS.md + bq_cost_guard.py + GitHub Actions)"] -.->|Static & Dry-Run Checks| D
```

---

## Repository Structure

| Path | Purpose |
| :--- | :--- |
| [`services/event-router/`](services/event-router) | Modular **TypeScript / Node.js** ingestion service (`zod` validation, bounded TTL deduplicator, 7d/24h attribution matcher, Apple/Google IAP receipt state machine, DLQ, Vitest suite, Dockerfile) |
| [`pipelines/`](pipelines) | Modular **Python** marketing ad extractors (Meta/TikTok/Google with exponential backoff), dirty synthetic event generator (~4% duplicates, ~3% 1–3 day late arrivals, ~5% refunds), partition-idempotent **DuckDB ELT runner**, reconciliation checks, and **Airflow 2.x TaskFlow DAG** |
| [`warehouse/dbt/`](warehouse/dbt) | **BigQuery SQL** dbt project (`stg_app_events`, `stg_subscriptions`, `stg_ad_spend`, `int_user_attribution`, gap-and-islands `int_user_sessions`, incremental `insert_overwrite` `fct_app_events`, `fct_cohort_retention`, `fct_trial_conversion_funnel`, `fct_growth_unit_economics`, and schema tests) |
| [`lookml/`](lookml) | **LookML** semantic layer (`pulse_growth.model.lkml`, `datagroups`, `explores`, ROAS/LTV/CAC/Payback measures, and clustered **PDT** `pdt_user_ltv_cohorts`) |
| [`scripts/bq_cost_guard.py`](scripts/bq_cost_guard.py) | CI **SQL Cost Guard** (blocks `SELECT *`, unpruned `MERGE`, and unpartitioned marts offline; supports `--dry-run` BigQuery byte & USD estimation) |
| [`scripts/bigquery_benchmark.sql`](scripts/bigquery_benchmark.sql) | **30,000,000-row** BigQuery Sandbox benchmark comparing unpartitioned vs `PARTITION BY event_date CLUSTER BY app_id, event_name, country_code` |
| [`AGENTS.md`](AGENTS.md) & [`docs/ai-audit-log.md`](docs/ai-audit-log.md) | Explicit agent coding guardrails + real audit log of subtle SQL/pipeline bugs caught during critical review |

---

## Quickstart & Local Verification

### 1. TypeScript Event Router (`services/event-router`)
```bash
cd services/event-router
npm ci
npm run typecheck
npm test
```

### 2. Python Pipelines, SQL Cost Guard & End-to-End ELT
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -e "./pipelines[dev]"

pytest pipelines/tests scripts/tests -v
python scripts/bq_cost_guard.py warehouse/dbt/models

python -m pulse_pipelines run \
  --start-date 2026-12-01 \
  --end-date 2026-12-14 \
  --users 15000 \
  --db-path data/pulse.duckdb \
  --report-path docs/latest_kpi_report.md
```

### 3. Docker Compose
```bash
docker compose up --build
```

---

## Key Engineering Highlights
1. **Idempotent Backfills & Late-Arriving Mobile Events:** Both [`pipelines/dags/pulse_daily_growth_dag.py`](pipelines/dags/pulse_daily_growth_dag.py) and [`warehouse/dbt/models/marts/fct_app_events.sql`](warehouse/dbt/models/marts/fct_app_events.sql) use a **3-day lookback window** with partition-scoped replacement (`insert_overwrite` / transactional `DELETE + INSERT`), preserving offline delayed mobile telemetry without scanning historical partitions.
2. **Financial Reconciliation:** Negative net-revenue reversal on refunds in both TypeScript (`ReceiptStateMachine`) and SQL (`stg_subscriptions`), verified post-load by `revenue_reconciliation` (`< $0.01` drift).
3. **AI-Native Cost Governance:** [`AGENTS.md`](AGENTS.md) + [`scripts/bq_cost_guard.py`](scripts/bq_cost_guard.py) run in GitHub Actions CI on every push/PR, while [`.github/workflows/daily-pipeline.yml`](.github/workflows/daily-pipeline.yml) executes a scheduled daily cron run (`0 6 * * *`) and publishes KPI report artifacts.
4. **30M-Row BigQuery Sandbox Benchmark:** See [`docs/cost_benchmark_report.md`](docs/cost_benchmark_report.md) and [`scripts/bigquery_benchmark.sql`](scripts/bigquery_benchmark.sql).
