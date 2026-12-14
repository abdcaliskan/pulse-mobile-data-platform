from datetime import date
from pathlib import Path

from pulse_pipelines.warehouse.quality import run_quality_checks
from pulse_pipelines.warehouse.runner import PulseWarehouseRunner


def test_quality_suite_catches_revenue_mismatch(tmp_path: Path) -> None:
    runner = PulseWarehouseRunner(tmp_path / "quality.duckdb")
    try:
        runner.run_end_to_end(
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 5),
            num_users=500,
        )
        # Inject an artificial revenue discrepancy into the mart table.
        runner.conn.execute("UPDATE fct_growth_unit_economics SET net_revenue_usd = net_revenue_usd + 125.0")

        checks = {c.check_name: c for c in run_quality_checks(runner.conn)}
        assert checks["revenue_reconciliation"].passed is False
        assert checks["revenue_reconciliation"].observed_value >= 125.0
    finally:
        runner.close()
