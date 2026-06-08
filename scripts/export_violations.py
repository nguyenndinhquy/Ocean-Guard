#!/usr/bin/env python3
"""Export is_violation=TRUE rows from raw_vms to CSV.

Usage:
    python scripts/export_violations.py --db PATH --out PATH [--since ISO_TS]

Exit codes:
    0 - success, including zero exported rows
    1 - DB not found, table missing, query error, or output directory missing
    2 - invalid CLI arguments
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "db" / "ocean_guard.db"

COLUMNS = [
    "mmsi",
    "timestamp",
    "lat",
    "lon",
    "risk_level",
    "risk_reason",
    "zone_status",
    "activity_state",
]


def parse_since(value: str) -> datetime:
    """Parse ISO 8601 timestamp or date for argparse."""
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid --since format: '{value}'. "
            "Use ISO 8601, e.g. 2026-06-08T00:00:00"
        ) from exc


def _resolve_path(value: str) -> Path:
    return Path(value).expanduser()


def export_violations(db_path: Path, out_path: Path, since: datetime | None) -> int:
    sql = f"""
        SELECT {", ".join(COLUMNS)}
        FROM raw_vms
        WHERE is_violation = TRUE
    """
    params: list[datetime] = []
    if since is not None:
        sql += " AND timestamp >= ?"
        params.append(since)
    sql += " ORDER BY timestamp DESC"

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        rows = conn.execute(sql, params).fetchall()
    except duckdb.CatalogException:
        print("[ERROR] Table raw_vms not found - run processor first.", file=sys.stderr)
        return 1
    except duckdb.Error as exc:
        print(f"[ERROR] DuckDB query failed: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        writer.writerows(rows)

    since_note = f" (since {since.isoformat()})" if since else ""
    print(f"Exported {len(rows):,} violation rows{since_note} -> {out_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export is_violation=TRUE rows from raw_vms to CSV."
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB),
        help=f"DuckDB path (default: {DEFAULT_DB})",
    )
    parser.add_argument("--out", required=True, help="CSV output path")
    parser.add_argument(
        "--since",
        type=parse_since,
        default=None,
        help="Only export rows with timestamp >= ISO timestamp/date",
    )
    args = parser.parse_args()

    db_path = _resolve_path(args.db)
    out_path = _resolve_path(args.out)

    if not db_path.exists():
        print(f"[ERROR] DB not found: {db_path}", file=sys.stderr)
        return 1
    if not out_path.parent.exists():
        print(
            f"[ERROR] Output directory does not exist: {out_path.parent}",
            file=sys.stderr,
        )
        return 1

    return export_violations(db_path, out_path, args.since)


if __name__ == "__main__":
    raise SystemExit(main())
