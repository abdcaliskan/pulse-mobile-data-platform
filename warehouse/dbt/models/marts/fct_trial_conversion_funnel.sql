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

WITH user_flags AS (
  SELECT
    u.app_id,
    u.cohort_date,
    u.attributed_channel,
    u.user_id,
    1 AS has_install,
    MAX(IF(e.event_name = 'onboarding_completed', 1, 0)) AS has_onboarding,
    MAX(IF(e.event_name = 'paywall_viewed', 1, 0)) AS has_paywall,
    MAX(IF(e.event_name = 'trial_started', 1, 0)) AS has_trial,
    MAX(IF(e.event_name = 'subscription_converted', 1, 0)) AS has_paid
  FROM {{ ref('int_user_attribution') }} AS u
  LEFT JOIN {{ ref('fct_app_events') }} AS e
    ON u.app_id = e.app_id
   AND u.user_id = e.user_id
   AND e.event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)
  GROUP BY 1, 2, 3, 4
)
SELECT
  app_id,
  cohort_date,
  attributed_channel,
  SUM(has_install) AS installs,
  SUM(IF(has_onboarding = 1, 1, 0)) AS onboarding_completed,
  SUM(IF(has_onboarding = 1 AND has_paywall = 1, 1, 0)) AS paywall_views,
  SUM(IF(has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1, 1, 0)) AS trials_started,
  SUM(IF(has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1 AND has_paid = 1, 1, 0)) AS paid_conversions,
  SAFE_DIVIDE(
    SUM(IF(has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1 AND has_paid = 1, 1, 0)),
    SUM(IF(has_onboarding = 1 AND has_paywall = 1 AND has_trial = 1, 1, 0))
  ) AS trial_to_paid_rate
FROM user_flags
GROUP BY 1, 2, 3
