"""
Kiểm tra nhanh nội dung DuckDB — in row counts và thống kê cơ bản.

Dùng:
    python scripts/verify_duckdb.py
    python scripts/verify_duckdb.py --db data/db/ocean_guard.db
"""

import argparse
import sys
from pathlib import Path

import duckdb


from _paths import DEFAULT_DB


def check_table(conn: duckdb.DuckDBPyConnection, table: str) -> int | None:
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        return row[0] if row else 0
    except duckdb.CatalogException:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify DuckDB contents")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to DuckDB file")
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"[ERROR] DB not found: {db_path}")
        sys.exit(1)

    with duckdb.connect(str(db_path), read_only=True) as conn:
        print(f"\nDuckDB: {db_path}")
        print("=" * 50)

        tables = ["raw_vms", "vessels_registry", "vessel_static", "zone_events"]
        for table in tables:
            count = check_table(conn, table)
            if count is None:
                print(f"  {table:<20} [table not found]")
            else:
                print(f"  {table:<20} {count:>10,} rows")

        print()

        raw_count = check_table(conn, "raw_vms")
        if raw_count:
            row = conn.execute("""
                SELECT
                    COUNT(*) FILTER (WHERE is_violation)        AS violations,
                    COUNT(*) FILTER (WHERE is_outside_zone)     AS outside_zone,
                    COUNT(DISTINCT mmsi)                        AS distinct_vessels,
                    MIN(timestamp)                              AS earliest,
                    MAX(timestamp)                              AS latest
                FROM raw_vms
            """).fetchone()

            if row:
                violations, outside_zone, vessels, earliest, latest = row
                print(f"  Violations (is_violation=true):   {violations:>10,}")
                print(f"  Outside zone (is_outside_zone):   {outside_zone:>10,}")
                print(f"  Distinct vessels (MMSI):          {vessels:>10,}")
                print(f"  Timestamp range:  {earliest}  to  {latest}")

    print()


if __name__ == "__main__":
    main()
