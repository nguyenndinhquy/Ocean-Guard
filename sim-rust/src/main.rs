// =============================================================================
// Ocean Guard — AIS Vessel Simulator (Rust)
// =============================================================================
// Tham chiếu:
//   - docs/rules/wire-protocol.md  (Transport, Message Format, Field Definitions)
//   - docs/rules/system_spec.md    (DuckDB Schema, Business Logic)
//   - docs/rules/coding-rules.md   (No .unwrap(), Tokio, serde_json)
//
// Các loại tín hiệu AIS được giả lập:
//   Type  1 — Position Report Class A      (tàu lớn thương mại, đang hành trình)
//   Type  5 — Static & Voyage Related Data (tên tàu, callsign, đích đến — mỗi 6 phút)
//   Type 18 — Standard Class B Position    (tàu nhỏ / tàu cá)
//   Type 24 — Class B Static Data          (Part A: tên tàu, Part B: loại + callsign)
// =============================================================================

use chrono::Utc;
use log::{error, info, warn};
use rand::Rng;
use serde::Serialize;
use std::env;
use std::time::Duration;
use tokio::io::AsyncWriteExt;
use tokio::net::TcpStream;
use tokio::time::sleep;

// ─────────────────────────────────────────────────────────────────────────────
// CONSTANTS
// ─────────────────────────────────────────────────────────────────────────────

const DEFAULT_SERVER_ADDR: &str = "127.0.0.1:5000";
const DEFAULT_VESSEL_COUNT: u32 = 10;

/// Exponential back-off: base 1s, cap 30s (wire-protocol.md § Reconnection)
const RECONNECT_BASE_SECS: u64 = 1;
const RECONNECT_CAP_SECS: u64  = 30;

/// Vùng hoạt động — Biển Đông, ngoài khơi Vũng Tàu / Côn Đảo
const LAT_MIN: f64 = 8.5;
const LAT_MAX: f64 = 11.5;
const LON_MIN: f64 = 105.5;
const LON_MAX: f64 = 109.5;

// ─────────────────────────────────────────────────────────────────────────────
// ENUMS
// ─────────────────────────────────────────────────────────────────────────────

/// Phân loại tàu theo lớp AIS
/// Class A: tàu SOLAS (hàng hóa, dầu) — Type 1 + Type 5
/// Class B: tàu nhỏ, tàu cá            — Type 18 + Type 24
#[derive(Clone, Copy)]
enum VesselClass {
    A,
    B,
}

/// Navigation Status (AIS ITU-R M.1371)
#[derive(Clone, Copy, PartialEq)]
enum NavStatus {
    Underway = 0,
    Anchor   = 1,
    Moored   = 5,
    Fishing  = 7,
}

impl NavStatus {
    fn as_u8(self) -> u8 { self as u8 }
}

/// Ship Type (AIS ITU-R M.1371 § Table 53)
#[derive(Clone, Copy)]
enum ShipType {
    Fishing = 30,
    Cargo   = 70,
    Tanker  = 80,
}

impl ShipType {
    fn as_u8(self) -> u8 { self as u8 }
}

// ─────────────────────────────────────────────────────────────────────────────
// AIS MESSAGE STRUCTS
// Mỗi struct tương ứng một loại bản tin AIS chuẩn ITU-R M.1371
// ─────────────────────────────────────────────────────────────────────────────

/// Type 1 — Position Report Class A
/// Gửi bởi tàu SOLAS (lớn): 2–10s khi hành trình, 3 phút khi neo đậu
#[derive(Serialize)]
struct PositionReportA {
    msg_type:   u8,    // = 1
    mmsi:       u32,
    timestamp:  String,
    lat:        f64,
    lon:        f64,
    speed:      f32,   // knots
    course:     f32,   // degrees 0–360
    heading:    u16,   // degrees 0–359
    nav_status: u8,
}

/// Type 5 — Static and Voyage Related Data
/// Gửi bởi Class A mỗi 6 phút: thông tin tĩnh + hành trình
#[derive(Serialize)]
struct StaticVoyageData {
    msg_type:    u8,   // = 5
    mmsi:        u32,
    timestamp:   String,
    imo:         u32,
    call_sign:   String,
    vessel_name: String,
    ship_type:   u8,
    destination: String,
    draught:     f32,  // mớn nước (meters)
    eta:         String,
}

/// Type 18 — Standard Class B CS Position Report
/// Gửi bởi tàu nhỏ / tàu cá (Class B): không có nav_status
#[derive(Serialize)]
struct PositionReportB {
    msg_type:  u8,  // = 18
    mmsi:      u32,
    timestamp: String,
    lat:       f64,
    lon:       f64,
    speed:     f32,
    course:    f32,
    heading:   u16,
}

/// Type 24 Part A — Class B Static Data (tên tàu)
#[derive(Serialize)]
struct StaticDataBPartA {
    msg_type:    u8,  // = 24
    part:        u8,  // = 0
    mmsi:        u32,
    timestamp:   String,
    vessel_name: String,
}

/// Type 24 Part B — Class B Static Data (loại tàu + callsign)
#[derive(Serialize)]
struct StaticDataBPartB {
    msg_type:  u8,  // = 24
    part:      u8,  // = 1
    mmsi:      u32,
    timestamp: String,
    ship_type: u8,
    call_sign: String,
}

// ─────────────────────────────────────────────────────────────────────────────
// STATIC DATA POOLS (tên tàu, cảng đích — tiếng Việt)
// ─────────────────────────────────────────────────────────────────────────────

static VESSEL_NAMES: &[&str] = &[
    "BIEN DONG 01", "CON DAO 05",   "VUNG TAU 12", "PHU QUY 03",
    "HOANG SA 07",  "TRUONG SA 02", "NGU DAN 09",  "BINH THUAN 04",
    "HON DAT 06",   "CA MAU 11",    "AN GIANG 10", "KIEN GIANG 08",
];

static DESTINATIONS: &[&str] = &[
    "VUNG TAU", "HO CHI MINH", "CON DAO", "PHU QUOC",
    "CA MAU",   "RACH GIA",    "QUY NHON", "DA NANG",
];

// ─────────────────────────────────────────────────────────────────────────────
// VESSEL STATE
// Mỗi Tokio task sở hữu 1 VesselState → Không cần Arc<Mutex<T>>
// ─────────────────────────────────────────────────────────────────────────────

struct VesselState {
    mmsi:        u32,
    class:       VesselClass,
    ship_type:   ShipType,

    // Thông tin tĩnh (dùng cho Type 5 / Type 24)
    imo:         u32,
    vessel_name: String,
    call_sign:   String,
    destination: String,
    draught:     f32,

    // Trạng thái động (cập nhật mỗi tick)
    lat:         f64,
    lon:         f64,
    speed:       f32,
    course:      f32,
    nav_status:  NavStatus,

    // Đếm số lần gửi position report để quyết định khi nào gửi static
    position_count: u32,
}

impl VesselState {
    /// Khởi tạo tàu tại vị trí ngẫu nhiên
    ///
    /// Tỷ lệ hạm đội:
    ///   60% Class B Fishing  (tàu cá nhỏ)
    ///   30% Class A Cargo    (tàu hàng)
    ///   10% Class A Tanker   (tàu dầu)
    fn new(mmsi: u32, index: u32) -> Self {
        let mut rng = rand::thread_rng();

        let (class, ship_type) = match rng.gen_range(0..10u8) {
            0..=5 => (VesselClass::B, ShipType::Fishing),
            6..=8 => (VesselClass::A, ShipType::Cargo),
            _     => (VesselClass::A, ShipType::Tanker),
        };

        let nav_status = match ship_type {
            ShipType::Fishing => match rng.gen_range(0..10u8) {
                0..=3 => NavStatus::Fishing,
                4..=8 => NavStatus::Underway,
                _     => NavStatus::Moored,
            },
            _ => match rng.gen_range(0..10u8) {
                0..=6 => NavStatus::Underway,
                7..=8 => NavStatus::Anchor,
                _     => NavStatus::Moored,
            },
        };

        let speed = match (ship_type, nav_status) {
            (ShipType::Fishing, NavStatus::Fishing)  => rng.gen_range(0.5_f32..5.0),
            (ShipType::Fishing, NavStatus::Underway) => rng.gen_range(6.0_f32..12.0),
            (ShipType::Cargo,   NavStatus::Underway) => rng.gen_range(10.0_f32..18.0),
            (ShipType::Tanker,  NavStatus::Underway) => rng.gen_range(8.0_f32..14.0),
            _                                        => 0.0,
        };

        // IMO: chỉ có ý nghĩa với Class A (tàu SOLAS)
        let imo = match class {
            VesselClass::A => rng.gen_range(7_000_000u32..9_999_999u32),
            VesselClass::B => 0,
        };

        // Callsign Việt Nam bắt đầu bằng XV (ITU prefix)
        let call_sign = format!(
            "XV{}{:04}",
            (b'A' + rng.gen_range(0u8..26)) as char,
            rng.gen_range(0u32..9999)
        );

        let draught = match ship_type {
            ShipType::Fishing => rng.gen_range(1.5_f32..4.0),
            ShipType::Cargo   => rng.gen_range(4.0_f32..12.0),
            ShipType::Tanker  => rng.gen_range(6.0_f32..15.0),
        };

        let name_idx = (index as usize) % VESSEL_NAMES.len();
        let dest_idx = rng.gen_range(0..DESTINATIONS.len());

        VesselState {
            mmsi,
            class,
            ship_type,
            imo,
            vessel_name: VESSEL_NAMES[name_idx].to_string(),
            call_sign,
            destination: DESTINATIONS[dest_idx].to_string(),
            draught,
            lat:    rng.gen_range(LAT_MIN..LAT_MAX),
            lon:    rng.gen_range(LON_MIN..LON_MAX),
            speed,
            course: rng.gen_range(0.0_f32..360.0),
            nav_status,
            position_count: 0,
        }
    }

    /// Dead-reckoning: cập nhật vị trí theo speed & course
    /// Δlat = speed × cos(course) × time_factor
    /// Δlon = speed × sin(course) × time_factor
    fn update_position(&mut self) {
        let mut rng = rand::thread_rng();

        // Dao động course nhỏ để mô phỏng chuyển động thực tế
        self.course = (self.course + rng.gen_range(-5.0_f32..5.0)).rem_euclid(360.0);

        let course_rad  = (self.course as f64).to_radians();
        let time_factor = 0.000_005_f64; // 1 knot × 1s ≈ 0.000_005°

        self.lat += self.speed as f64 * course_rad.cos() * time_factor;
        self.lon += self.speed as f64 * course_rad.sin() * time_factor;

        // Giữ trong vùng Biển Đông
        self.lat = self.lat.clamp(LAT_MIN, LAT_MAX);
        self.lon = self.lon.clamp(LON_MIN, LON_MAX);

        // Chuyển trạng thái ngẫu nhiên (1% mỗi tick)
        if rng.gen_range(0..100u8) == 0 {
            self.transition_state(&mut rng);
        }

        self.position_count += 1;
    }

    /// Chuyển trạng thái nav_status + điều chỉnh speed tương ứng
    fn transition_state(&mut self, rng: &mut impl Rng) {
        match (self.ship_type, self.nav_status) {
            (ShipType::Fishing, NavStatus::Fishing) => {
                self.speed = rng.gen_range(6.0..12.0);
                self.nav_status = NavStatus::Underway;
            }
            (ShipType::Fishing, NavStatus::Underway) => {
                self.speed = rng.gen_range(0.5..5.0);
                self.nav_status = NavStatus::Fishing;
            }
            (_, NavStatus::Underway) => {
                // 30% chance neo đậu tạm
                if rng.gen_bool(0.3) {
                    self.speed = 0.0;
                    self.nav_status = NavStatus::Anchor;
                }
            }
            (_, NavStatus::Anchor) => {
                self.speed = match self.ship_type {
                    ShipType::Cargo   => rng.gen_range(10.0..18.0),
                    ShipType::Tanker  => rng.gen_range(8.0..14.0),
                    ShipType::Fishing => rng.gen_range(6.0..12.0),
                };
                self.nav_status = NavStatus::Underway;
            }
            _ => {}
        }
    }

    // ── Message builders ────────────────────────────────────────────────────

    /// Tạo position report:
    ///   Class A → Type 1 (PositionReportA)
    ///   Class B → Type 18 (PositionReportB)
    fn build_position_report(&self) -> Result<(String, u8), serde_json::Error> {
        let ts = current_timestamp();
        match self.class {
            VesselClass::A => {
                let msg = PositionReportA {
                    msg_type:   1,
                    mmsi:       self.mmsi,
                    timestamp:  ts,
                    lat:        round5(self.lat),
                    lon:        round5(self.lon),
                    speed:      round1(self.speed),
                    course:     round1(self.course),
                    heading:    self.course as u16,
                    nav_status: self.nav_status.as_u8(),
                };
                Ok((serde_json::to_string(&msg)?, 1))
            }
            VesselClass::B => {
                let msg = PositionReportB {
                    msg_type:  18,
                    mmsi:      self.mmsi,
                    timestamp: ts,
                    lat:       round5(self.lat),
                    lon:       round5(self.lon),
                    speed:     round1(self.speed),
                    course:    round1(self.course),
                    heading:   self.course as u16,
                };
                Ok((serde_json::to_string(&msg)?, 18))
            }
        }
    }

    /// Tạo static report:
    ///   Class A → [(Type 5, json)]
    ///   Class B → [(Type 24 Part A, json), (Type 24 Part B, json)]
    fn build_static_reports(&self) -> Vec<(String, u8)> {
        let ts = current_timestamp();
        let mut out = Vec::new();

        match self.class {
            VesselClass::A => {
                let msg = StaticVoyageData {
                    msg_type:    5,
                    mmsi:        self.mmsi,
                    timestamp:   ts,
                    imo:         self.imo,
                    call_sign:   self.call_sign.clone(),
                    vessel_name: self.vessel_name.clone(),
                    ship_type:   self.ship_type.as_u8(),
                    destination: self.destination.clone(),
                    draught:     self.draught,
                    eta:         "00-00T00:00".to_string(), // placeholder
                };
                if let Ok(j) = serde_json::to_string(&msg) {
                    out.push((j, 5u8));
                }
            }
            VesselClass::B => {
                let part_a = StaticDataBPartA {
                    msg_type:    24,
                    part:        0,
                    mmsi:        self.mmsi,
                    timestamp:   ts.clone(),
                    vessel_name: self.vessel_name.clone(),
                };
                if let Ok(j) = serde_json::to_string(&part_a) {
                    out.push((j, 24u8));
                }

                let part_b = StaticDataBPartB {
                    msg_type:  24,
                    part:      1,
                    mmsi:      self.mmsi,
                    timestamp: ts,
                    ship_type: self.ship_type.as_u8(),
                    call_sign: self.call_sign.clone(),
                };
                if let Ok(j) = serde_json::to_string(&part_b) {
                    out.push((j, 24u8));
                }
            }
        }

        out
    }

    /// Đến lúc gửi static report chưa?
    fn should_send_static(&self) -> bool {
        self.position_count > 0 && self.position_count % self.static_report_interval() == 0
    }

    /// ITU-R M.1371-5: Class A underway=10s, anchor/moored=3min, Class B=30s
    fn send_interval_ms(&self) -> u64 {
        match self.class {
            VesselClass::B => 30_000,
            VesselClass::A => match self.nav_status {
                NavStatus::Underway | NavStatus::Fishing => 10_000,
                NavStatus::Anchor   | NavStatus::Moored  => 180_000,
            },
        }
    }

    /// Số ticks giữa các lần gửi static report (~6 phút theo chuẩn AIS)
    /// Class A: 6 min / 10s = 36 ticks; Class B: 6 min / 30s = 12 ticks
    fn static_report_interval(&self) -> u32 {
        match self.class {
            VesselClass::A => 36,
            VesselClass::B => 12,
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// HELPERS
// ─────────────────────────────────────────────────────────────────────────────

fn round5(v: f64) -> f64 { (v * 100_000.0).round() / 100_000.0 }
fn round1(v: f32) -> f32 { (v * 10.0).round() / 10.0 }

fn current_timestamp() -> String {
    Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string()
}

// ─────────────────────────────────────────────────────────────────────────────
// CORE TASK: simulate_vessel
//
// Mỗi tàu chạy trong 1 Tokio task độc lập — VesselState owned bởi task.
// Auto-reconnect với exponential back-off (wire-protocol.md § Reconnection).
// ─────────────────────────────────────────────────────────────────────────────

async fn simulate_vessel(
    mmsi:         u32,
    vessel_index: u32,
    server_addr:  String,
) {
    let mut state = VesselState::new(mmsi, vessel_index);
    let mut backoff_secs = RECONNECT_BASE_SECS;

    let class_label = match state.class { VesselClass::A => "A", VesselClass::B => "B" };
    info!(
        "Vessel MMSI={} class={} type={} name='{}' callsign={} dest={}",
        mmsi, class_label, state.ship_type.as_u8(),
        state.vessel_name, state.call_sign, state.destination
    );

    loop {
        // ── CONNECT ──────────────────────────────────────────────────────────
        let mut stream = match TcpStream::connect(&server_addr).await {
            Ok(s) => {
                backoff_secs = RECONNECT_BASE_SECS;
                info!("MMSI={} connected to {}", mmsi, server_addr);
                s
            }
            Err(e) => {
                warn!(
                    "MMSI={} connect failed: {} — retry in {}s",
                    mmsi, e, backoff_secs
                );
                sleep(Duration::from_secs(backoff_secs)).await;
                backoff_secs = (backoff_secs * 2).min(RECONNECT_CAP_SECS);
                continue;
            }
        };

        // ── SEND LOOP ─────────────────────────────────────────────────────────
        // Dùng labeled break để thoát ra outer loop khi có lỗi ghi
        'send: loop {
            state.update_position();

            // Gửi position report (Type 1 hoặc Type 18)
            let (pos_json, pos_type) = match state.build_position_report() {
                Ok(pair) => pair,
                Err(e) => {
                    error!("MMSI={} serialisation error: {}", mmsi, e);
                    break 'send;
                }
            };
            if let Err(e) = write_line(&mut stream, &pos_json).await {
                warn!("MMSI={} [Type {}] write error: {} — reconnecting", mmsi, pos_type, e);
                break 'send;
            }
            info!(
                "MMSI={} [Type {:2}] lat={:.5} lon={:.5} spd={:.1} nav={}",
                mmsi, pos_type, state.lat, state.lon, state.speed,
                state.nav_status.as_u8()
            );

            // Gửi static report theo lịch (mỗi STATIC_REPORT_INTERVAL ticks)
            if state.should_send_static() {
                for (json, msg_type) in state.build_static_reports() {
                    if let Err(e) = write_line(&mut stream, &json).await {
                        warn!(
                            "MMSI={} [Type {}] static write error: {} — reconnecting",
                            mmsi, msg_type, e
                        );
                        break 'send;
                    }
                    info!("MMSI={} [Type {:2}] static data sent", mmsi, msg_type);
                }
            }

            sleep(Duration::from_millis(state.send_interval_ms())).await;
        }
    }
}

/// Ghi một JSON Lines frame lên stream (kết thúc bằng '\n')
async fn write_line(stream: &mut TcpStream, json: &str) -> Result<(), std::io::Error> {
    let mut line = String::with_capacity(json.len() + 1);
    line.push_str(json);
    line.push('\n');
    stream.write_all(line.as_bytes()).await
}

// ─────────────────────────────────────────────────────────────────────────────
// ENTRY POINT
// ─────────────────────────────────────────────────────────────────────────────

#[tokio::main]
async fn main() {
    env_logger::init();

    // Đọc config từ env vars (với fallback về default)
    let server_addr  = env::var("SERVER_ADDR")
        .unwrap_or_else(|_| DEFAULT_SERVER_ADDR.to_string());
    let vessel_count = env::var("VESSEL_COUNT")
        .ok().and_then(|v| v.parse().ok())
        .unwrap_or(DEFAULT_VESSEL_COUNT);

    info!(
        "=== Ocean Guard AIS Simulator ===\n\
         Target  : {}\n\
         Vessels : {}\n\
         Intervals: Class A underway=10s anchor=180s | Class B=30s (ITU-R M.1371)\n\
         Types   : 1 (Pos Class A), 5 (Static A), 18 (Pos Class B), 24 (Static B)",
        server_addr, vessel_count
    );

    // Spawn 1 Tokio task cho mỗi tàu
    // MMSI pattern: 574_000_001 → 574_000_N (prefix 574 = VN, ITU)
    let mut handles = Vec::new();
    for i in 1..=vessel_count {
        let mmsi = 574_000_000 + i;
        let addr = server_addr.clone();
        let handle = tokio::spawn(simulate_vessel(mmsi, i - 1, addr));
        handles.push(handle);
    }

    for handle in handles {
        if let Err(e) = handle.await {
            error!("Vessel task panicked: {:?}", e);
        }
    }
}
