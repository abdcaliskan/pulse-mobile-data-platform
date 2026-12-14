from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.bq_cost_guard import check_sql_text, main


def test_rejects_select_star_and_unpruned_merge() -> None:
    bad_sql = """
    MERGE INTO analytics.fct_app_events AS t
    USING (SELECT * FROM raw.events) AS s
    ON t.event_id = s.event_id
    WHEN NOT MATCHED THEN INSERT ROW
    """
    rules = {v.rule for v in check_sql_text(bad_sql, "warehouse/dbt/models/staging/bad.sql")}
    assert "no_select_star" in rules
    assert "unpruned_merge" in rules


def test_rejects_mart_missing_partition_config() -> None:
    bad_mart = "SELECT app_id, COUNT(*) AS cnt FROM stg_events GROUP BY 1"
    rules = {v.rule for v in check_sql_text(bad_mart, "warehouse/dbt/models/marts/fct_bad.sql")}
    assert "mart_missing_partition_by" in rules
    assert "mart_missing_partition_filter_req" in rules


def test_repo_dbt_models_pass_static_guard() -> None:
    dbt_models_dir = Path(__file__).resolve().parents[2] / "warehouse" / "dbt" / "models"
    assert main([str(dbt_models_dir)]) == 0
