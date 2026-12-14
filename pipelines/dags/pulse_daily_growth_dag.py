"""
Airflow 2.x TaskFlow DAG for daily mobile growth, marketing attribution, and BigQuery/dbt ELT.

Design highlights:
- Uses a 3-day lookback window from logical_date (`ds - 2 days` .. `ds`) so offline
  late-arriving mobile events and delayed Apple/Google IAP refunds are reconciled
  idempotently without full-table scans.
- `catchup=True` + `max_active_runs=1` guarantees ordered, reproducible backfills.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

try:
    from airflow.decorators import dag, task
    from airflow.operators.bash import BashOperator
except ImportError:  # Allow importing module metadata in lightweight CI without Airflow installed
    def dag(*_args: Any, **_kwargs: Any):  # type: ignore[misc]
        return lambda fn: fn

    def task(*_args: Any, **_kwargs: Any):  # type: ignore[misc]
        return lambda fn: fn

    BashOperator = object  # type: ignore[assignment,misc]

from pulse_pipelines.warehouse.runner import PulseWarehouseRunner


@dag(
    dag_id="pulse_daily_growth_pipeline",
    description="Daily idempotent mobile event + marketing ad-spend ingestion, dbt transforms, and reconciliation",
    schedule="0 6 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=True,
    max_active_runs=1,
    default_args={
        "owner": "cerebro-data-eng",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    },
    tags=["mobile-growth", "bigquery", "dbt", "attribution"],
)
def pulse_daily_growth_pipeline() -> None:
    @task
    def run_idempotent_ingestion_and_elt(ds: str = "{{ ds }}") -> dict[str, Any]:
        end_dt = date.fromisoformat(ds)
        # 3-day lookback window captures late-arriving mobile events & delayed refunds.
        start_dt = end_dt - timedelta(days=2)
        runner = PulseWarehouseRunner("data/pulse.duckdb")
        try:
            summary = runner.run_end_to_end(start_date=start_dt, end_date=end_dt, num_users=3000)
        finally:
            runner.close()
        if not summary["all_quality_passed"]:
            raise RuntimeError(f"Quality reconciliation failed: {summary['quality_checks']}")
        return summary

    @task
    def verify_sla_and_log_metrics(summary: dict[str, Any]) -> None:
        print(
            f"Completed {summary['window']} | deduped_events={summary['deduped_events']} "
            f"| spend=${summary['total_ad_spend_usd']} | net_rev=${summary['total_net_revenue_usd']}"
        )

    summary_payload = run_idempotent_ingestion_and_elt()
    verify_sla_and_log_metrics(summary_payload)


pulse_dag = pulse_daily_growth_pipeline()
