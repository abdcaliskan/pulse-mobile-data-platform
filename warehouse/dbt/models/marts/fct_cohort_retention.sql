{{
  config(
    materialized='table',
    partition_by={
      'field': 'cohort_date',
      'data_type': 'date',
      'granularity': 'day'
    },
    cluster_by=['app_id', 'attributed_channel'],
    require_partition_filter=true
  )
}}

WITH user_activity AS (
  SELECT DISTINCT
    app_id,
    user_id,
    event_date
  FROM {{ ref('fct_app_events') }}
  WHERE event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)
),
joined AS (
  SELECT
    u.app_id,
    u.cohort_date,
    u.attributed_channel,
    u.user_id,
    DATE_DIFF(a.event_date, u.cohort_date, DAY) AS days_since_install
  FROM {{ ref('int_user_attribution') }} AS u
  LEFT JOIN user_activity AS a
    ON u.app_id = a.app_id
   AND u.user_id = a.user_id
)
SELECT
  app_id,
  cohort_date,
  attributed_channel,
  COUNT(DISTINCT user_id) AS cohort_size,
  COUNT(DISTINCT IF(days_since_install = 1, user_id, NULL)) AS d1_retained_users,
  COUNT(DISTINCT IF(days_since_install = 7, user_id, NULL)) AS d7_retained_users,
  COUNT(DISTINCT IF(days_since_install = 14, user_id, NULL)) AS d14_retained_users,
  COUNT(DISTINCT IF(days_since_install = 30, user_id, NULL)) AS d30_retained_users,
  SAFE_DIVIDE(COUNT(DISTINCT IF(days_since_install = 1, user_id, NULL)), COUNT(DISTINCT user_id)) AS d1_retention_rate,
  SAFE_DIVIDE(COUNT(DISTINCT IF(days_since_install = 7, user_id, NULL)), COUNT(DISTINCT user_id)) AS d7_retention_rate
FROM joined
GROUP BY 1, 2, 3
