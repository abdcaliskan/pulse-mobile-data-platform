{{ config(materialized='view') }}

-- Staging deduplication for at-least-once mobile event streams.
-- Prunes raw partition by 3-day lookback to capture offline late-arriving mobile events.
SELECT
  event_id,
  app_id,
  user_id,
  session_id,
  event_name,
  TIMESTAMP(event_ts) AS event_ts,
  TIMESTAMP(received_ts) AS received_ts,
  DATE(event_ts, 'UTC') AS event_date,
  UPPER(country_code) AS country_code,
  LOWER(platform) AS platform,
  COALESCE(channel, 'organic') AS channel,
  campaign_id,
  TIMESTAMP(click_ts) AS click_ts,
  TIMESTAMP_DIFF(TIMESTAMP(received_ts), TIMESTAMP(event_ts), SECOND) AS ingestion_lag_seconds
FROM {{ source('pulse_raw', 'raw_app_events') }}
WHERE event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)
QUALIFY ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY received_ts ASC) = 1
