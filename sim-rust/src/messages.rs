// =============================================================================
// messages.rs — Định nghĩa các AIS message structs
//
// Nhiệm vụ:
//   Chứa toàn bộ struct đại diện cho các loại bản tin AIS chuẩn ITU-R M.1371.
//   Mỗi struct được serialize thành JSON để gửi qua TCP (wire-protocol.md).
//
//   Type  1  — PositionReportA    : Vị trí tàu lớn Class A (SOLAS)
//   Type  5  — StaticVoyageData   : Thông tin tĩnh + hành trình Class A
//   Type 18  — PositionReportB    : Vị trí tàu nhỏ Class B / tàu cá
//   Type 24A — StaticDataBPartA   : Tên tàu Class B
//   Type 24B — StaticDataBPartB   : Loại tàu + callsign Class B
//
// Code hiện tại: main.rs lines 90–154 (chuyển sang đây)
// =============================================================================

use serde::Serialize;

fn is_none<T>(value: &Option<T>) -> bool {
    value.is_none()
}

/// Type 1 — Position Report Class A
/// Gửi bởi tàu SOLAS (lớn): 10s khi hành trình, 3 phút khi neo đậu
#[derive(Serialize)]
pub struct PositionReportA {
    pub msg_type: u8,
    pub mmsi: u32,
    pub timestamp: String,
    #[serde(skip_serializing_if = "is_none")]
    pub sent_at_utc: Option<String>,
    pub lat: f64,
    pub lon: f64,
    pub speed: f32,
    pub course: f32,
    pub heading: u16,
    pub nav_status: u8,
}

/// Type 5 — Static and Voyage Related Data
/// Gửi bởi Class A mỗi 6 phút
#[derive(Serialize)]
pub struct StaticVoyageData {
    pub msg_type: u8,
    pub mmsi: u32,
    pub timestamp: String,
    pub imo: u32,
    pub call_sign: String,
    pub vessel_name: String,
    pub ship_type: u8,
    pub destination: String,
    pub draught: f32,
    pub eta: String,
}

/// Type 18 — Standard Class B CS Position Report
/// Gửi bởi tàu nhỏ / tàu cá: 30s mọi trạng thái
#[derive(Serialize)]
pub struct PositionReportB {
    pub msg_type: u8,
    pub mmsi: u32,
    pub timestamp: String,
    #[serde(skip_serializing_if = "is_none")]
    pub sent_at_utc: Option<String>,
    pub lat: f64,
    pub lon: f64,
    pub speed: f32,
    pub course: f32,
    pub heading: u16,
    pub nav_status: u8, // AIS ITU-R M.1371 — processor dùng để detect fishing violation
}

/// Type 24 Part A — Class B Static Data (tên tàu)
#[derive(Serialize)]
pub struct StaticDataBPartA {
    pub msg_type: u8,
    pub part: u8,
    pub mmsi: u32,
    pub timestamp: String,
    pub vessel_name: String,
}

/// Type 24 Part B — Class B Static Data (loại tàu + callsign)
#[derive(Serialize)]
pub struct StaticDataBPartB {
    pub msg_type: u8,
    pub part: u8,
    pub mmsi: u32,
    pub timestamp: String,
    pub ship_type: u8,
    pub call_sign: String,
}

/// msg_type 99 — Zone Boundary Alert (nội bộ Ocean Guard)
/// Phát sinh khi tàu vào / ra khỏi một vùng biển phân loại theo UNCLOS.
/// Tương ứng zone_type do zones.py (dashboard) phân loại qua H3 hex.
#[derive(Serialize)]
pub struct ZoneAlert {
    pub msg_type: u8, // = 99
    pub mmsi: u32,
    pub timestamp: String,
    pub lat: f64,
    pub lon: f64,
    /// "entered" hoặc "exited"
    pub event: String,
    /// zone_type khớp với cột zone_type của build_zone_hex_df() trong zones.py:
    /// "restricted" | "eez" | "contiguous_zone" | "territorial_sea" | "internal_waters"
    pub zone_type: String,
}
