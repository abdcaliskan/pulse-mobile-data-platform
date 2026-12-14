from __future__ import annotations

from datetime import date
from pathlib import Path
import time
from typing import Any

import duckdb

from pulse_pipelines.extractors.marketing_ads import extract_all_channels
from pulse_pipelines.generators.synthetic_data import generate_synthetic_mobile_data
from pulse_pipelines.models import AdSpendRecord, AppEventRecord, SubscriptionRecord
from pulse_pipelines.warehouse.quality import run_quality_checks


class PulseWarehouseRunner:
    """
    Local DuckDB ELT engine mirroring the BigQuery dbt staging -> intermediate -> marts
    pipeline. Enforces partition-idempotent loads so re-runs and backfills never
    create duplicate rows or inflated revenue.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = duckdb.connect(str(self.db_path))
        self._init_raw_tables()

    def close(self) -> None:
        self.conn.close()

    def _init_raw_tables(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS raw_app_events (
                event_id VARCHAR,
                app_id VARCHAR,
                user_id VARCHAR,
                session_id VARCHAR,
                event_name VARCHAR,
                event_ts TIMESTAMP,
                received_ts TIMESTAMP,
                event_date DATE,
                country_code VARCHAR,
                platform VARCHAR,
                channel VARCHAR,
                campaign_id VARCHAR,
                click_ts TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS raw_subscriptions (
                transaction_id VARCHAR,
                original_transaction_id VARCHAR,
                app_id VARCHAR,
                user_id VARCHAR,
                store VARCHAR,
                event_type VARCHAR,
                gross_amount_usd DOUBLE,
                store_fee_pct DOUBLE,
                event_ts TIMESTAMP,
                event_date DATE
            );

            CREATE TABLE IF NOT EXISTS raw_ad_spend (
                spend_date DATE,
                app_id VARCHAR,
                channel VARCHAR,
                campaign_id VARCHAR,
                country_code VARCHAR,
                spend_usd DOUBLE,
                impressions BIGINT,
                clicks BIGINT
            );
            """
        )

    def load_partition_idempotent(
        self,
        start_date: date,
        end_date: date,
        events: list[AppEventRecord],
        subscriptions: list[SubscriptionRecord],
        ad_spend: list[AdSpendRecord],
    ) -> dict[str, int]:
        """Replace target date window atomically before inserting raw batches."""
        self.conn.execute("BEGIN TRANSACTION")
        try:
            self.conn.execute(
                "DELETE FROM raw_app_events WHERE event_date BETWEEN ? AND ?",
                [start_date, end_date],
            )
            self.conn.execute(
                "DELETE FROM raw_subscriptions WHERE event_date BETWEEN ? AND ?",
                [start_date, end_date],
            )
            self.conn.execute(
                "DELETE FROM raw_ad_spend WHERE spend_date BETWEEN ? AND ?",
                [start_date, end_date],
            )

            self.conn.executemany(
                """
                INSERT INTO raw_app_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        e.event_id,
                        e.app_id,
                        e.user_id,
                        e.session_id,
                        e.event_name,
                        e.event_ts.replace(tzinfo=None),
                        e.received_ts.replace(tzinfo=None),
                        e.event_ts.date(),
                        e.country_code,
                        e.platform,
                        e.channel,
                        e.campaign_id,
                        e.click_ts.replace(tzinfo=None) if e.click_ts else None,
                    )
                    for e in events
                ],
            )

            self.conn.executemany(
                "INSERT INTO raw_subscriptions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        s.transaction_id,
                        s.original_transaction_id,
                        s.app_id,
                        s.user_id,
                        s.store,
                        s.event_type,
                        s.gross_amount_usd,
                        s.store_fee_pct,
                        s.event_ts.replace(tzinfo=None),
                        s.event_ts.date(),
                    )
                    for s in subscriptions
                ],
            )

            self.conn.executemany(
                "INSERT INTO raw_ad_spend VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        a.spend_date,
                        a.app_id,
                        a.channel,
                        a.campaign_id,
                        a.country_code,
                        a.spend_usd,
                        a.impressions,
                        a.clicks,
                    )
                    for a in ad_spend
                ],
            )
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

        return {
            "raw_events": len(events),
            "raw_subscriptions": len(subscriptions),
            "raw_ad_spend": len(ad_spend),
        }

    def build_warehouse_models(self) -> None:
        """Execute staging, intermediate, and mart SQL transformations."""
        self.conn.execute(
            """
            CREATE OR REPLACE TABLE stg_app_events AS
            SELECT
                event_id,
                app_id,
                user_id,
                session_id,
                event_name,
                event_ts,
                received_ts,
                event_date,
                country_code,
                platform,
                channel,
                campaign_id,
                click_ts,
                DATE_DIFF('second', event_ts, received_ts) AS ingestion_lag_seconds
            FROM raw_app_events
            QUALIFY ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY received_ts ASC) = 1;

            CREATE OR REPLACE TABLE stg_subscriptions AS
            SELECT
                transaction_id,
                original_transaction_id,
                app_id,
                user_id,
                store,
                event_type,
                gross_amount_usd,
                store_fee_pct,
                ROUND(
                    CASE
                        WHEN event_type IN ('converted', 'renewed')
                            THEN gross_amount_usd * (1.0 - store_fee_pct)
                        WHEN event_type = 'refunded'
                            THEN -gross_amount_usd * (1.0 - store_fee_pct)
                        ELSE 0.0
                    END,
                    2
                ) AS net_revenue_usd,
                event_ts,
                event_date
            FROM raw_subscriptions
            QUALIFY ROW_NUMBER() OVER (PARTITION BY transaction_id ORDER BY event_ts ASC) = 1;

            CREATE OR REPLACE TABLE stg_ad_spend AS
            SELECT
                spend_date,
                app_id,
                channel,
                campaign_id,
                country_code,
                ROUND(SUM(spend_usd), 2) AS spend_usd,
                SUM(impressions) AS impressions,
                SUM(clicks) AS clicks
            FROM raw_ad_spend
            GROUP BY 1, 2, 3, 4, 5;

            CREATE OR REPLACE TABLE int_user_attribution AS
            WITH first_install AS (
                SELECT
                    user_id,
                    app_id,
                    MIN(event_ts) AS install_ts,
                    MIN(event_date) AS cohort_date,
                    ARG_MIN(country_code, event_ts) AS country_code,
                    ARG_MIN(platform, event_ts) AS platform,
                    ARG_MIN(channel, event_ts) AS raw_channel,
                    ARG_MIN(campaign_id, event_ts) AS raw_campaign_id,
                    ARG_MIN(click_ts, event_ts) AS click_ts
                FROM stg_app_events
                WHERE event_name = 'app_installed'
                GROUP BY 1, 2
            )
            SELECT
                user_id,
                app_id,
                cohort_date,
                install_ts,
                country_code,
                platform,
                CASE
                    WHEN raw_channel != 'organic'
                     AND click_ts IS NOT NULL
                     AND DATE_DIFF('hour', click_ts, install_ts) BETWEEN 0 AND 168
                    THEN raw_channel
                    ELSE 'organic'
                END AS attributed_channel,
                CASE
                    WHEN raw_channel != 'organic'
                     AND click_ts IS NOT NULL
                     AND DATE_DIFF('hour', click_ts, install_ts) BETWEEN 0 AND 168
                    THEN raw_campaign_id
                    ELSE NULL
                END AS attributed_campaign_id
            FROM first_install;

            CREATE OR REPLACE TABLE int_user_sessions AS
            WITH lagged AS (
                SELECT
                    app_id,
                    user_id,
                    event_id,
                    event_ts,
                    LAG(event_ts) OVER (PARTITION BY app_id, user_id ORDER BY event_ts) AS prev_ts
                FROM stg_app_events
            ),
            session_flags AS (
                SELECT
                    *,
                    CASE
                        WHEN prev_ts IS NULL OR DATE_DIFF('minute', prev_ts, event_ts) > 30 THEN 1
                        ELSE 0
                    END AS is_new_session
                FROM lagged
            )
            SELECT
                app_id,
                user_id,
                event_id,
                event_ts,
                SUM(is_new_session) OVER (
                    PARTITION BY app_id, user_id
                    ORDER BY event_ts
                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                ) AS computed_session_seq
            FROM session_flags;

            CREATE OR REPLACE TABLE fct_cohort_retention AS
            WITH user_activity AS (
                SELECT DISTINCT
                    e.app_id,
                    e.user_id,
                    e.event_date
                FROM stg_app_events e
            ),
            joined AS (
                SELECT
                    u.app_id,
                    u.cohort_date,
                    u.attributed_channel,
                    u.user_id,
                    DATE_DIFF('day', u.cohort_date, a.event_date) AS days_since_install
                FROM int_user_attribution u
                LEFT JOIN user_activity a
                  ON u.app_id = a.app_id
                 AND u.user_id = a.user_id
            )
            SELECT
                app_id,
                cohort_date,
                attributed_channel,
                COUNT(DISTINCT user_id) AS cohort_size,
                COUNT(DISTINCT CASE WHEN days_since_install = 1 THEN user_id END) AS d1_retained_users,
                COUNT(DISTINCT CASE WHEN days_since_install = 7 THEN user_id END) AS d7_retained_users,
                COUNT(DISTINCT CASE WHEN days_since_install = 14 THEN user_id END) AS d14_retained_users,
                COUNT(DISTINCT CASE WHEN days_since_install = 30 THEN user_id END) AS d30_retained_users,
                ROUND(COUNT(DISTINCT CASE WHEN days_since_install = 1 THEN user_id END) * 1.0 / NULLIF(COUNT(DISTINCT user_id), 0), 4) AS d1_retention_rate,
                ROUND(COUNT(DISTINCT CASE WHEN days_since_install = 7 THEN user_id END) * 1.0 / NULLIF(COUNT(DISTINCT user_id), 0), 4) AS d7_retention_rate
            FROM joined
            GROUP BY 1, 2, 3;

            CREATE OR REPLACE TABLE fct_trial_conversion_funnel AS
            WITH user_flags AS (
                SELECT
                    u.app_id,
                    u.cohort_date,
                    u.attributed_channel,
                    u.user_id,
                    1 AS has_install,
                    MAX(CASE WHEN e.event_name = 'onboarding_completed' THEN 1 ELSE 0 END) AS has_onboarding,
                    MAX(CASE WHEN e.event_name = 'paywall_viewed' THEN 1 ELSE 0 END) AS has_paywall,
                    MAX(CASE WHEN e.event_name = 'trial_started' THEN 1 ELSE 0 END) AS has_trial,
                    MAX(CASE WHEN e.event_name = 'subscription_converted' THEN 1 ELSE 0 END) AS has_paid
                FROM int_user_attribution u
                LEFT JOIN stg_app_events e
                  ON u.app_id = e.app_id
                 AND u.user_id = e.user_id
                GROUP BY 1, 2, 3, 4
            )
            SELECT
                app_id,
                cohort_date,
                attributed_channel,
                SUM(has_install) AS installs,
                SUM(CASE WHEN has_onboarding = 1 THEN 1 ELSE 0 END) AS onboarding_completed,
                SUM(CASE WHEN has_onboarding = 1 AND has_paywall = 1 THEN 1 ELSE 0 END) AS paywall_views,
                SUM(CASE WHEN has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1 THEN 1 ELSE 0 END) AS trials_started,
                SUM(CASE WHEN has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1 AND has_paid = 1 THEN 1 ELSE 0 END) AS paid_conversions,
                ROUND(SUM(CASE WHEN has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1 AND has_paid = 1 THEN 1 ELSE 0 END) * 1.0
                      / NULLIF(SUM(CASE WHEN has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1 THEN 1 ELSE 0 END), 0), 4) AS trial_to_paid_rate
            FROM user_flags
            GROUP BY 1, 2, 3;

            CREATE OR REPLACE TABLE fct_growth_unit_economics AS
            WITH spend AS (
                SELECT
                    spend_date AS metric_date,
                    app_id,
                    channel AS attributed_channel,
                    ROUND(SUM(spend_usd), 2) AS ad_spend_usd
                FROM stg_ad_spend
                GROUP BY 1, 2, 3
            ),
            installs AS (
                SELECT
                    cohort_date AS metric_date,
                    app_id,
                    attributed_channel,
                    COUNT(DISTINCT user_id) AS installs
                FROM int_user_attribution
                GROUP BY 1, 2, 3
            ),
            rev AS (
                SELECT
                    s.event_date AS metric_date,
                    s.app_id,
                    COALESCE(u.attributed_channel, 'organic') AS attributed_channel,
                    ROUND(SUM(s.net_revenue_usd), 2) AS net_revenue_usd,
                    COUNT(DISTINCT CASE WHEN s.event_type = 'converted' THEN s.user_id END) AS paid_users
                FROM stg_subscriptions s
                LEFT JOIN int_user_attribution u
                  ON s.app_id = u.app_id
                 AND s.user_id = u.user_id
                GROUP BY 1, 2, 3
            ),
            keys AS (
                SELECT metric_date, app_id, attributed_channel FROM spend
                UNION
                SELECT metric_date, app_id, attributed_channel FROM installs
                UNION
                SELECT metric_date, app_id, attributed_channel FROM rev
            )
            SELECT
                k.metric_date,
                k.app_id,
                k.attributed_channel,
                COALESCE(i.installs, 0) AS installs,
                COALESCE(r.paid_users, 0) AS paid_users,
                COALESCE(sp.ad_spend_usd, 0.0) AS ad_spend_usd,
                COALESCE(r.net_revenue_usd, 0.0) AS net_revenue_usd,
                ROUND(COALESCE(sp.ad_spend_usd, 0.0) / NULLIF(COALESCE(i.installs, 0), 0), 2) AS cpi_usd,
                ROUND(COALESCE(r.net_revenue_usd, 0.0) / NULLIF(COALESCE(i.installs, 0), 0), 2) AS ltv_per_install_usd,
                ROUND(COALESCE(r.net_revenue_usd, 0.0) / NULLIF(COALESCE(sp.ad_spend_usd, 0.0), 0), 4) AS roas
            FROM keys k
            LEFT JOIN spend sp USING (metric_date, app_id, attributed_channel)
            LEFT JOIN installs i USING (metric_date, app_id, attributed_channel)
            LEFT JOIN rev r USING (metric_date, app_id, attributed_channel);
            """
        )

    def run_end_to_end(
        self,
        start_date: date,
        end_date: date,
        num_users: int = 2000,
        seed: int = 42,
    ) -> dict[str, Any]:
        """Extract ads + ingest dirty mobile events -> DuckDB ELT -> quality checks."""
        t0 = time.perf_counter()
        ad_spend = extract_all_channels(start_date, end_date)
        events, subscriptions = generate_synthetic_mobile_data(
            start_date=start_date,
            end_date=end_date,
            num_users=num_users,
            seed=seed,
        )
        load_counts = self.load_partition_idempotent(
            start_date=start_date,
            end_date=end_date,
            events=events,
            subscriptions=subscriptions,
            ad_spend=ad_spend,
        )
        self.build_warehouse_models()
        checks = run_quality_checks(self.conn)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

        summary_row = self.conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM raw_app_events) AS raw_events,
                (SELECT COUNT(*) FROM stg_app_events) AS deduped_events,
                (SELECT COUNT(*) FROM stg_app_events WHERE ingestion_lag_seconds > 3600) AS late_events,
                (SELECT COUNT(*) FROM stg_subscriptions) AS subscriptions,
                (SELECT ROUND(COALESCE(SUM(ad_spend_usd), 0), 2) FROM fct_growth_unit_economics) AS total_spend,
                (SELECT ROUND(COALESCE(SUM(net_revenue_usd), 0), 2) FROM fct_growth_unit_economics) AS total_net_rev,
                (SELECT SUM(installs) FROM fct_trial_conversion_funnel) AS total_installs,
                (SELECT SUM(paid_conversions) FROM fct_trial_conversion_funnel) AS total_paid
            """
        ).fetchone()
        assert summary_row is not None

        return {
            "window": f"{start_date.isoformat()}..{end_date.isoformat()}",
            "elapsed_ms": elapsed_ms,
            "load_counts": load_counts,
            "raw_events": int(summary_row[0]),
            "deduped_events": int(summary_row[1]),
            "duplicates_removed": int(summary_row[0]) - int(summary_row[1]),
            "late_arriving_events": int(summary_row[2]),
            "subscriptions": int(summary_row[3]),
            "total_ad_spend_usd": float(summary_row[4]),
            "total_net_revenue_usd": float(summary_row[5]),
            "total_installs": int(summary_row[6] or 0),
            "total_paid": int(summary_row[7] or 0),
            "quality_checks": [c.model_dump() for c in checks],
            "all_quality_passed": all(c.passed for c in checks),
        }
