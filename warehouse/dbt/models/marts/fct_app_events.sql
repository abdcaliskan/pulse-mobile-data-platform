{{
  config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={
      'field': 'event_date',
      'data_type': 'date',
      'granularity': 'day'
    },
    cluster_by=['app_id', 'event_name', 'country_code'],
    require_partition_filter=true
  )
}}

-- Partition-pruned incremental fact table using a 3-day lookback window
-- so late-arriving offline mobile events are cleanly overwriten per partition.
SELECT
  e.event_id,
  e.app_id,
  e.user_id,
  e.session_id,
  s.computed_session_seq,
  e.event_name,
  e.event_ts,
  e.received_ts,
  e.event_date,
  e.country_code,
  e.platform,
  e.channel,
  e.campaign_id,
  e.ingestion_lag_seconds
FROM {{ ref('stg_app_events') }} AS e
LEFT JOIN {{ ref('int_user_sessions') }} AS s
  ON e.app_id = s.app_id
 AND e.user_id = s.user_id
 AND e.event_id = s.event_id
{% if is_incremental() %}
WHERE e.event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 3 DAY)
{% endif %}
