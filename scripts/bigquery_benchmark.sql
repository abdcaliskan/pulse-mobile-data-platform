-- BigQuery Sandbox Benchmark Script (100% Free Tier Friendly — No Credit Card Required)
-- Generates 30,000,000 realistic synthetic mobile app events directly inside BigQuery
-- and compares bytes scanned between an unpartitioned heap table and a partitioned +
-- clustered table (`PARTITION BY event_date CLUSTER BY app_id, event_name, country_code`).
--
-- Usage:
--   1. Create dataset `pulse_benchmark` in BigQuery Sandbox.
--   2. Run Step 1 & Step 2 once (~3 GB storage, well within 10 GB Sandbox free tier).
--   3. Run Step 3A and Step 3B with Query Cache DISABLED (`use_query_cache = false`)
--      and compare `Bytes processed` in the BigQuery Job Information tab!

-- STEP 1: Unpartitioned baseline table (30,000,000 rows across 90 days)
CREATE OR REPLACE TABLE `pulse_benchmark.events_unpartitioned` AS
WITH nums AS (
  SELECT n
  FROM UNNEST(GENERATE_ARRAY(1, 30000)) AS a
  CROSS JOIN UNNEST(GENERATE_ARRAY(1, 1000)) AS b
  -- 30,000 * 1,000 = 30,000,000 rows
  WITH OFFSET AS pos
  QUALIFY ROW_NUMBER() OVER () <= 30000000
),
base AS (
  SELECT
    ROW_NUMBER() OVER () AS seq_id
  FROM UNNEST(GENERATE_ARRAY(1, 30000)) AS a
  CROSS JOIN UNNEST(GENERATE_ARRAY(1, 1000)) AS b
)
SELECT
  CONCAT('evt_', CAST(seq_id AS STRING)) AS event_id,
  ['photo_pulse', 'lingua_ai', 'fit_mind'][OFFSET(MOD(seq_id, 3))] AS app_id,
  CONCAT('usr_', CAST(MOD(seq_id, 1200000) AS STRING)) AS user_id,
  ['app_installed', 'onboarding_completed', 'paywall_viewed', 'trial_started', 'ai_generation_completed', 'subscription_converted'][OFFSET(MOD(seq_id, 6))] AS event_name,
  ['US', 'GB', 'DE', 'ES', 'FR', 'TR', 'BR', 'JP', 'CA', 'AU'][OFFSET(MOD(seq_id, 10))] AS country_code,
  ['ios', 'android', 'web'][OFFSET(MOD(seq_id, 3))] AS platform,
  ['meta_ads', 'tiktok_ads', 'google_ads', 'organic'][OFFSET(MOD(seq_id, 4))] AS channel,
  DATE_SUB(CURRENT_DATE('UTC'), INTERVAL MOD(seq_id, 90) DAY) AS event_date,
  TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL MOD(seq_id, 90 * 86400) SECOND) AS event_ts
FROM base;

-- STEP 2: Partitioned + Clustered table (same 30,000,000 rows)
CREATE OR REPLACE TABLE `pulse_benchmark.events_partitioned_clustered`
PARTITION BY event_date
CLUSTER BY app_id, event_name, country_code
OPTIONS (
  require_partition_filter = TRUE
) AS
SELECT
  event_id,
  app_id,
  user_id,
  event_name,
  country_code,
  platform,
  channel,
  event_date,
  event_ts
FROM `pulse_benchmark.events_unpartitioned`;

-- STEP 3A: Typical growth query on UNPARTITIONED table (scans 100% of 90-day table)
SELECT
  country_code,
  COUNT(*) AS paywall_views,
  COUNT(DISTINCT user_id) AS unique_users
FROM `pulse_benchmark.events_unpartitioned`
WHERE event_date BETWEEN DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 6 DAY) AND CURRENT_DATE('UTC')
  AND app_id = 'photo_pulse'
  AND event_name = 'paywall_viewed'
GROUP BY 1
ORDER BY 2 DESC;

-- STEP 3B: Identical growth query on PARTITIONED + CLUSTERED table
-- Prunes 83/90 partitions + skips non-matching cluster blocks inside the 7 target partitions.
SELECT
  country_code,
  COUNT(*) AS paywall_views,
  COUNT(DISTINCT user_id) AS unique_users
FROM `pulse_benchmark.events_partitioned_clustered`
WHERE event_date BETWEEN DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 6 DAY) AND CURRENT_DATE('UTC')
  AND app_id = 'photo_pulse'
  AND event_name = 'paywall_viewed'
GROUP BY 1
ORDER BY 2 DESC;
