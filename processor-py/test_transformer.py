import sys
import unittest
from pathlib import Path

import h3

sys.path.insert(0, str(Path(__file__).resolve().parent))

from transformer import VmsTransformer


def _rec(**overrides) -> dict:
    base = {
        "msg_type": 1,
        "mmsi": 574000001,
        "timestamp": "2026-01-01T00:00:00Z",
        "lat": 15.0,
        "lon": 108.0,
        "speed": 5.0,
        "course": 90.0,
        "heading": 90,
        "nav_status": 0,
    }
    base.update(overrides)
    return base


class TestVmsTransformerValidation(unittest.TestCase):
    def test_type5_static_message_is_dropped(self):
        transformer = VmsTransformer(restricted_zones=set(), water_cells=set())
        records = [
            _rec(mmsi=111),
            _rec(mmsi=222, msg_type=5),
        ]

        df = transformer.process(records)

        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        self.assertEqual(df["mmsi"][0], 111)

    def test_record_missing_required_field_is_dropped(self):
        transformer = VmsTransformer(restricted_zones=set(), water_cells=set())
        records = [
            _rec(mmsi=111),
            _rec(mmsi=222, lat=None),
        ]

        df = transformer.process(records)

        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        self.assertEqual(df["mmsi"][0], 111)

    def test_out_of_range_lat_is_dropped(self):
        transformer = VmsTransformer(restricted_zones=set(), water_cells=set())
        records = [
            _rec(mmsi=111, lat=15.0),
            _rec(mmsi=222, lat=200.0),
        ]

        df = transformer.process(records)

        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        self.assertEqual(df["mmsi"][0], 111)

    def test_bad_timestamp_is_dropped(self):
        transformer = VmsTransformer(restricted_zones=set(), water_cells=set())
        records = [
            _rec(mmsi=111, timestamp="2026-01-01T00:00:00Z"),
            _rec(mmsi=222, timestamp="not-a-date"),
        ]

        df = transformer.process(records)

        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        self.assertEqual(df["mmsi"][0], 111)

    def test_h3_index_has_resolution_9(self):
        transformer = VmsTransformer(restricted_zones=set(), water_cells=set())
        records = [
            _rec(mmsi=111, lat=15.0, lon=108.0),
            _rec(mmsi=222, lat=10.5, lon=107.3),
        ]

        df = transformer.process(records)

        self.assertIsNotNone(df)
        self.assertIn("h3_index", df.columns)
        for cell in df["h3_index"].to_list():
            self.assertIsNotNone(cell)
            self.assertEqual(
                h3.get_resolution(cell),
                9,
                f"Expected res-9 but got {h3.get_resolution(cell)} for {cell}",
            )


if __name__ == "__main__":
    unittest.main()
