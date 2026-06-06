import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

import duckdb
import h3
import polars as pl

sys.path.insert(0, os.path.dirname(__file__))

from behavior import analyze_fishing_behavior
from location import estimate_trusted_location
from storage import DuckDBWriter
from transformer import VmsTransformer


def _point(
    minute: int,
    lat: float,
    lon: float,
    speed: float,
    course: float = 0.0,
    mmsi: int = 574000001,
) -> dict:
    return {
        "msg_type": 18,
        "mmsi": mmsi,
        "timestamp": datetime(2026, 5, 31, 10, 0, 0) + timedelta(minutes=minute),
        "lat": lat,
        "lon": lon,
        "speed": speed,
        "course": course,
        "heading": int(course),
        "nav_status": 0,
        "h3_index": h3.latlng_to_cell(lat, lon, 7),
    }


class TestFishingBehavior(unittest.TestCase):
    def test_looping_low_speed_is_suspected_fishing(self):
        history = [
            _point(0, 10.000, 106.000, 3.0, 0),
            _point(5, 10.010, 106.000, 2.8, 90),
            _point(10, 10.010, 106.010, 3.2, 180),
            _point(15, 10.000, 106.001, 2.9, 270),
        ]
        result = analyze_fishing_behavior(history)
        self.assertEqual(result["activity_state"], "suspected_fishing")
        self.assertGreaterEqual(result["fishing_score"], 0.55)
        self.assertEqual(result["activity_label_vi"], "Nghi khai thác")

    def test_stopped_vessel_is_stopped(self):
        history = [
            _point(0, 10.00000, 106.00000, 0.1, 0),
            _point(5, 10.00002, 106.00001, 0.0, 2),
            _point(10, 10.00001, 106.00002, 0.1, 4),
        ]
        result = analyze_fishing_behavior(history)
        self.assertEqual(result["activity_state"], "stopped")
        self.assertEqual(result["activity_label_vi"], "Dừng/neo")

    def test_sparse_history_is_unknown(self):
        result = analyze_fishing_behavior([_point(0, 10.0, 106.0, 2.0)])
        self.assertEqual(result["activity_state"], "unknown")
        self.assertEqual(result["activity_label_vi"], "Không rõ")


class TestTrustedLocation(unittest.TestCase):
    def test_jump_is_rejected_with_low_confidence(self):
        prev = _point(0, 10.0, 106.0, 8.0, 90)
        current = _point(1, 11.0, 107.0, 8.0, 90)
        result = estimate_trusted_location(current, [prev])
        self.assertEqual(result["position_quality"], "unreliable")
        self.assertEqual(result["location_method"], "rejected_outlier")
        self.assertLess(result["location_confidence"], 0.5)

    def test_normal_point_is_smoothed(self):
        prev = _point(0, 10.0, 106.0, 8.0, 90)
        current = _point(5, 10.001, 106.003, 8.0, 90)
        result = estimate_trusted_location(current, [prev])
        self.assertEqual(result["position_quality"], "good")
        self.assertEqual(result["location_method"], "smoothed")
        self.assertGreater(result["location_confidence"], 0.8)

    def test_invalid_current_position_can_be_predicted(self):
        prev = _point(0, 10.0, 106.0, 8.0, 90)
        current = {
            "timestamp": datetime(2026, 5, 31, 10, 5, 0),
            "lat": None,
            "lon": None,
            "speed": 8.0,
            "course": 90,
        }
        result = estimate_trusted_location(current, [prev])
        self.assertEqual(result["location_method"], "predicted")
        self.assertEqual(result["position_quality"], "unreliable")
        self.assertIsNotNone(result["estimated_lat"])


class TestProcessorIntegration(unittest.TestCase):
    def test_transformer_adds_analytics_columns(self):
        # Restricted zone must use H3_RESOLUTION=9 to match _compute_h3
        restricted = {h3.latlng_to_cell(10.0, 106.0, 9)}
        transformer = VmsTransformer(restricted, set())
        records = [
            {
                "msg_type": 18,
                "mmsi": 574000001,
                "timestamp": "2026-05-31T10:00:00Z",
                "lat": 10.0,
                "lon": 106.0,
                "speed": 3.0,
                "course": 0.0,
                "heading": 0,
                "nav_status": 7,  # AIS "engaged in fishing" → is_fishing=True
            }
        ]
        df = transformer.process(records)
        self.assertIsNotNone(df)
        for col in (
            "activity_state",
            "activity_label_vi",
            "estimated_lat",
            "location_confidence",
            "zone_status",
            "risk_level",
            "risk_reason",
        ):
            self.assertIn(col, df.columns)
        self.assertTrue(df["is_violation"][0])
        self.assertEqual(df["risk_level"][0], "critical")

    def test_is_violation_requires_fishing_activity(self):
        """Non-fishing vessel in restricted zone must NOT be flagged as violation."""
        restricted = {h3.latlng_to_cell(10.0, 106.0, 9)}
        transformer = VmsTransformer(restricted, set())
        records = [
            {
                "msg_type": 18,
                "mmsi": 574000002,
                "timestamp": "2026-05-31T10:00:00Z",
                "lat": 10.0,
                "lon": 106.0,
                "speed": 12.0,
                "course": 90.0,
                "heading": 90,
                "nav_status": 0,  # under way using engine, not fishing
            }
        ]
        df = transformer.process(records)
        self.assertIsNotNone(df)
        self.assertFalse(df["is_violation"][0])

    def test_fishing_vessel_outside_restricted_zone_is_not_violation(self):
        """nav_status=7 (fishing) but h3 NOT in restricted zone → is_violation must be False."""
        restricted = {h3.latlng_to_cell(20.0, 115.0, 9)}  # far from vessel position
        transformer = VmsTransformer(restricted, set())
        records = [
            {
                "msg_type": 18,
                "mmsi": 574000011,
                "timestamp": "2026-05-31T10:00:00Z",
                "lat": 10.0,
                "lon": 106.0,
                "speed": 3.0,
                "course": 0.0,
                "heading": 0,
                "nav_status": 7,  # actively fishing
            }
        ]
        df = transformer.process(records)
        self.assertIsNotNone(df)
        self.assertFalse(df["is_violation"][0])

    def test_suspected_fishing_behavior_triggers_violation_in_restricted_zone(self):
        """Vessel with suspected_fishing behavior (nav_status=0) in restricted zone
        must be flagged as is_violation once the behavior threshold is reached."""
        loop_coords = [
            (10.000, 106.000, 3.0, 0.0),
            (10.010, 106.000, 2.8, 90.0),
            (10.010, 106.010, 3.2, 180.0),
            (10.000, 106.001, 2.9, 270.0),
        ]
        # Include all H3 cells visited so every record is in restricted zone
        restricted = {h3.latlng_to_cell(lat, lon, 9) for lat, lon, *_ in loop_coords}
        transformer = VmsTransformer(restricted, set())

        base_ts = datetime(2026, 5, 31, 10, 0, 0)
        records = [
            {
                "msg_type": 18,
                "mmsi": 574000012,
                "timestamp": (base_ts + timedelta(minutes=i * 5)).isoformat() + "Z",
                "lat": lat,
                "lon": lon,
                "speed": speed,
                "course": course,
                "heading": int(course),
                "nav_status": 0,  # NOT nav_status=7; relies purely on behavior
            }
            for i, (lat, lon, speed, course) in enumerate(loop_coords)
        ]
        df = transformer.process(records)
        self.assertIsNotNone(df)
        violations = df["is_violation"].to_list()
        # 4th record accumulates enough history to reach suspected_fishing threshold
        self.assertTrue(
            any(violations),
            f"Expected suspected_fishing violation in restricted zone, got {violations}",
        )

    def test_storage_schema_includes_analytics_columns(self):
        fd, db_path = tempfile.mkstemp(suffix=".duckdb")
        os.close(fd)
        os.remove(db_path)
        try:
            DuckDBWriter(db_path)
            conn = duckdb.connect(db_path)
            cols = {row[0] for row in conn.execute("DESCRIBE raw_vms").fetchall()}
            conn.close()
            self.assertIn("activity_state", cols)
            self.assertIn("estimated_lat", cols)
            self.assertIn("risk_level", cols)
            self.assertIn("position_quality_label_vi", cols)
        finally:
            if os.path.exists(db_path):
                os.remove(db_path)

    def test_storage_writes_analytics_columns(self):
        fd, db_path = tempfile.mkstemp(suffix=".duckdb")
        os.close(fd)
        os.remove(db_path)
        try:
            writer = DuckDBWriter(db_path)
            writer.write_batch(pl.DataFrame([{
                "mmsi": 574000001,
                "msg_type": 18,
                "timestamp": datetime(2026, 5, 31, 10, 0, 0),
                "lat": 10.0,
                "lon": 106.0,
                "speed": 3.0,
                "h3_index": h3.latlng_to_cell(10.0, 106.0, 7),
                "trip_id": "574000001_1780221600",
                "is_violation": False,
                "is_outside_zone": False,
                "activity_state": "suspected_fishing",
                "activity_label_vi": "Nghi khai thác",
                "fishing_score": 0.7,
                "activity_confidence": 0.8,
                "estimated_lat": 10.0,
                "estimated_lon": 106.0,
                "location_confidence": 0.85,
                "location_method": "smoothed",
                "position_quality": "good",
                "position_quality_label_vi": "Tốt",
                "zone_status": "safe",
                "zone_status_label_vi": "Bình thường",
                "risk_level": "normal",
                "risk_label_vi": "Bình thường",
                "risk_reason": "Không có tín hiệu rủi ro vùng biển",
            }]))
            conn = duckdb.connect(db_path)
            row = conn.execute(
                "SELECT activity_state, risk_level FROM raw_vms"
            ).fetchone()
            conn.close()
            self.assertEqual(row, ("suspected_fishing", "normal"))
        finally:
            if os.path.exists(db_path):
                os.remove(db_path)


if __name__ == "__main__":
    unittest.main()
