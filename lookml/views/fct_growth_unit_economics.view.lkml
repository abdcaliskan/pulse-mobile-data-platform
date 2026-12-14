view: fct_growth_unit_economics {
  sql_table_name: `pulse_analytics.fct_growth_unit_economics` ;;

  dimension_group: metric {
    type: time
    timeframes: [raw, date, week, month]
    convert_tz: no
    datatype: date
    sql: ${TABLE}.metric_date ;;
  }

  dimension: app_id {
    type: string
    sql: ${TABLE}.app_id ;;
  }

  dimension: attributed_channel {
    type: string
    sql: ${TABLE}.attributed_channel ;;
  }

  measure: total_installs {
    type: sum
    sql: ${TABLE}.installs ;;
    value_format_name: decimal_0
  }

  measure: total_paid_users {
    type: sum
    sql: ${TABLE}.paid_users ;;
    value_format_name: decimal_0
  }

  measure: total_ad_spend_usd {
    type: sum
    sql: ${TABLE}.ad_spend_usd ;;
    value_format_name: usd
  }

  measure: total_net_revenue_usd {
    type: sum
    sql: ${TABLE}.net_revenue_usd ;;
    value_format_name: usd
  }

  measure: cac_usd {
    type: number
    sql: SAFE_DIVIDE(${total_ad_spend_usd}, NULLIF(${total_paid_users}, 0)) ;;
    value_format_name: usd
  }

  measure: cpi_usd {
    type: number
    sql: SAFE_DIVIDE(${total_ad_spend_usd}, NULLIF(${total_installs}, 0)) ;;
    value_format_name: usd
  }

  measure: ltv_per_install_usd {
    type: number
    sql: SAFE_DIVIDE(${total_net_revenue_usd}, NULLIF(${total_installs}, 0)) ;;
    value_format_name: usd
  }

  measure: roas {
    type: number
    sql: SAFE_DIVIDE(${total_net_revenue_usd}, NULLIF(${total_ad_spend_usd}, 0)) ;;
    value_format_name: percent_1
  }

  measure: payback_days_estimate {
    type: number
    sql: SAFE_DIVIDE(30.0, NULLIF(${roas}, 0)) ;;
    value_format_name: decimal_1
  }
}
