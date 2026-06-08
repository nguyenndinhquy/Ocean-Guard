import os
import sys
import unittest

import polars as pl

sys.path.insert(0, os.path.dirname(__file__))

from transformer import VmsTransformer


def _valid_record(**overrides):
    record = {
        "msg_type": 18,
        "mmsi": 574000001,
        "timestamp": "2026-06-07T10:00:00Z",
        "lat": 10.0,
        "lon": 106.0,
        "speed": 8.0,
        "course": 90.0,
        "heading": 90,
        "nav_status": 0,
    }
    record.update(overrides)
    return record


class TestIngestorValidation(unittest.TestCase):
    def setUp(self):
        self.transformer = VmsTransformer(restricted_zones=set(), water_cells=set())

    def _process_one_valid_and_one_invalid(self, invalid_record):
        df = self.transformer.process([_valid_record(), invalid_record])
        self.assertIsInstance(df, pl.DataFrame)
        self.assertEqual(len(df), 1)
        self.assertEqual(df["mmsi"].to_list(), [574000001])

    def test_missing_required_field_is_dropped(self):
        self._process_one_valid_and_one_invalid(
            _valid_record(mmsi=574000002, lat=None)
        )

    def test_latitude_out_of_range_is_dropped(self):
        self._process_one_valid_and_one_invalid(
            _valid_record(mmsi=574000002, lat=91.0)
        )

    def test_longitude_out_of_range_is_dropped(self):
        self._process_one_valid_and_one_invalid(
            _valid_record(mmsi=574000002, lon=-181.0)
        )

    def test_invalid_msg_type_is_dropped(self):
        self._process_one_valid_and_one_invalid(
            _valid_record(mmsi=574000002, msg_type=5)
        )

    def test_all_invalid_records_return_none(self):
        df = self.transformer.process([
            _valid_record(mmsi=574000002, msg_type=99),
            _valid_record(mmsi=574000003, speed=None),
        ])
        self.assertIsNone(df)


if __name__ == "__main__":
    unittest.main()
