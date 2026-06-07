import os
import sys
import tempfile
import unittest
from datetime import datetime

import duckdb
import polars as pl

sys.path.insert(0, os.path.dirname(__file__))

from storage import DuckDBWriter


class TestDuckDBWriter(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "storage_test.db")

    def tearDown(self):
        self.tmpdir.cleanup()

    def _connect(self):
        return duckdb.connect(self.db_path)

    def test_init_schema_creates_required_tables(self):
        DuckDBWriter(self.db_path)

        conn = self._connect()
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'main'
                    """
                ).fetchall()
            }
        finally:
            conn.close()

        self.assertTrue(
            {"raw_vms", "vessels_registry", "vessel_static", "zone_events"}
            .issubset(tables)
        )

    def test_init_schema_migrates_raw_vms_without_deleting_existing_rows(self):
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE raw_vms (
                    mmsi UINTEGER NOT NULL,
                    timestamp TIMESTAMP NOT NULL,
                    lat DOUBLE NOT NULL,
                    lon DOUBLE NOT NULL,
                    speed FLOAT,
                    ingest_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                INSERT INTO raw_vms (mmsi, timestamp, lat, lon, speed)
                VALUES (574000001, '2026-06-07 10:00:00', 10.0, 106.0, 8.5)
                """
            )
        finally:
            conn.close()

        DuckDBWriter(self.db_path)

        conn = self._connect()
        try:
            columns = {row[0] for row in conn.execute("DESCRIBE raw_vms").fetchall()}
            row_count = conn.execute("SELECT COUNT(*) FROM raw_vms").fetchone()[0]
            existing_row = conn.execute(
                "SELECT mmsi, lat, lon, speed FROM raw_vms"
            ).fetchone()
        finally:
            conn.close()

        self.assertIn("is_seeded", columns)
        self.assertIn("risk_reason", columns)
        self.assertIn("position_quality", columns)
        self.assertEqual(row_count, 1)
        self.assertEqual(existing_row, (574000001, 10.0, 106.0, 8.5))

    def test_write_batch_inserts_rows_and_ignores_non_schema_columns(self):
        writer = DuckDBWriter(self.db_path)
        df = pl.DataFrame(
            {
                "mmsi": [574000001, 574000002],
                "msg_type": [18, 1],
                "timestamp": [
                    datetime(2026, 6, 7, 10, 0, 0),
                    datetime(2026, 6, 7, 10, 0, 30),
                ],
                "lat": [10.0, 10.1],
                "lon": [106.0, 106.1],
                "speed": [8.5, 3.2],
                "course": [90.0, 45.0],
                "heading": [90, 45],
                "nav_status": [0, 7],
                "h3_index": ["8942db69b5bffff", "8942db69b53ffff"],
                "trip_id": ["574000001_1780826400", "574000002_1780826430"],
                "is_violation": [False, True],
                "is_outside_zone": [False, False],
                "risk_level": ["normal", "critical"],
                "risk_reason": ["clear", "restricted fishing"],
                "extra_field": ["ignored", "ignored"],
            }
        )

        writer.write_batch(df)

        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT mmsi, msg_type, lat, lon, is_violation, risk_level, is_seeded
                FROM raw_vms
                ORDER BY mmsi
                """
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(
            rows,
            [
                (574000001, 18, 10.0, 106.0, False, "normal", False),
                (574000002, 1, 10.1, 106.1, True, "critical", False),
            ],
        )


if __name__ == "__main__":
    unittest.main()
