"""
SQL & BigQuery Cost Guard CLI.

Runs in two modes:
1. Static CI Guard (default, offline): Scans dbt SQL files for high-cost anti-patterns:
   - `SELECT *` projections
   - `MERGE` statements lacking explicit partition pruning
   - Mart models (`models/marts/*.sql`) missing `partition_by` or `require_partition_filter`
2. Live BigQuery Dry-Run Guard (`--dry-run --project <gcp-project>`): Uses BigQuery
   `QueryJobConfig(dry_run=True)` to estimate exact bytes scanned & USD cost ($6.25/TB)
   and fails if a query exceeds `--max-gb`.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import sys

COST_PER_TB_USD = 6.25
BYTES_PER_GB = 1024**3
BYTES_PER_TB = 1024**4

SELECT_STAR_RE = re.compile(r"\bSELECT\s+\*", re.IGNORECASE)
MERGE_RE = re.compile(r"\bMERGE\s+INTO\b", re.IGNORECASE)
PARTITION_FILTER_RE = re.compile(
    r"\b(event_date|metric_date|cohort_date|spend_date|_PARTITIONDATE)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GuardViolation:
    file_path: str
    rule: str
    message: str


def strip_sql_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", "", no_block)


def check_sql_text(sql: str, file_path: str) -> list[GuardViolation]:
    """Validate a single SQL/dbt file against Pulse BigQuery cost rules."""
    violations: list[GuardViolation] = []
    cleaned = strip_sql_comments(sql)
    normalized_path = file_path.replace("\\", "/")

    if SELECT_STAR_RE.search(cleaned):
        violations.append(
            GuardViolation(
                file_path=file_path,
                rule="no_select_star",
                message="Avoid SELECT *; project explicit columns for BigQuery columnar cost control.",
            )
        )

    if MERGE_RE.search(cleaned) and not PARTITION_FILTER_RE.search(cleaned):
        violations.append(
            GuardViolation(
                file_path=file_path,
                rule="unpruned_merge",
                message="MERGE statement must include an explicit partition date filter to avoid full-table scans.",
            )
        )

    if "/marts/" in normalized_path:
        if "partition_by" not in cleaned:
            violations.append(
                GuardViolation(
                    file_path=file_path,
                    rule="mart_missing_partition_by",
                    message="Mart model must configure `partition_by` in dbt config().",
                )
            )
        if "require_partition_filter=true" not in cleaned.replace(" ", "").lower():
            violations.append(
                GuardViolation(
                    file_path=file_path,
                    rule="mart_missing_partition_filter_req",
                    message="Mart model must set `require_partition_filter=true` in dbt config().",
                )
            )

    return violations


def scan_directory(target_dir: Path) -> list[GuardViolation]:
    violations: list[GuardViolation] = []
    for sql_file in sorted(target_dir.rglob("*.sql")):
        text = sql_file.read_text(encoding="utf-8")
        violations.extend(check_sql_text(text, str(sql_file)))
    return violations


def run_bigquery_dry_run(sql_files: list[Path], project_id: str, max_gb: float) -> int:
    try:
        from google.cloud import bigquery  # type: ignore[import-not-found]
    except ImportError:
        print("google-cloud-bigquery is not installed; install it to use --dry-run.", file=sys.stderr)
        return 2

    client = bigquery.Client(project=project_id)
    exit_code = 0
    for sql_file in sql_files:
        sql = sql_file.read_text(encoding="utf-8")
        job_config = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
        job = client.query(sql, job_config=job_config)
        bytes_processed = job.total_bytes_processed or 0
        gb = bytes_processed / BYTES_PER_GB
        est_usd = (bytes_processed / BYTES_PER_TB) * COST_PER_TB_USD
        status = "OK"
        if gb > max_gb:
            status = "FAIL"
            exit_code = 1
        print(f"[{status}] {sql_file}: {gb:.4f} GB scanned (~${est_usd:.5f})")
    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pulse SQL & BigQuery Cost Guard")
    parser.add_argument("path", help="SQL file or directory to inspect")
    parser.add_argument("--dry-run", action="store_true", help="Run live BigQuery dry_run byte estimation")
    parser.add_argument("--project", default=None, help="GCP Project ID for --dry-run")
    parser.add_argument("--max-gb", type=float, default=5.0, help="Max allowed GB per query in --dry-run")
    args = parser.parse_args(argv)

    target = Path(args.path)
    if not target.exists():
        print(f"Path not found: {target}", file=sys.stderr)
        return 2

    files = [target] if target.is_file() else sorted(target.rglob("*.sql"))
    violations: list[GuardViolation] = []
    for f in files:
        violations.extend(check_sql_text(f.read_text(encoding="utf-8"), str(f)))

    if violations:
        for v in violations:
            print(f"[VIOLATION] {v.file_path} ({v.rule}): {v.message}", file=sys.stderr)
        return 1

    print(f"[PASS] Static SQL cost guard passed for {len(files)} file(s).")

    if args.dry_run:
        if not args.project:
            print("--project is required when --dry-run is set", file=sys.stderr)
            return 2
        return run_bigquery_dry_run(files, args.project, args.max_gb)

    return 0


if __name__ == "__main__":
    sys.exit(main())
