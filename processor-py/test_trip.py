import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from transformer import VmsTransformer


def _rec(mmsi, ts_str, lat=10.0, lon=106.0, speed=5.0):
    return {
        "msg_type": 1,
        "mmsi": mmsi,
        "timestamp": ts_str,
        "lat": lat,
        "lon": lon,
        "speed": speed,
        "course": 90.0,
        "heading": 90,
        "nav_status": 0,
    }


def _transformer():
    return VmsTransformer(restricted_zones=set(), water_cells=set())


class TestTripAssignment(unittest.TestCase):
    def test_first_record_gets_trip_id_in_mmsi_unix_format(self):
        df = _transformer().process([
            _rec(111000001, "2026-06-08T00:00:00Z")
        ])

        self.assertIsNotNone(df)
        trip_id = df["trip_id"].item()
        self.assertRegex(trip_id, r"^111000001_\d+$")

    def test_records_within_gap_share_trip_id(self):
        df = _transformer().process([
            _rec(111000001, "2026-06-08T00:00:00Z"),
            _rec(111000001, "2026-06-08T01:00:00Z"),
        ])

        self.assertIsNotNone(df)
        trip_ids = df["trip_id"].to_list()
        self.assertEqual(len(set(trip_ids)), 1)

    def test_exact_6h_gap_stays_same_trip(self):
        df = _transformer().process([
            _rec(111000001, "2026-06-08T00:00:00Z"),
            _rec(111000001, "2026-06-08T06:00:00Z"),
        ])

        self.assertIsNotNone(df)
        trip_ids = df["trip_id"].to_list()
        self.assertEqual(len(set(trip_ids)), 1)

    def test_gap_over_6h_creates_new_trip_id(self):
        mmsi = 111000001
        df = _transformer().process([
            _rec(mmsi, "2026-06-08T00:00:00Z"),
            _rec(mmsi, "2026-06-08T06:00:02Z"),
        ])

        self.assertIsNotNone(df)
        trip_ids = df["trip_id"].to_list()
        self.assertEqual(len(set(trip_ids)), 2)
        self.assertTrue(re.match(rf"^{mmsi}_\d+$", trip_ids[1]))

    def test_null_timestamp_record_is_dropped(self):
        df = _transformer().process([
            _rec(111000001, None)
        ])

        self.assertIsNone(df)

    def test_cross_batch_state_preserved(self):
        transformer = _transformer()
        first = transformer.process([
            _rec(111000001, "2026-06-08T00:00:00Z")
        ])
        second = transformer.process([
            _rec(111000001, "2026-06-08T03:00:00Z")
        ])

        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertEqual(first["trip_id"].item(), second["trip_id"].item())


if __name__ == "__main__":
    unittest.main()
