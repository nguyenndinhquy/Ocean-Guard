// =============================================================================
// vessel.rs — Trạng thái và hành vi của từng tàu
//
// Nhiệm vụ:
//   Định nghĩa các enum phân loại tàu (VesselClass, NavStatus, ShipType)
//   và struct VesselState — đại diện cho trạng thái đầy đủ của 1 tàu.
//
//   VesselState chứa:
//     - Thông tin tĩnh: mmsi, tên tàu, callsign, loại tàu, IMO
//     - Trạng thái động: lat, lon, speed, course, nav_status
//     - Logic cập nhật: dead-reckoning, state machine nav_status
//     - Logic build message: build_position_report(), build_static_reports()
//
// Code hiện tại: main.rs lines 47–429 (chuyển sang đây)
// =============================================================================

// TODO: Chuyển các enum VesselClass, NavStatus, ShipType từ main.rs sang đây

// TODO: Chuyển các static pools VESSEL_NAMES, DESTINATIONS sang đây

// TODO: Chuyển struct VesselState và toàn bộ impl VesselState sang đây
//       Bao gồm các method:
//         - new(mmsi, index) -> Self
//         - update_position(&mut self)
//         - transition_state(&mut self, rng)
//         - build_position_report(&self) -> Result<(String, u8), serde_json::Error>
//         - build_static_reports(&self) -> Vec<(String, u8)>
//         - should_send_static(&self) -> bool
//         - send_interval_ms(&self) -> u64
//         - static_report_interval(&self) -> u32
