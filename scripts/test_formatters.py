import os
import sys
import unittest
from datetime import datetime


ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
DASHBOARD_DIR = os.path.join(ROOT_DIR, "dashboard")
if DASHBOARD_DIR not in sys.path:
    sys.path.insert(0, DASHBOARD_DIR)

from formatters import (
    fmt_alert_mmsi,
    fmt_alert_speed,
    fmt_alert_time,
    mmsi_to_vessel_reg,
    parse_timestamp,
    risk_badge_class,
    vessel_display_name,
)


class TestDashboardFormatters(unittest.TestCase):
    def test_fmt_alert_speed_formats_knots_and_invalid_values(self):
        self.assertEqual(fmt_alert_speed(12), "12.0 kn")
        self.assertEqual(fmt_alert_speed("7.25"), "7.2 kn")
        self.assertEqual(fmt_alert_speed(None), "N/A")
        self.assertEqual(fmt_alert_speed("fast"), "N/A")

    def test_risk_badge_class_maps_known_and_unknown_risks(self):
        self.assertEqual(risk_badge_class("critical"), "og-risk-critical")
        self.assertEqual(risk_badge_class("warning"), "og-risk-warning")
        self.assertEqual(risk_badge_class("watch"), "og-risk-watch")
        self.assertEqual(risk_badge_class("normal"), "og-risk-normal")
        self.assertEqual(risk_badge_class("LOW"), "og-risk-normal")
        self.assertEqual(risk_badge_class(None), "og-risk-normal")

    def test_fmt_alert_mmsi_formats_vessel_identifier_values(self):
        self.assertEqual(fmt_alert_mmsi(574000001), "QB-97407-TS")
        self.assertEqual(fmt_alert_mmsi(574000001.0), "QB-97407-TS")
        self.assertEqual(fmt_alert_mmsi("VN-TEST"), "VN-TEST")
        self.assertEqual(fmt_alert_mmsi(None), "N/A")

    def test_timestamp_helpers_format_and_parse_values(self):
        self.assertEqual(fmt_alert_time("2026-06-08T10:11:12Z"), "2026-06-08 10:11:12")
        self.assertEqual(fmt_alert_time(None), "N/A")

        parsed = parse_timestamp("2026-06-08T03:30:00Z")
        self.assertEqual(parsed, datetime(2026, 6, 8, 3, 30, 0))
        self.assertEqual(parse_timestamp(None), None)
        self.assertEqual(parse_timestamp("not-a-date"), None)


class TestVnVesselFormatters(unittest.TestCase):
    def test_mmsi_to_vessel_reg_returns_vn_format(self):
        """Kết quả phải match format TỈNH-NNNNN-TS."""
        import re

        result = mmsi_to_vessel_reg(574000001)
        self.assertRegex(result, r"^[A-ZĐÔĂA-Za-z]+-\d{5}-TS$")

    def test_mmsi_to_vessel_reg_is_deterministic(self):
        """Cùng MMSI luôn cho cùng kết quả."""
        self.assertEqual(mmsi_to_vessel_reg(574000001), mmsi_to_vessel_reg(574000001))
        self.assertEqual(mmsi_to_vessel_reg(574099999), mmsi_to_vessel_reg(574099999))

    def test_mmsi_to_vessel_reg_edge_case_zero(self):
        """MMSI=0 → tỉnh đầu tiên, số serial gốc."""
        self.assertEqual(mmsi_to_vessel_reg(0), "QN-90001-TS")

    def test_vessel_display_name_prefers_ais_name_over_reg(self):
        """Tên AIS hợp lệ được ưu tiên, không fallback sang biển số."""
        self.assertEqual(vessel_display_name(574000001, "Ngư Phủ 1"), "Ngư Phủ 1")

    def test_vessel_display_name_falls_back_for_generic_names(self):
        """None, '', 'Tàu cá', 'N/A' đều phải fallback sang mmsi_to_vessel_reg."""
        reg = mmsi_to_vessel_reg(574000001)
        self.assertEqual(vessel_display_name(574000001, None), reg)
        self.assertEqual(vessel_display_name(574000001, ""), reg)
        self.assertEqual(vessel_display_name(574000001, "Tàu cá"), reg)
        self.assertEqual(vessel_display_name(574000001, "N/A"), reg)


if __name__ == "__main__":
    unittest.main()
