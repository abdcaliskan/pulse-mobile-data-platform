{{ config(materialized='ephemeral') }}

-- Gap-and-islands sessionization using a 30-minute inactivity boundary.
WITH lagged AS (
  SELECT
    app_id,
    user_id,
    event_id,
    event_ts,
    LAG(event_ts) OVER (PARTITION BY app_id, user_id ORDER BY event_ts) AS prev_ts
  FROM {{ ref('stg_app_events') }}
),
session_flags AS (
  SELECT
    app_id,
    user_id,
    event_id,
    event_ts,
    CASE
      WHEN prev_ts IS NULL OR TIMESTAMP_DIFF(event_ts, prev_ts, MINUTE) > 30 THEN 1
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
FROM session_flags
