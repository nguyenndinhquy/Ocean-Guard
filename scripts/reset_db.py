#!/usr/bin/env python3
"""Reset runtime DuckDB tables while preserving the vessel registry.

Deletes rows from raw_vms, vessel_static, and zone_events, keeps
vessels_registry intact, then runs seed_history.py by default.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import duckdb


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSOR_DIR = PROJECT_ROOT / "processor-py"
DEFAULT_DB = PROJECT_ROOT / "data" / "db" / "ocean_guard.db"
RESET_TABLES = ("raw_vms", "vessel_static", "zone_events")


def _ensure_schema(db_path: Path) -> None:
    """Create/migrate the expected DuckDB schema before deleting rows."""
    if str(PROCESSOR_DIR) not in sys.path:
        sys.path.insert(0, str(PROCESSOR_DIR))
    from storage import DuckDBWriter

    db_path.parent.mkdir(parents=True, exist_ok=True)
    DuckDBWriter(str(db_path))


def _table_count(conn: duckdb.DuckDBPyConnection, table: str) -> int:
    row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    return int(row[0]) if row else 0


def reset_runtime_tables(db_path: Path) -> dict[str, int]:
    """Delete runtime rows and return deleted row counts by table."""
    _ensure_schema(db_path)

    deleted: dict[str, int] = {}
    conn = duckdb.connect(str(db_path))
    try:
        for table in RESET_TABLES:
            before = _table_count(conn, table)
            conn.execute(f"DELETE FROM {table}")
            deleted[table] = before
    finally:
        conn.close()
    return deleted


def run_seed_history(db_path: Path) -> None:
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "seed_history.py"),
        "--db",
        str(db_path),
    ]
    subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reset Ocean Guard DuckDB runtime tables and reseed history."
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB),
        help=f"DuckDB path (default: {DEFAULT_DB})",
    )
    parser.add_argument(
        "--skip-seed",
        action="store_true",
        help="Only clear runtime tables; do not run scripts/seed_history.py.",
    )
    args = parser.parse_args()

    db_path = Path(args.db).expanduser()
    if not db_path.is_absolute():
        db_path = (PROJECT_ROOT / db_path).resolve()

    print(f"Resetting DuckDB runtime tables: {db_path}")
    deleted = reset_runtime_tables(db_path)

    for table, count in deleted.items():
        print(f"  {table:<14} deleted {count:,} rows")
    print("  vessels_registry preserved")

    if args.skip_seed:
        print("Skipping seed_history.py (--skip-seed).")
        return

    print("Running seed_history.py...")
    run_seed_history(db_path)


if __name__ == "__main__":
    main()
