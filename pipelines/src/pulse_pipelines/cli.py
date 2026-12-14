from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import sys

from pulse_pipelines.warehouse.runner import PulseWarehouseRunner


def format_markdown_report(summary: dict) -> str:
    lines = [
        "# Pulse Mobile Growth Pipeline — Daily KPI & Quality Report",
        "",
        f"- **Window:** `{summary['window']}`",
        f"- **Execution Time:** `{summary['elapsed_ms']} ms`",
        f"- **Raw Events Loaded:** `{summary['raw_events']:,}`",
        f"- **Deduplicated Events:** `{summary['deduped_events']:,}` (`{summary['duplicates_removed']:,}` duplicates stripped)",
        f"- **Late-Arriving Events (>1h lag):** `{summary['late_arriving_events']:,}`",
        f"- **Total Installs / Paid Conversions:** `{summary['total_installs']:,}` / `{summary['total_paid']:,}`",
        f"- **Total Ad Spend (USD):** `${summary['total_ad_spend_usd']:,.2f}`",
        f"- **Total Net IAP Revenue (USD):** `${summary['total_net_revenue_usd']:,.2f}`",
        "",
        "## Data Quality & Reconciliation Checks",
        "",
        "| Check | Status | Observed | Details |",
        "| :--- | :---: | ---: | :--- |",
    ]
    for chk in summary["quality_checks"]:
        badge = "PASS" if chk["passed"] else "FAIL"
        lines.append(
            f"| `{chk['check_name']}` | **{badge}** | `{chk['observed_value']}` | {chk['details']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pulse Mobile Data Platform ELT CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd in ("run", "backfill"):
        p = sub.add_parser(cmd, help=f"{cmd.capitalize()} ELT pipeline for a date window")
        p.add_argument("--start-date", required=True, type=date.fromisoformat)
        p.add_argument("--end-date", required=True, type=date.fromisoformat)
        p.add_argument("--users", type=int, default=5000)
        p.add_argument("--seed", type=int, default=42)
        p.add_argument("--db-path", default="data/pulse.duckdb")
        p.add_argument("--report-path", default=None)

    args = parser.parse_args(argv)
    runner = PulseWarehouseRunner(args.db_path)
    try:
        summary = runner.run_end_to_end(
            start_date=args.start_date,
            end_date=args.end_date,
            num_users=args.users,
            seed=args.seed,
        )
    finally:
        runner.close()

    if args.report_path:
        report_file = Path(args.report_path)
        report_file.parent.mkdir(parents=True, exist_ok=True)
        report_file.write_text(format_markdown_report(summary), encoding="utf-8")

    print(json.dumps(summary, indent=2))
    return 0 if summary["all_quality_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
