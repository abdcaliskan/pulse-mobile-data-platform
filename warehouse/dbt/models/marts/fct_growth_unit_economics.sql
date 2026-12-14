{{
  config(
    materialized='table',
    partition_by={
      'field': 'metric_date',
      'data_type': 'date',
      'granularity': 'day'
    },
    cluster_by=['app_id', 'attributed_channel'],
    require_partition_filter=true
  )
}}

WITH spend AS (
  SELECT
    spend_date AS metric_date,
    app_id,
    channel AS attributed_channel,
    ROUND(SUM(spend_usd), 2) AS ad_spend_usd
  FROM {{ ref('stg_ad_spend') }}
  GROUP BY 1, 2, 3
),
installs AS (
  SELECT
    cohort_date AS metric_date,
    app_id,
    attributed_channel,
    COUNT(DISTINCT user_id) AS installs
  FROM {{ ref('int_user_attribution') }}
  GROUP BY 1, 2, 3
),
rev AS (
  SELECT
    s.event_date AS metric_date,
    s.app_id,
    COALESCE(u.attributed_channel, 'organic') AS attributed_channel,
    ROUND(SUM(s.net_revenue_usd), 2) AS net_revenue_usd,
    COUNT(DISTINCT IF(s.event_type = 'converted', s.user_id, NULL)) AS paid_users
  FROM {{ ref('stg_subscriptions') }} AS s
  LEFT JOIN {{ ref('int_user_attribution') }} AS u
    ON s.app_id = u.app_id
   AND s.user_id = u.user_id
  GROUP BY 1, 2, 3
),
keys AS (
  SELECT metric_date, app_id, attributed_channel FROM spend
  UNION DISTINCT
  SELECT metric_date, app_id, attributed_channel FROM installs
  UNION DISTINCT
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
  ROUND(SAFE_DIVIDE(COALESCE(sp.ad_spend_usd, 0.0), COALESCE(i.installs, 0)), 2) AS cpi_usd,
  ROUND(SAFE_DIVIDE(COALESCE(r.net_revenue_usd, 0.0), COALESCE(i.installs, 0)), 2) AS ltv_per_install_usd,
  ROUND(SAFE_DIVIDE(COALESCE(r.net_revenue_usd, 0.0), COALESCE(sp.ad_spend_usd, 0.0)), 4) AS roas
FROM keys AS k
LEFT JOIN spend AS sp
  ON k.metric_date = sp.metric_date AND k.app_id = sp.app_id AND k.attributed_channel = sp.attributed_channel
LEFT JOIN installs AS i
  ON k.metric_date = i.metric_date AND k.app_id = i.app_id AND k.attributed_channel = i.attributed_channel
LEFT JOIN rev AS r
  ON k.metric_date = r.metric_date AND k.app_id = r.app_id AND k.attributed_channel = r.attributed_channel
