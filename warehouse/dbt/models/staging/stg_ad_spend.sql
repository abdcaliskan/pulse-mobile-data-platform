{{ config(materialized='view') }}

SELECT
  spend_date,
  app_id,
  channel,
  campaign_id,
  UPPER(country_code) AS country_code,
  ROUND(SUM(spend_usd), 2) AS spend_usd,
  SUM(impressions) AS impressions,
  SUM(clicks) AS clicks
FROM {{ source('pulse_raw', 'raw_ad_spend') }}
WHERE spend_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 365 DAY)
GROUP BY 1, 2, 3, 4, 5
