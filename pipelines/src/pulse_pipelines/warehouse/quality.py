from __future__ import annotations

import duckdb

from pulse_pipelines.models import QualityCheckResult


def run_quality_checks(conn: duckdb.DuckDBPyConnection) -> list[QualityCheckResult]:
    """
    Execute post-ELT data quality and financial reconciliation checks against DuckDB.
    """
    results: list[QualityCheckResult] = []

    dup_row = conn.execute(
        """
        SELECT COUNT(*) - COUNT(DISTINCT event_id)
        FROM stg_app_events
        """
    ).fetchone()
    dup_count = float(dup_row[0]) if dup_row else 0.0
    results.append(
        QualityCheckResult(
            check_name="zero_duplicate_events",
            passed=dup_count == 0.0,
            observed_value=dup_count,
            details="stg_app_events must contain zero duplicate event_id keys",
        )
    )

    null_pk_row = conn.execute(
        """
        SELECT COUNT(*) FROM stg_app_events
        WHERE event_id IS NULL OR app_id IS NULL OR user_id IS NULL OR event_ts IS NULL
        """
    ).fetchone()
    null_pks = float(null_pk_row[0]) if null_pk_row else 0.0
    results.append(
        QualityCheckResult(
            check_name="non_null_primary_keys",
            passed=null_pks == 0.0,
            observed_value=null_pks,
            details="Primary identifiers and event_ts in stg_app_events must be non-null",
        )
    )

    rev_row = conn.execute(
        """
        SELECT ABS(
            COALESCE((SELECT SUM(net_revenue_usd) FROM stg_subscriptions), 0.0) -
            COALESCE((SELECT SUM(net_revenue_usd) FROM fct_growth_unit_economics), 0.0)
        )
        """
    ).fetchone()
    rev_diff = round(float(rev_row[0]) if rev_row else 0.0, 4)
    results.append(
        QualityCheckResult(
            check_name="revenue_reconciliation",
            passed=rev_diff < 0.01,
            observed_value=rev_diff,
            details="Staging subscription net revenue must reconcile with mart unit economics within $0.01",
        )
    )

    funnel_row = conn.execute(
        """
        SELECT COUNT(*) FROM fct_trial_conversion_funnel
        WHERE installs < onboarding_completed
           OR onboarding_completed < paywall_views
           OR paywall_views < trials_started
           OR trials_started < paid_conversions
        """
    ).fetchone()
    funnel_violations = float(funnel_row[0]) if funnel_row else 0.0
    results.append(
        QualityCheckResult(
            check_name="funnel_monotonicity",
            passed=funnel_violations == 0.0,
            observed_value=funnel_violations,
            details="Funnel stages must be monotonically non-increasing across cohorts",
        )
    )

    retention_row = conn.execute(
        """
        SELECT COUNT(*) FROM fct_cohort_retention
        WHERE d1_retention_rate < 0 OR d1_retention_rate > 1.0
           OR d7_retention_rate < 0 OR d7_retention_rate > 1.0
        """
    ).fetchone()
    ret_violations = float(retention_row[0]) if retention_row else 0.0
    results.append(
        QualityCheckResult(
            check_name="retention_bounds",
            passed=ret_violations == 0.0,
            observed_value=ret_violations,
            details="D1 and D7 retention rates must remain within [0.0, 1.0]",
        )
    )

    return results
