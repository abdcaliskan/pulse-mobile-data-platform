{{ config(materialized='view') }}

SELECT
  transaction_id,
  original_transaction_id,
  app_id,
  user_id,
  store,
  event_type,
  CAST(gross_amount_usd AS NUMERIC) AS gross_amount_usd,
  CAST(store_fee_pct AS NUMERIC) AS store_fee_pct,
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
  TIMESTAMP(event_ts) AS event_ts,
  DATE(event_ts, 'UTC') AS event_date
FROM {{ source('pulse_raw', 'raw_subscriptions') }}
WHERE event_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 365 DAY)
QUALIFY ROW_NUMBER() OVER (PARTITION BY transaction_id ORDER BY event_ts ASC) = 1
