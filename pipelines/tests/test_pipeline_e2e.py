from datetime import date
from pathlib import Path

from pulse_pipelines.warehouse.runner import PulseWarehouseRunner


def test_end_to_end_elt_and_backfill_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "test_pulse.duckdb"
    runner = PulseWarehouseRunner(db_file)
    try:
        first = runner.run_end_to_end(
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 10),
            num_users=1500,
            seed=99,
        )
        assert first["all_quality_passed"] is True
        assert first["duplicates_removed"] > 0
        assert first["late_arriving_events"] > 0
        assert first["total_installs"] == 1500
        assert first["total_ad_spend_usd"] > 0
        assert first["total_net_revenue_usd"] > 0

        # Re-running the exact same window (simulating an Airflow backfill) must
        # produce identical counts and revenue down to the cent.
        second = runner.run_end_to_end(
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 10),
            num_users=1500,
            seed=99,
        )
        assert second["raw_events"] == first["raw_events"]
        assert second["deduped_events"] == first["deduped_events"]
        assert second["total_ad_spend_usd"] == first["total_ad_spend_usd"]
        assert second["total_net_revenue_usd"] == first["total_net_revenue_usd"]
        assert second["all_quality_passed"] is True
    finally:
        runner.close()
