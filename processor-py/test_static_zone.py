import os
import sys
import tempfile
import unittest
from datetime import datetime

import duckdb

sys.path.insert(0, os.path.dirname(__file__))

from storage import DuckDBWriter
from transformer import VmsTransformer


class TestProcessStatic(unittest.TestCase):
    def setUp(self):
        self.transformer = VmsTransformer(restricted_zones=set(), water_cells=set())

    def test_type5_full_profile(self):
        records = [{
            "msg_type": 5,
            "mmsi": 574000001,
            "timestamp": "2026-06-07T10:00:00Z",
            "vessel_name": "TEST BOAT",
            "call_sign": "VN1234",
            "ship_type": 30,
            "imo": 9123456,
            "destination": "HAI PHONG",
            "draught": 3.5,
        }]
        out = self.transformer.process_static(records)
        self.assertIsNotNone(out)
        self.assertEqual(len(out), 1)
        rec = out[0]
        self.assertEqual(rec["mmsi"], 574000001)
        self.assertEqual(rec["vessel_name"], "TEST BOAT")
        self.assertEqual(rec["call_sign"], "VN1234")
        self.assertEqual(rec["ship_type"], 30)
        self.assertEqual(rec["imo"], 9123456)
        self.assertEqual(rec["destination"], "HAI PHONG")
        self.assertEqual(rec["draught"], 3.5)
        self.assertEqual(rec["source_msg_type"], 5)

    def test_type24_part0_vessel_name_only(self):
        records = [{
            "msg_type": 24,
            "mmsi": 574000002,
            "timestamp": "2026-06-07T10:00:00Z",
            "part": 0,
            "vessel_name": "PART ZERO",
        }]
        out = self.transformer.process_static(records)
        self.assertEqual(len(out), 1)
        rec = out[0]
        self.assertEqual(rec["vessel_name"], "PART ZERO")
        self.assertIsNone(rec["call_sign"])
        self.assertIsNone(rec["ship_type"])

    def test_type24_part1_ship_type_and_call_sign(self):
        records = [{
            "msg_type": 24,
            "mmsi": 574000003,
            "timestamp": "2026-06-07T10:00:00Z",
            "part": 1,
            "ship_type": 52,
            "call_sign": "VN9999",
        }]
        out = self.transformer.process_static(records)
        self.assertEqual(len(out), 1)
        rec = out[0]
        self.assertEqual(rec["ship_type"], 52)
        self.assertEqual(rec["call_sign"], "VN9999")
        self.assertIsNone(rec["vessel_name"])

    def test_type24_unknown_part_skipped(self):
        records = [{
            "msg_type": 24,
            "mmsi": 574000004,
            "timestamp": "2026-06-07T10:00:00Z",
            "part": 2,
            "vessel_name": "SKIP ME",
        }]
        self.assertIsNone(self.transformer.process_static(records))

    def test_missing_mmsi_or_timestamp_skipped(self):
        records = [{"msg_type": 5, "timestamp": "2026-06-07T10:00:00Z"}]
        self.assertIsNone(self.transformer.process_static(records))

    def test_position_messages_return_none(self):
        records = [{
            "msg_type": 1,
            "mmsi": 574000005,
            "timestamp": "2026-06-07T10:00:00Z",
            "lat": 10.0,
            "lon": 106.0,
            "speed": 5.0,
        }]
        self.assertIsNone(self.transformer.process_static(records))


class TestProcessZoneEvents(unittest.TestCase):
    def setUp(self):
        self.transformer = VmsTransformer(restricted_zones=set(), water_cells=set())

    def test_valid_type99_record(self):
        records = [{
            "msg_type": 99,
            "mmsi": 574000001,
            "timestamp": "2026-06-07T10:00:00Z",
            "lat": 10.0,
            "lon": 106.0,
            "event": "enter",
            "zone_type": "eez",
        }]
        out = self.transformer.process_zone_events(records)
        self.assertEqual(len(out), 1)
        rec = out[0]
        self.assertEqual(rec["mmsi"], 574000001)
        self.assertEqual(rec["event"], "enter")
        self.assertEqual(rec["zone_type"], "eez")
        self.assertIsInstance(rec["timestamp"], datetime)

    def test_missing_required_field_skipped(self):
        records = [{
            "msg_type": 99,
            "mmsi": 574000001,
            "timestamp": "2026-06-07T10:00:00Z",
            "lat": 10.0,
            "lon": 106.0,
            "event": "enter",
        }]
        self.assertIsNone(self.transformer.process_zone_events(records))

    def test_bad_timestamp_skipped(self):
        records = [{
            "msg_type": 99,
            "mmsi": 574000001,
            "timestamp": "not-a-date",
            "lat": 10.0,
            "lon": 106.0,
            "event": "exit",
            "zone_type": "territorial",
        }]
        self.assertIsNone(self.transformer.process_zone_events(records))


class TestWriteStaticBatch(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "static_test.db")
        self.writer = DuckDBWriter(self.db_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_coalesce_merge_preserves_vessel_name(self):
        ts5 = datetime(2026, 6, 7, 10, 0, 0)
        ts24 = datetime(2026, 6, 7, 11, 0, 0)
        self.writer.write_static_batch([{
            "mmsi": 574000001,
            "last_static_time": ts5,
            "vessel_name": "KEEP NAME",
            "call_sign": None,
            "ship_type": None,
            "imo": 123,
            "destination": "PORT A",
            "draught": 2.0,
            "source_msg_type": 5,
        }])
        self.writer.write_static_batch([{
            "mmsi": 574000001,
            "last_static_time": ts24,
            "vessel_name": None,
            "call_sign": "VNUPD",
            "ship_type": 30,
            "imo": None,
            "destination": None,
            "draught": None,
            "source_msg_type": 24,
        }])

        conn = duckdb.connect(self.db_path)
        try:
            row = conn.execute(
                """
                SELECT vessel_name, call_sign, ship_type, imo, last_static_time
                FROM vessel_static WHERE mmsi = 574000001
                """
            ).fetchone()
        finally:
            conn.close()

        self.assertEqual(row[0], "KEEP NAME")
        self.assertEqual(row[1], "VNUPD")
        self.assertEqual(row[2], 30)
        self.assertEqual(row[3], 123)
        self.assertEqual(row[4], ts24)


class TestWriteZoneEvents(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "zone_test.db")
        self.writer = DuckDBWriter(self.db_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_inserts_zone_events(self):
        ts1 = datetime(2026, 6, 7, 10, 0, 0)
        ts2 = datetime(2026, 6, 7, 10, 5, 0)
        self.writer.write_zone_events([
            {
                "mmsi": 574000001,
                "timestamp": ts1,
                "lat": 10.0,
                "lon": 106.0,
                "event": "enter",
                "zone_type": "eez",
            },
            {
                "mmsi": 574000002,
                "timestamp": ts2,
                "lat": 11.0,
                "lon": 107.0,
                "event": "exit",
                "zone_type": "territorial",
            },
        ])

        conn = duckdb.connect(self.db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM zone_events").fetchone()[0]
            events = conn.execute(
                "SELECT mmsi, event, zone_type FROM zone_events ORDER BY mmsi"
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(count, 2)
        self.assertEqual(events, [
            (574000001, "enter", "eez"),
            (574000002, "exit", "territorial"),
        ])


if __name__ == "__main__":
    unittest.main()