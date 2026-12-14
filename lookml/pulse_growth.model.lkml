connection: "pulse_bigquery_prod"

include: "/views/*.view.lkml"

datagroup: daily_warehouse_refresh {
  sql_trigger: SELECT MAX(metric_date) FROM `pulse_analytics.fct_growth_unit_economics` WHERE metric_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY) ;;
  max_cache_age: "24 hours"
  label: "Daily Warehouse Refresh"
}

datagroup: hourly_events_trigger {
  sql_trigger: SELECT TIMESTAMP_TRUNC(MAX(received_ts), HOUR) FROM `pulse_analytics.fct_app_events` WHERE event_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY) ;;
  max_cache_age: "1 hour"
  label: "Hourly Events Trigger"
}

explore: growth_unit_economics {
  from: fct_growth_unit_economics
  label: "Growth Unit Economics (ROAS & LTV)"
  persist_with: daily_warehouse_refresh
  always_filter: {
    filters: [growth_unit_economics.metric_date: "30 days"]
  }
}

explore: cohort_retention {
  from: fct_cohort_retention
  label: "App Cohort Retention (D1 / D7 / D30)"
  persist_with: daily_warehouse_refresh
  always_filter: {
    filters: [cohort_retention.cohort_date: "30 days"]
  }
}

explore: user_ltv_cohorts {
  from: pdt_user_ltv_cohorts
  label: "User LTV & Payback Cohorts (PDT)"
  persist_with: daily_warehouse_refresh
}
