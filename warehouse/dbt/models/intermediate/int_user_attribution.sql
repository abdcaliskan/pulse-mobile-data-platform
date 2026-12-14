{{ config(materialized='ephemeral') }}

WITH first_install AS (
  SELECT
    user_id,
    app_id,
    MIN(event_ts) AS install_ts,
    MIN(event_date) AS cohort_date,
    ARRAY_AGG(country_code ORDER BY event_ts ASC LIMIT 1)[OFFSET(0)] AS country_code,
    ARRAY_AGG(platform ORDER BY event_ts ASC LIMIT 1)[OFFSET(0)] AS platform,
    ARRAY_AGG(channel ORDER BY event_ts ASC LIMIT 1)[OFFSET(0)] AS raw_channel,
    ARRAY_AGG(campaign_id ORDER BY event_ts ASC LIMIT 1)[OFFSET(0)] AS raw_campaign_id,
    ARRAY_AGG(click_ts ORDER BY event_ts ASC LIMIT 1)[OFFSET(0)] AS click_ts
  FROM {{ ref('stg_app_events') }}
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
     AND TIMESTAMP_DIFF(install_ts, click_ts, HOUR) BETWEEN 0 AND 168
    THEN raw_channel
    ELSE 'organic'
  END AS attributed_channel,
  CASE
    WHEN raw_channel != 'organic'
     AND click_ts IS NOT NULL
     AND TIMESTAMP_DIFF(install_ts, click_ts, HOUR) BETWEEN 0 AND 168
    THEN raw_campaign_id
    ELSE NULL
  END AS attributed_campaign_id
FROM first_install
