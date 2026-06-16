#!/usr/bin/env python3
"""Snapshot tests for dashboard DuckDB query functions.

Creates a temporary DuckDB file, imports dashboard/queries.py directly, and
asserts result shape/dtypes without running Streamlit.
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSOR_DIR = PROJECT_ROOT / "processor-py"
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"


def _load_storage_writer():
    sys.path.insert(0, str(PROCESSOR_DIR))
    try:
        from storage import DuckDBWriter

        return DuckDBWriter
    finally:
        try:
            sys.path.remove(str(PROCESSOR_DIR))
        except ValueError:
            pass


def _load_dashboard_queries(db_path: str):
    for module_name in ("queries", "config"):
        sys.modules.pop(module_name, None)
    sys.path.insert(0, str(DASHBOARD_DIR))
    try:
        queries = importlib.import_module("queries")
        queries.config.DB_PATH = db_path
        queries._MAX_RETRIES = 1
        return queries
    finally:
        try:
            sys.path.remove(str(DASHBOARD_DIR))
        except ValueError:
            pass


class TestDashboardQueries(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".duckdb")
        os.close(fd)
        os.remove(self.db_path)

        DuckDBWriter = _load_storage_writer()
        DuckDBWriter(self.db_path)
        self._seed_db()
        self.queries = _load_dashboard_queries(self.db_path)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        for module_name in ("queries", "config", "storage"):
            sys.modules.pop(module_name, None)

    def _seed_db(self):
        conn = duckdb.connect(self.db_path)
        try:
            conn.execute("""
                INSERT INTO vessels_registry (
                    mmsi, vessel_class, length_m, engine_power_kw,
                    tonnage_gt, active_hours, fishing_hours
                )
                VALUES
                    (574000001, 'trawler', 24.5, 220.0, 80.0, 100.0, 40.0),
                    (574000002, 'purse_seine', 30.0, 300.0, 120.0, 90.0, 10.0),
                    (574000003, 'cargo', 50.0, 800.0, 500.0, 60.0, 0.0)
            """)
            conn.execute("""
                INSERT INTO raw_vms (
                    mmsi, msg_type, timestamp, lat, lon, speed, course, heading,
                    nav_status, h3_index, trip_id, is_violation, is_outside_zone,
                    activity_state, activity_label_vi, fishing_score,
                    activity_confidence, activity_reason, estimated_lat,
                    estimated_lon, location_confidence, location_method,
                    position_quality, position_quality_label_vi, location_warning,
                    zone_status, zone_status_label_vi, risk_level, risk_label_vi,
                    risk_reason
                )
                VALUES
                    (574000001, 18, TIMESTAMP '2026-06-07 10:00:00',
                     10.0, 106.0, 3.0, 90.0, 90, 7, 'cell-a', 'trip-a',
                     TRUE, FALSE, 'suspected_fishing', 'Nghi khai thác',
                     0.8, 0.9, 'nav_status=7', 10.0, 106.0, 0.9,
                     'smoothed', 'good', 'Tốt', '', 'restricted',
                     'Trong vùng cấm', 'critical', 'Khẩn cấp',
                     'Nghi khai thác trong vùng cấm'),
                    (574000002, 18, TIMESTAMP '2026-06-07 09:59:00',
                     11.0, 107.0, 9.0, 180.0, 180, 0, 'cell-b', 'trip-b',
                     FALSE, TRUE, 'moving', 'Đang di chuyển',
                     0.1, 0.8, 'speed high', 11.0, 107.0, 0.8,
                     'raw', 'good', 'Tốt', '', 'outside_monitoring',
                     'Ngoài vùng giám sát', 'warning', 'Cảnh báo',
                     'Tàu ngoài vùng nước đang giám sát'),
                    (574000003, 18, TIMESTAMP '2026-06-07 09:40:00',
                     12.0, 108.0, 0.1, 0.0, 0, 1, 'cell-c', 'trip-c',
                     FALSE, FALSE, 'stopped', 'Dừng/neo',
                     0.0, 0.7, 'stopped', 12.0, 108.0, 0.7,
                     'raw', 'good', 'Tốt', '', 'safe',
                     'Bình thường', 'normal', 'Bình thường',
                     'Không có tín hiệu rủi ro vùng biển')
            """)
            conn.execute("""
                INSERT INTO zone_events (mmsi, timestamp, lat, lon, event, zone_type)
                VALUES (
                    574000001, TIMESTAMP '2026-06-07 09:59:30',
                    10.0, 106.0, 'entered', 'restricted'
                )
            """)
        finally:
            conn.close()

    def _assert_columns(self, df: pd.DataFrame, expected: set[str]):
        self.assertIsInstance(df, pd.DataFrame)
        self.assertTrue(expected.issubset(set(df.columns)), df.columns)

    def test_live_dashboard_bundle_shape_and_dtypes(self):
        bundle = self.queries.load_live_dashboard_bundle(time_window_minutes=30)
        self.assertTrue(bundle["ok"])
        self.assertEqual(bundle["fleet"]["total"], 3)
        self._assert_columns(
            bundle["vessels"],
            {"mmsi", "lat", "lon", "speed", "timestamp", "is_fishing"},
        )
        self.assertTrue(pd.api.types.is_integer_dtype(bundle["vessels"]["mmsi"]))
        self.assertTrue(pd.api.types.is_float_dtype(bundle["vessels"]["lat"]))

    def test_alert_queries_shape_and_dtypes(self):
        # load_active_violations / load_outside_zone_vessels đã gộp vào
        # load_recent_alerts (alert_type) — chỉ còn recent + history.
        recent = self.queries.load_recent_alerts(limit=5)
        history = self.queries.load_violation_history(limit=10)

        self._assert_columns(recent, {"mmsi", "lat", "lon", "speed", "trip_id", "timestamp", "alert_type"})
        self._assert_columns(history, {"mmsi", "lat", "lon", "speed", "trip_id", "timestamp", "alert_type"})
        self.assertEqual(set(recent["alert_type"]), {"violation", "outside_zone"})

    def test_zone_trip_status_and_queries_shape(self):
        # load_db_status / load_live_range_summary đã gộp vào
        # load_live_dashboard_bundle (key "db"); timeline/zone_event_history đã gỡ.
        bundle = self.queries.load_live_dashboard_bundle(time_window_minutes=30)
        self.assertTrue(bundle["db"]["ok"])
        self.assertEqual(bundle["db"]["record_count"], 3)

        zone_live = self.queries.load_live_zone_events(limit=5, minutes=10)
        self._assert_columns(zone_live, {"mmsi", "timestamp", "lat", "lon", "event", "zone_type"})

        trip = self.queries.load_vessel_trip(574000001)
        self.assertEqual(trip["trip_id"], "trip-a")
        self.assertEqual(trip["violations"], 1)

        trail = self.queries.load_vessel_trail(574000001)
        self._assert_columns(trail, {"lat", "lon", "speed", "heading", "timestamp", "trip_id"})


if __name__ == "__main__":
    unittest.main()
