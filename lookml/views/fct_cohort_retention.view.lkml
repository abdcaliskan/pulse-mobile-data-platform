view: fct_cohort_retention {
  sql_table_name: `pulse_analytics.fct_cohort_retention` ;;

  dimension_group: cohort {
    type: time
    timeframes: [raw, date, week, month]
    convert_tz: no
    datatype: date
    sql: ${TABLE}.cohort_date ;;
  }

  dimension: app_id {
    type: string
    sql: ${TABLE}.app_id ;;
  }

  dimension: attributed_channel {
    type: string
    sql: ${TABLE}.attributed_channel ;;
  }

  measure: total_cohort_size {
    type: sum
    sql: ${TABLE}.cohort_size ;;
  }

  measure: d1_retention {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.d1_retained_users), NULLIF(${total_cohort_size}, 0)) ;;
    value_format_name: percent_1
  }

  measure: d7_retention {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.d7_retained_users), NULLIF(${total_cohort_size}, 0)) ;;
    value_format_name: percent_1
  }

  measure: d14_retention {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.d14_retained_users), NULLIF(${total_cohort_size}, 0)) ;;
    value_format_name: percent_1
  }

  measure: d30_retention {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.d30_retained_users), NULLIF(${total_cohort_size}, 0)) ;;
    value_format_name: percent_1
  }
}
