// =============================================================================
// config.rs — Hằng số cấu hình simulator
//
// Nhiệm vụ:
//   Tập trung tất cả hằng số cấu hình: địa chỉ server, số lượng tàu,
//   tham số reconnect, giới hạn vùng biển hoạt động.
//   Các module khác dùng `use crate::config::*` hoặc import trực tiếp.
//
// Code hiện tại: main.rs lines 30–41 (chuyển sang đây)
// =============================================================================

/// Địa chỉ TCP server mặc định (processor-py)
pub const DEFAULT_SERVER_ADDR: &str = "127.0.0.1:5000";

/// Số tàu giả lập mặc định
pub const DEFAULT_VESSEL_COUNT: u32 = 10;

/// Exponential back-off: base 1s, cap 30s (wire-protocol.md § Reconnection)
pub const RECONNECT_BASE_SECS: u64 = 1;
pub const RECONNECT_CAP_SECS: u64  = 30;

/// Vùng hoạt động — Biển Đông, ngoài khơi Vũng Tàu / Côn Đảo
pub const LAT_MIN: f64 = 8.5;
pub const LAT_MAX: f64 = 11.5;
pub const LON_MIN: f64 = 105.5;
pub const LON_MAX: f64 = 109.5;
