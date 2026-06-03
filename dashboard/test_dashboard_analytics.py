import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import duckdb

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import queries


class TestDashboardAnalytics(unittest.TestCase):
    def test_live_bundle_includes_processor_analytics(self):
        """Dashboard latest query keeps processor analytics from raw_vms."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "analytics.db")
            conn = duckdb.connect(db_path)
            conn.execute("""
                CREATE TABLE raw_vms (
                    mmsi UINTEGER,
                    msg_type UTINYINT,
                    timestamp TIMESTAMP,
                    lat DOUBLE,
                    lon DOUBLE,
                    speed FLOAT,
                    course FLOAT,
                    heading USMALLINT,
                    nav_status UTINYINT,
                    h3_index VARCHAR,
                    trip_id VARCHAR,
                    is_violation BOOLEAN,
                    is_outside_zone BOOLEAN,
                    activity_state VARCHAR,
                    activity_label_vi VARCHAR,
                    fishing_score FLOAT,
                    activity_confidence FLOAT,
                    activity_reason VARCHAR,
                    estimated_lat DOUBLE,
                    estimated_lon DOUBLE,
                    location_confidence FLOAT,
                    location_method VARCHAR,
                    position_quality VARCHAR,
                    position_quality_label_vi VARCHAR,
                    location_warning VARCHAR,
                    zone_status VARCHAR,
                    zone_status_label_vi VARCHAR,
                    risk_level VARCHAR,
                    risk_label_vi VARCHAR,
                    risk_reason VARCHAR
                )
            """)
            conn.execute("""
                CREATE TABLE vessels_registry (
                    mmsi UINTEGER,
                    vessel_class VARCHAR,
                    length_m FLOAT,
                    engine_power_kw FLOAT,
                    tonnage_gt FLOAT,
                    active_hours FLOAT,
                    fishing_hours FLOAT
                )
            """)
            conn.execute("""
                INSERT INTO raw_vms VALUES (
                    574111222, 18, TIMESTAMP '2024-03-01 10:00:00',
                    10.0, 106.0, 2.1, 80.0, 80, 0, '87283082bffffff',
                    'trip-1', false, false,
                    'suspected_fishing', 'Nghi khai thác', 0.72, 0.84,
                    'doi huong nhieu', 10.01, 106.01, 0.55, 'predicted',
                    'suspicious_jump', 'Can kiem tra', 'Tin hieu nhay vi tri',
                    'near_restricted', 'Gan vung cam', 'warning', 'Canh bao',
                    'Nghi khai thac gan vung cam'
                )
            """)
            conn.close()

            with patch("config.DB_PATH", db_path):
                bundle = queries.load_live_dashboard_bundle(60)

        self.assertTrue(bundle["ok"])
        self.assertEqual(bundle["fleet"]["fishing"], 1)
        row = bundle["vessels"].iloc[0]
        self.assertEqual(row["activity_state"], "suspected_fishing")
        self.assertEqual(row["risk_level"], "warning")
        self.assertEqual(row["risk_reason"], "Nghi khai thac gan vung cam")
        self.assertEqual(row["location_warning"], "Tin hieu nhay vi tri")


if __name__ == "__main__":
    unittest.main()
