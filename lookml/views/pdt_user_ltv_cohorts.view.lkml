view: pdt_user_ltv_cohorts {
  derived_table: {
    datagroup_trigger: daily_warehouse_refresh
    partition_keys: ["cohort_month"]
    cluster_keys: ["app_id", "attributed_channel"]
    sql:
      SELECT
        DATE_TRUNC(metric_date, MONTH) AS cohort_month,
        app_id,
        attributed_channel,
        SUM(installs) AS installs,
        SUM(paid_users) AS paid_users,
        ROUND(SUM(ad_spend_usd), 2) AS ad_spend_usd,
        ROUND(SUM(net_revenue_usd), 2) AS net_revenue_usd
      FROM `pulse_analytics.fct_growth_unit_economics`
      WHERE metric_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 180 DAY)
      GROUP BY 1, 2, 3
    ;;
  }

  dimension: cohort_month {
    type: date_month
    sql: ${TABLE}.cohort_month ;;
  }

  dimension: app_id {
    type: string
    sql: ${TABLE}.app_id ;;
  }

  dimension: attributed_channel {
    type: string
    sql: ${TABLE}.attributed_channel ;;
  }

  measure: cohort_roas {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.net_revenue_usd), NULLIF(SUM(${TABLE}.ad_spend_usd), 0)) ;;
    value_format_name: percent_1
  }

  measure: cohort_ltv_per_install {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.net_revenue_usd), NULLIF(SUM(${TABLE}.installs), 0)) ;;
    value_format_name: usd
  }
}
