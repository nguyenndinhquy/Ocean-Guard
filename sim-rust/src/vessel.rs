// =============================================================================
// vessel.rs — VesselStateMachine + VesselState
//
// Hành vi hạm đội tập trung thủy sản Việt Nam:
//   55% Trawler  (Class B) — vòng zigzag, SOG 1.5–4 knots khi kéo lưới
//   30% Gillnet  (Class B) — đặt lưới tĩnh / di chuyển chậm kiểm tra lưới
//   10% SquidBoat(Class B) — hoạt động ban đêm, SOG ~0 khi câu mực
//    5% Patrol   (Class A) — tuần tra nhanh 15–20 knots, không đánh bắt
//
// State machine:
//   AtPort → TransitToGround → Fishing → TransitToPort → AtPort → …
// =============================================================================

use crate::config::{
    FISHING_GROUNDS, HOME_PORTS, KNOT_DEG_PER_TICK, RESTR_LAT_MAX, RESTR_LAT_MIN, RESTR_LON_MAX,
    RESTR_LON_MIN, VIOLATOR_AIS_GAP_MMSI, VIOLATOR_GROUND, VIOLATOR_HOME, VIOLATOR_MMSI,
    VIOLATOR_OUTSIDE_EEZ_MMSI,
};
use crate::messages::{
    PositionReportA, PositionReportB, StaticDataBPartA, StaticDataBPartB, StaticVoyageData,
    ZoneAlert,
};
use crate::water_mask::WaterMask;
use chrono::Utc;
use rand::Rng;

// ─────────────────────────────────────────────────────────────────────────────
// ZONE TYPES — khớp với zone_type của dashboard/zones.py (build_zone_hex_df)
// ─────────────────────────────────────────────────────────────────────────────

/// Phân loại vùng biển theo UNCLOS + vùng cấm riêng của hệ thống.
/// Thứ tự ưu tiên: Restricted > TerritorialSea > Eez > OpenSea.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ZoneType {
    Restricted,     // Vùng cấm đánh bắt (Vịnh Bắc Bộ)
    TerritorialSea, // Lãnh hải 0–12 hải lý  ("territorial_sea")
    Eez,            // Vùng Đặc quyền Kinh tế ("eez")
    OpenSea,        // Ngoài EEZ Việt Nam      ("open_sea")
}

impl ZoneType {
    pub fn as_str(self) -> &'static str {
        match self {
            ZoneType::Restricted => "restricted",
            ZoneType::TerritorialSea => "territorial_sea",
            ZoneType::Eez => "eez",
            ZoneType::OpenSea => "open_sea",
        }
    }
}

/// Sự kiện vượt ranh giới vùng biển
pub struct ZoneEvent {
    /// "entered" hoặc "exited"
    pub event: &'static str,
    pub zone_type: ZoneType,
}

// ─────────────────────────────────────────────────────────────────────────────
// ENUMS
// ─────────────────────────────────────────────────────────────────────────────

#[derive(Clone, Copy, Debug)]
pub enum VesselClass {
    A,
    B,
}

/// Navigation Status (AIS ITU-R M.1371)
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum NavStatus {
    Underway = 0,
    Anchor = 1,
    Moored = 5,
    Fishing = 7,
    Undefined = 15,
}

impl NavStatus {
    pub fn as_u8(self) -> u8 {
        self as u8
    }
}

/// Ship Type (AIS ITU-R M.1371 § Table 53)
#[derive(Clone, Copy, Debug)]
pub enum ShipType {
    Fishing = 30,
    Patrol = 55, // Law Enforcement / Coast Guard
}

impl ShipType {
    pub fn as_u8(self) -> u8 {
        self as u8
    }
}

/// Kiểu đánh bắt — xác định hành vi trong pha Fishing
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum FishingStyle {
    Trawler,   // vòng tròn zigzag, SOG 1.5–4 knots, nav=7
    Gillnet,   // đặt lưới tĩnh (nav=1/5) + kiểm tra lưới chậm (nav=15)
    SquidBoat, // ban đêm SOG~0 nav=7, ban ngày nav=5
    Patrol,    // không đánh bắt, chỉ transit nhanh
}

// ─────────────────────────────────────────────────────────────────────────────
// STATE MACHINE ENUM
// ─────────────────────────────────────────────────────────────────────────────

#[derive(Clone, Debug)]
pub enum VesselPhase {
    AtPort {
        duration_ticks: u32, // nghỉ 10–30 ticks
    },
    TransitToGround {
        target_lat: f64,
        target_lon: f64,
        speed: f32, // 8–12 knots (patrol 15–20)
    },
    Fishing {
        center_lat: f64,
        center_lon: f64,
        loop_radius_deg: f64, // ~0.08° ≈ 9km (dùng cho Trawler)
        loop_angle: f64,      // tăng 0.05 mỗi tick
        duration_ticks: u32,
        ticks_elapsed: u32,
    },
    TransitToPort {
        home_lat: f64,
        home_lon: f64,
        speed: f32,
    },
}

// ─────────────────────────────────────────────────────────────────────────────
// STATIC DATA POOLS
// ─────────────────────────────────────────────────────────────────────────────

static VESSEL_NAMES: &[&str] = &[
    "BIEN DONG 01",
    "CON DAO 05",
    "VUNG TAU 12",
    "PHU QUY 03",
    "HOANG SA 07",
    "TRUONG SA 02",
    "NGU DAN 09",
    "BINH THUAN 04",
    "HON DAT 06",
    "CA MAU 11",
    "AN GIANG 10",
    "KIEN GIANG 08",
    "PATROL VN 01",
    "CANH SAT BIEN 02",
];

static PATROL_NAMES: &[&str] = &["CSB 4032", "CSB 8003", "KIEMNGUVN01", "BIENPHONG 05"];

static DESTINATIONS: &[&str] = &[
    "VUNG TAU",
    "HO CHI MINH",
    "CON DAO",
    "PHU QUOC",
    "CA MAU",
    "RACH GIA",
    "QUY NHON",
    "DA NANG",
];

// ─────────────────────────────────────────────────────────────────────────────
// VESSEL STATE
// ─────────────────────────────────────────────────────────────────────────────

pub struct VesselState {
    pub mmsi: u32,
    pub class: VesselClass,
    pub ship_type: ShipType,
    pub fishing_style: FishingStyle,

    // Thông tin tĩnh
    pub imo: u32,
    pub vessel_name: String,
    pub call_sign: String,
    pub destination: String,
    pub draught: f32,

    // Trạng thái động
    pub lat: f64,
    pub lon: f64,
    pub speed: f32,
    pub course: f32,
    pub nav_status: NavStatus,

    // State machine
    pub phase: VesselPhase,
    pub home_lat: f64,
    pub home_lon: f64,
    pub ground_idx: usize, // index vào FISHING_GROUNDS

    pub position_count: u32, // để lập lịch static report

    /// Vùng biển tick trước — để phát hiện khi nào vượt biên giới
    pub prev_zone: ZoneType,

    /// Hướng dòng hải lưu cố định cho Gillnet (radian) — drift nhất quán thay vì scatter
    pub drift_bearing: f64,
}

impl VesselState {
    // ── Constructors ─────────────────────────────────────────────────────────

    /// Khởi tạo tàu thường theo fleet composition:
    ///   55% Trawler / 30% Gillnet / 10% SquidBoat / 5% Patrol
    ///
    /// `start_at_sea_ratio`: tỉ lệ tàu bắt đầu ngoài biển (0.0–1.0).
    /// `initial_spread_deg`: bán kính jitter quanh ngư trường khi bắt đầu ở Fishing (độ).
    pub fn new(
        mmsi: u32,
        index: u32,
        rng: &mut impl Rng,
        start_at_sea_ratio: f64,
        initial_spread_deg: f64,
        mask: &WaterMask,
    ) -> Self {
        let fleet_roll = rng.gen_range(0..100u8);
        let fishing_style = match fleet_roll {
            0..=54 => FishingStyle::Trawler,
            55..=84 => FishingStyle::Gillnet,
            85..=94 => FishingStyle::SquidBoat,
            _ => FishingStyle::Patrol,
        };

        let (class, ship_type) = match fishing_style {
            FishingStyle::Patrol => (VesselClass::A, ShipType::Patrol),
            _ => (VesselClass::B, ShipType::Fishing),
        };

        let port_idx = rng.gen_range(0..HOME_PORTS.len());
        let (home_lat, home_lon, _) = HOME_PORTS[port_idx];
        let ground_idx = pick_regional_ground_idx(home_lon, rng);
        let (gnd_lat, gnd_lon, _) = FISHING_GROUNDS[ground_idx];

        // Quyết định pha khởi đầu: start_at_sea_ratio % tàu bắt đầu ngoài biển
        let at_sea = rng.gen_bool(start_at_sea_ratio.clamp(0.0, 1.0));

        // Chọn pha biển: 0=TransitToGround, 1=Fishing, 2=TransitToPort
        // Patrol không có Fishing pha → luôn chọn Transit
        let sea_phase_kind: u8 = if at_sea {
            if fishing_style == FishingStyle::Patrol {
                if rng.gen_bool(0.6) {
                    0
                } else {
                    2
                }
            } else {
                let r = rng.gen_range(0u8..100);
                if r < 20 {
                    0
                } else if r < 80 {
                    1
                } else {
                    2
                }
            }
        } else {
            3 // AtPort
        };

        let transit_speed = |rng: &mut dyn rand::RngCore| -> f32 {
            if fishing_style == FishingStyle::Patrol {
                rng.gen_range(15.0_f32..20.0)
            } else {
                rng.gen_range(8.0_f32..12.0)
            }
        };

        let (lat, lon, speed, nav_status, phase, prev_zone) = match sea_phase_kind {
            // ── TransitToGround: vị trí ngẫu nhiên dọc tuyến cảng→ngư trường ──
            0 => {
                let progress: f64 = rng.gen_range(0.1_f64..0.9);
                let jlat: f64 = rng.gen_range(-initial_spread_deg * 0.3..initial_spread_deg * 0.3);
                let jlon: f64 = rng.gen_range(-initial_spread_deg * 0.3..initial_spread_deg * 0.3);
                let init_lat = home_lat + progress * (gnd_lat - home_lat) + jlat;
                let init_lon = home_lon + progress * (gnd_lon - home_lon) + jlon;
                let sp = transit_speed(rng);
                (
                    init_lat,
                    init_lon,
                    sp,
                    NavStatus::Underway,
                    VesselPhase::TransitToGround {
                        target_lat: gnd_lat,
                        target_lon: gnd_lon,
                        speed: sp,
                    },
                    ZoneType::Eez,
                )
            }

            // ── Fishing: vị trí gần ngư trường với jitter ─────────────────────
            1 => {
                let jlat: f64 = rng.gen_range(-initial_spread_deg..initial_spread_deg);
                let jlon: f64 = rng.gen_range(-initial_spread_deg..initial_spread_deg);
                // Mỗi tàu có tâm ngư trường riêng (offset nhỏ) để tránh dồn cụm
                let center_lat = (gnd_lat + jlat * 0.5).clamp(3.0, 22.5);
                let center_lon = (gnd_lon + jlon * 0.5).clamp(99.0, 122.0);
                let init_lat = (gnd_lat + jlat).clamp(3.0, 22.5);
                let init_lon = (gnd_lon + jlon).clamp(99.0, 122.0);
                let duration = rng.gen_range(20u32..80);
                let entry_angle = rng.gen_range(0.0_f64..std::f64::consts::TAU);
                let (sp, nav) = match fishing_style {
                    FishingStyle::Trawler => (rng.gen_range(1.5_f32..4.0), NavStatus::Fishing),
                    FishingStyle::Gillnet => (rng.gen_range(0.0_f32..0.5), NavStatus::Anchor),
                    FishingStyle::SquidBoat => (rng.gen_range(0.0_f32..0.3), NavStatus::Fishing),
                    FishingStyle::Patrol => unreachable!("Patrol remapped to Transit above"),
                };
                (
                    init_lat,
                    init_lon,
                    sp,
                    nav,
                    VesselPhase::Fishing {
                        center_lat,
                        center_lon,
                        loop_radius_deg: 0.08,
                        loop_angle: entry_angle,
                        duration_ticks: duration,
                        ticks_elapsed: 0,
                    },
                    ZoneType::Eez,
                )
            }

            // ── TransitToPort: vị trí ngẫu nhiên dọc tuyến ngư trường→cảng ───
            2 => {
                let progress: f64 = rng.gen_range(0.1_f64..0.9);
                let jlat: f64 = rng.gen_range(-initial_spread_deg * 0.3..initial_spread_deg * 0.3);
                let jlon: f64 = rng.gen_range(-initial_spread_deg * 0.3..initial_spread_deg * 0.3);
                let init_lat = gnd_lat + progress * (home_lat - gnd_lat) + jlat;
                let init_lon = gnd_lon + progress * (home_lon - gnd_lon) + jlon;
                let sp = transit_speed(rng);
                (
                    init_lat,
                    init_lon,
                    sp,
                    NavStatus::Underway,
                    VesselPhase::TransitToPort {
                        home_lat,
                        home_lon,
                        speed: sp,
                    },
                    ZoneType::Eez,
                )
            }

            // ── AtPort (30%) ────────────────────────────────────────────────────
            _ => {
                let start_ticks: u32 = rng.gen_range(0..30);
                (
                    home_lat,
                    home_lon,
                    0.0_f32,
                    NavStatus::Moored,
                    VesselPhase::AtPort {
                        duration_ticks: start_ticks,
                    },
                    ZoneType::TerritorialSea,
                )
            }
        };

        // Snap vị trí khởi đầu vào vùng nước ngay từ đầu, không chờ tick đầu tiên.
        let (lat, lon) = if !mask.is_water(lat, lon) {
            mask.snap_to_nearest_water(lat, lon)
        } else {
            (lat, lon)
        };

        let imo = match class {
            VesselClass::A => rng.gen_range(7_000_000u32..9_999_999),
            VesselClass::B => 0,
        };

        // Callsign Việt Nam (ITU prefix XV)
        let call_sign = format!(
            "XV{}{:04}",
            (b'A' + rng.gen_range(0u8..26)) as char,
            rng.gen_range(0u32..9999)
        );

        let vessel_name = match fishing_style {
            FishingStyle::Patrol => PATROL_NAMES[(index as usize) % PATROL_NAMES.len()].to_string(),
            _ => VESSEL_NAMES[(index as usize) % VESSEL_NAMES.len()].to_string(),
        };

        let draught = match ship_type {
            ShipType::Fishing => rng.gen_range(1.5_f32..4.0),
            ShipType::Patrol => rng.gen_range(2.0_f32..5.0),
        };

        let dest_idx = rng.gen_range(0..DESTINATIONS.len());

        VesselState {
            mmsi,
            class,
            ship_type,
            fishing_style,
            imo,
            vessel_name,
            call_sign,
            destination: DESTINATIONS[dest_idx].to_string(),
            draught,
            lat,
            lon,
            speed,
            course: rng.gen_range(0.0_f32..360.0),
            nav_status,
            phase,
            home_lat,
            home_lon,
            ground_idx,
            position_count: 0,
            prev_zone,
            drift_bearing: rng.gen_range(0.0_f64..std::f64::consts::TAU),
        }
    }

    /// Tàu vi phạm: Trawler Class B, ngư trường trong vùng cấm Vịnh Bắc Bộ.
    pub fn new_violator(rng: &mut impl Rng, mask: &WaterMask) -> Self {
        let (home_lat, home_lon) = {
            let (h, m) = VIOLATOR_HOME;
            if !mask.is_water(h, m) {
                mask.snap_to_nearest_water(h, m)
            } else {
                (h, m)
            }
        };
        let (gnd_lat, gnd_lon) = VIOLATOR_GROUND;

        let call_sign = format!(
            "XV{}{:04}",
            (b'A' + rng.gen_range(0u8..26)) as char,
            rng.gen_range(0u32..9999)
        );

        let transit_speed = rng.gen_range(8.0_f32..12.0);

        VesselState {
            mmsi: VIOLATOR_MMSI,
            class: VesselClass::B,
            ship_type: ShipType::Fishing,
            fishing_style: FishingStyle::Trawler,
            imo: 0,
            vessel_name: "TAU CA VI PHAM".to_string(),
            call_sign,
            destination: "VUNG TAU".to_string(),
            draught: rng.gen_range(1.5_f32..3.0),
            lat: home_lat,
            lon: home_lon,
            speed: transit_speed,
            course: 0.0,
            nav_status: NavStatus::Underway,
            phase: VesselPhase::TransitToGround {
                target_lat: gnd_lat,
                target_lon: gnd_lon,
                speed: transit_speed,
            },
            home_lat,
            home_lon,
            ground_idx: 0, // không dùng FISHING_GROUNDS
            position_count: 0,
            prev_zone: ZoneType::Eez,
            drift_bearing: 0.0, // violator là Trawler, không dùng drift_bearing
        }
    }

    /// Violator 2: Tàu đánh bắt ngoài EEZ (lon > 115°E → OpenSea).
    ///
    /// Dùng custom loop trong simulator.rs — không gọi tick()/snap_if_land().
    /// VesselState ở đây chỉ để gọi build_position_report() + build_static_reports().
    pub fn new_outside_eez_violator(rng: &mut impl Rng) -> Self {
        let call_sign = format!(
            "XV{}{:04}",
            (b'A' + rng.gen_range(0u8..26)) as char,
            rng.gen_range(0u32..9999)
        );
        VesselState {
            mmsi: VIOLATOR_OUTSIDE_EEZ_MMSI,
            class: VesselClass::B,
            ship_type: ShipType::Fishing,
            fishing_style: FishingStyle::Trawler,
            imo: 0,
            vessel_name: "TAU NGOAI EEZ".to_string(),
            call_sign,
            destination: "DA NANG".to_string(),
            draught: 2.5,
            lat: 15.5,
            lon: 117.0,
            speed: 2.5,
            course: 90.0,
            nav_status: NavStatus::Fishing,
            phase: VesselPhase::AtPort { duration_ticks: 0 }, // placeholder — không dùng
            home_lat: 16.12,
            home_lon: 108.38,
            ground_idx: 0,
            position_count: 0,
            prev_zone: ZoneType::OpenSea,
            drift_bearing: 0.0,
        }
    }

    /// Violator 3: Tàu tắt AIS giữa biển / nhảy vị trí đột ngột.
    ///
    /// Trawler Class B bình thường trong EEZ. Simulator sẽ thêm position jump
    /// mỗi N tick → implied_speed >> 45 kn → processor = position_quality=unreliable.
    pub fn new_ais_gap_violator(rng: &mut impl Rng, mask: &WaterMask) -> Self {
        let (home_lat, home_lon) = {
            let (h, m) = (20.5_f64, 107.0_f64); // ngoài khơi gần Hải Phòng
            if !mask.is_water(h, m) {
                mask.snap_to_nearest_water(h, m)
            } else {
                (h, m)
            }
        };
        let (gnd_lat, gnd_lon, _) = FISHING_GROUNDS[5]; // 14.5°N 111.0°E — Quảng Ngãi
        let transit_speed = rng.gen_range(8.0_f32..12.0);
        let call_sign = format!(
            "XV{}{:04}",
            (b'A' + rng.gen_range(0u8..26)) as char,
            rng.gen_range(0u32..9999)
        );
        VesselState {
            mmsi: VIOLATOR_AIS_GAP_MMSI,
            class: VesselClass::B,
            ship_type: ShipType::Fishing,
            fishing_style: FishingStyle::Trawler,
            imo: 0,
            vessel_name: "TAU TAT AIS".to_string(),
            call_sign,
            destination: "HAI PHONG".to_string(),
            draught: rng.gen_range(1.5_f32..3.0),
            lat: home_lat,
            lon: home_lon,
            speed: transit_speed,
            course: 180.0,
            nav_status: NavStatus::Underway,
            phase: VesselPhase::TransitToGround {
                target_lat: gnd_lat,
                target_lon: gnd_lon,
                speed: transit_speed,
            },
            home_lat,
            home_lon,
            ground_idx: 5,
            position_count: 0,
            prev_zone: ZoneType::Eez,
            drift_bearing: 0.0,
        }
    }

    // ── Tick (state machine step) ─────────────────────────────────────────────

    /// Một bước mô phỏng: cập nhật vị trí, chuyển phase, phát hiện vượt biên giới.
    /// Trả về `Some(ZoneEvent)` nếu tàu vừa vào/ra khỏi một vùng biển.
    pub fn tick(&mut self, rng: &mut impl Rng, mask: &WaterMask) -> Option<ZoneEvent> {
        let new_phase = self.step(rng);
        self.phase = new_phase;
        self.snap_if_land(mask);
        self.position_count += 1;

        // Phát hiện vượt biên giới vùng biển
        let current_zone = self.classify_zone();
        if current_zone != self.prev_zone {
            // Xác định event: entered vùng mới hay exited vùng cũ?
            // Ưu tiên "entered restricted" > "exited restricted"
            let (event, crossed_zone) = match (self.prev_zone, current_zone) {
                (_, ZoneType::Restricted) => ("entered", ZoneType::Restricted),
                (ZoneType::Restricted, z) => ("exited", z),
                (_, z) => ("entered", z),
            };
            self.prev_zone = current_zone;
            Some(ZoneEvent {
                event,
                zone_type: crossed_zone,
            })
        } else {
            None
        }
    }

    /// Tính phase tiếp theo và cập nhật lat/lon/speed/nav_status.
    /// Clone phase để tránh borrow conflict với self.
    fn step(&mut self, rng: &mut impl Rng) -> VesselPhase {
        let phase = self.phase.clone();
        match phase {
            // ── AtPort ───────────────────────────────────────────────────────
            VesselPhase::AtPort { mut duration_ticks } => {
                self.speed = 0.0;
                self.nav_status = NavStatus::Moored;

                if duration_ticks == 0 {
                    // Patrol: bỏ qua Fishing, chuyển thẳng sang TransitToGround
                    if self.fishing_style == FishingStyle::Patrol {
                        let (tgt_lat, tgt_lon, _) = FISHING_GROUNDS[self.ground_idx];
                        return VesselPhase::TransitToGround {
                            target_lat: tgt_lat,
                            target_lon: tgt_lon,
                            speed: rng.gen_range(15.0_f32..20.0),
                        };
                    }

                    // 30% xác suất đổi ngư trường — giữ cùng phía bờ với home port
                    if rng.gen_bool(0.3) {
                        self.ground_idx = pick_regional_ground_idx(self.home_lon, rng);
                    }

                    let (tgt_lat, tgt_lon, _) = if self.mmsi == VIOLATOR_MMSI {
                        let (a, b) = VIOLATOR_GROUND;
                        (a, b, "")
                    } else {
                        FISHING_GROUNDS[self.ground_idx]
                    };

                    let sp = match self.fishing_style {
                        FishingStyle::Patrol => rng.gen_range(15.0_f32..20.0),
                        _ => rng.gen_range(8.0_f32..12.0),
                    };

                    VesselPhase::TransitToGround {
                        target_lat: tgt_lat,
                        target_lon: tgt_lon,
                        speed: sp,
                    }
                } else {
                    duration_ticks -= 1;
                    VesselPhase::AtPort { duration_ticks }
                }
            }

            // ── TransitToGround ───────────────────────────────────────────────
            VesselPhase::TransitToGround {
                target_lat,
                target_lon,
                speed,
            } => {
                self.nav_status = NavStatus::Underway;
                self.speed = speed;

                let bearing = bearing_to(self.lat, self.lon, target_lat, target_lon);
                let noise: f64 = rng.gen_range(-8.0..8.0);
                let travel = (bearing + noise).rem_euclid(360.0);
                self.course = travel as f32;
                let course_rad = travel.to_radians();
                let dist = speed as f64 * KNOT_DEG_PER_TICK;
                self.lat += dist * course_rad.cos();
                self.lon += dist * course_rad.sin();

                // Patrol đến điểm tuần tra → quay về cảng ngay, không vào Fishing
                if self.fishing_style == FishingStyle::Patrol
                    && dist_deg(self.lat, self.lon, target_lat, target_lon) < 0.01
                {
                    return VesselPhase::TransitToPort {
                        home_lat: self.home_lat,
                        home_lon: self.home_lon,
                        speed: rng.gen_range(15.0_f32..20.0),
                    };
                }

                if dist_deg(self.lat, self.lon, target_lat, target_lon) < 0.01 {
                    let duration = rng.gen_range(40u32..120);
                    // Khởi tạo loop_angle từ vị trí hiện tại để vào vòng mượt, tránh jump 9 km
                    let entry_angle = (self.lat - target_lat).atan2(self.lon - target_lon);
                    VesselPhase::Fishing {
                        center_lat: target_lat,
                        center_lon: target_lon,
                        loop_radius_deg: 0.08,
                        loop_angle: entry_angle,
                        duration_ticks: duration,
                        ticks_elapsed: 0,
                    }
                } else {
                    VesselPhase::TransitToGround {
                        target_lat,
                        target_lon,
                        speed,
                    }
                }
            }

            // ── Fishing ───────────────────────────────────────────────────────
            VesselPhase::Fishing {
                center_lat,
                center_lon,
                loop_radius_deg,
                mut loop_angle,
                duration_ticks,
                mut ticks_elapsed,
            } => {
                match self.fishing_style {
                    FishingStyle::Trawler => {
                        // Chuyển động vòng tròn quanh center
                        self.lat = center_lat + loop_radius_deg * loop_angle.cos();
                        self.lon = center_lon + loop_radius_deg * loop_angle.sin();
                        loop_angle += 0.05;
                        self.nav_status = NavStatus::Fishing;
                        self.speed = rng.gen_range(1.5_f32..4.0);
                    }

                    FishingStyle::Gillnet => {
                        // 15% tick: di chuyển chậm kiểm tra lưới (RULE 2 trigger)
                        if rng.gen_bool(0.15) {
                            self.speed = rng.gen_range(0.5_f32..1.5);
                            self.nav_status = NavStatus::Undefined;
                            // Drift theo hướng hải lưu cố định (không scatter ngẫu nhiên)
                            let dist = self.speed as f64 * KNOT_DEG_PER_TICK;
                            self.lat += dist * self.drift_bearing.cos();
                            self.lon += dist * self.drift_bearing.sin();
                        } else {
                            // Đặt lưới tĩnh
                            self.speed = rng.gen_range(0.0_f32..0.5);
                            self.nav_status = if rng.gen_bool(0.5) {
                                NavStatus::Anchor
                            } else {
                                NavStatus::Moored
                            };
                        }
                    }

                    FishingStyle::SquidBoat => {
                        // Chu kỳ 40 tick: 20 tick ban đêm (câu mực), 20 tick ban ngày (nghỉ)
                        let is_night = (self.position_count / 20).is_multiple_of(2);
                        if is_night {
                            self.speed = rng.gen_range(0.0_f32..0.3);
                            self.nav_status = NavStatus::Fishing;
                        } else {
                            self.speed = 0.0;
                            self.nav_status = NavStatus::Moored;
                        }
                        // Drift rất nhỏ
                        let course_rad = (self.course as f64).to_radians();
                        let drift = self.speed as f64 * KNOT_DEG_PER_TICK;
                        self.lat += drift * course_rad.cos();
                        self.lon += drift * course_rad.sin();
                    }

                    FishingStyle::Patrol => {
                        // Tàu tuần tra không dừng lại — transit qua vùng
                        self.nav_status = NavStatus::Underway;
                        self.speed = rng.gen_range(15.0_f32..20.0);
                        let course_rad = (self.course as f64).to_radians();
                        let dist = self.speed as f64 * KNOT_DEG_PER_TICK;
                        self.lat += dist * course_rad.cos();
                        self.lon += dist * course_rad.sin();
                    }
                }

                ticks_elapsed += 1;

                if ticks_elapsed >= duration_ticks {
                    VesselPhase::TransitToPort {
                        home_lat: self.home_lat,
                        home_lon: self.home_lon,
                        speed: match self.fishing_style {
                            FishingStyle::Patrol => rng.gen_range(15.0_f32..20.0),
                            _ => rng.gen_range(8.0_f32..12.0),
                        },
                    }
                } else {
                    VesselPhase::Fishing {
                        center_lat,
                        center_lon,
                        loop_radius_deg,
                        loop_angle,
                        duration_ticks,
                        ticks_elapsed,
                    }
                }
            }

            // ── TransitToPort ─────────────────────────────────────────────────
            VesselPhase::TransitToPort {
                home_lat,
                home_lon,
                speed,
            } => {
                self.nav_status = NavStatus::Underway;
                self.speed = speed;

                let bearing = bearing_to(self.lat, self.lon, home_lat, home_lon);
                let noise: f64 = rng.gen_range(-8.0..8.0);
                let travel = (bearing + noise).rem_euclid(360.0);
                self.course = travel as f32;
                let course_rad = travel.to_radians();
                let dist = speed as f64 * KNOT_DEG_PER_TICK;
                self.lat += dist * course_rad.cos();
                self.lon += dist * course_rad.sin();

                if dist_deg(self.lat, self.lon, home_lat, home_lon) < 0.01 {
                    VesselPhase::AtPort {
                        duration_ticks: rng.gen_range(10u32..30),
                    }
                } else {
                    VesselPhase::TransitToPort {
                        home_lat,
                        home_lon,
                        speed,
                    }
                }
            }
        }
    }

    // ── Water-mask snapping ──────────────────────────────────────────────────

    /// Snap self.lat/lon to the nearest water cell when the vessel drifts onto land.
    /// Violator is treated the same — restricted zone (Vịnh Bắc Bộ) is all water,
    /// so snapping never pulls it out of the restricted zone.
    fn snap_if_land(&mut self, mask: &WaterMask) {
        if !mask.is_water(self.lat, self.lon) {
            let (lat, lon) = mask.snap_to_nearest_water(self.lat, self.lon);
            self.lat = lat;
            self.lon = lon;
        }
    }

    // ── Message builders ─────────────────────────────────────────────────────

    pub fn build_position_report(&self) -> Result<(String, u8), serde_json::Error> {
        let ts = current_timestamp();
        let sent_at = if crate::bench_metrics::bench_mode_enabled() {
            Some(ts.clone())
        } else {
            None
        };
        match self.class {
            VesselClass::A => {
                let msg = PositionReportA {
                    msg_type: 1,
                    mmsi: self.mmsi,
                    timestamp: ts,
                    sent_at_utc: sent_at,
                    lat: round5(self.lat),
                    lon: round5(self.lon),
                    speed: round1(self.speed),
                    course: round1(self.course),
                    heading: self.course as u16,
                    nav_status: self.nav_status.as_u8(),
                };
                Ok((serde_json::to_string(&msg)?, 1))
            }
            VesselClass::B => {
                let msg = PositionReportB {
                    msg_type: 18,
                    mmsi: self.mmsi,
                    timestamp: ts,
                    sent_at_utc: sent_at,
                    lat: round5(self.lat),
                    lon: round5(self.lon),
                    speed: round1(self.speed),
                    course: round1(self.course),
                    heading: self.course as u16,
                    nav_status: self.nav_status.as_u8(),
                };
                Ok((serde_json::to_string(&msg)?, 18))
            }
        }
    }

    pub fn build_static_reports(&self) -> Vec<(String, u8)> {
        let ts = current_timestamp();
        let mut out = Vec::new();
        match self.class {
            VesselClass::A => {
                let msg = StaticVoyageData {
                    msg_type: 5,
                    mmsi: self.mmsi,
                    timestamp: ts,
                    imo: self.imo,
                    call_sign: self.call_sign.clone(),
                    vessel_name: self.vessel_name.clone(),
                    ship_type: self.ship_type.as_u8(),
                    destination: self.destination.clone(),
                    draught: self.draught,
                    eta: "00-00T00:00".to_string(),
                };
                if let Ok(j) = serde_json::to_string(&msg) {
                    out.push((j, 5u8));
                }
            }
            VesselClass::B => {
                let part_a = StaticDataBPartA {
                    msg_type: 24,
                    part: 0,
                    mmsi: self.mmsi,
                    timestamp: ts.clone(),
                    vessel_name: self.vessel_name.clone(),
                };
                if let Ok(j) = serde_json::to_string(&part_a) {
                    out.push((j, 24u8));
                }
                let part_b = StaticDataBPartB {
                    msg_type: 24,
                    part: 1,
                    mmsi: self.mmsi,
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

    /// Đến lịch gửi static report?
    pub fn should_send_static(&self) -> bool {
        self.position_count > 0
            && self
                .position_count
                .is_multiple_of(self.static_report_interval())
    }

    /// Khoảng cách giữa hai lần gửi position report (ms).
    /// AtPort Class B: giảm xuống 180s (1/6 tần suất bình thường).
    pub fn send_interval_ms(&self) -> u64 {
        match self.class {
            VesselClass::B => match &self.phase {
                VesselPhase::AtPort { .. } => 180_000,
                _ => 30_000,
            },
            VesselClass::A => match self.nav_status {
                NavStatus::Underway | NavStatus::Fishing => 10_000,
                _ => 180_000,
            },
        }
    }

    /// Số ticks giữa các lần gửi static report (~6 phút AIS).
    fn static_report_interval(&self) -> u32 {
        match self.class {
            VesselClass::A => 36,
            VesselClass::B => 12,
        }
    }

    /// Label ngắn cho logging
    pub fn style_label(&self) -> &'static str {
        match self.fishing_style {
            FishingStyle::Trawler => "Trawler",
            FishingStyle::Gillnet => "Gillnet",
            FishingStyle::SquidBoat => "SquidBoat",
            FishingStyle::Patrol => "Patrol",
        }
    }

    /// Phân loại vùng biển hiện tại theo vị trí tàu.
    /// Ưu tiên Restricted > TerritorialSea > Eez > OpenSea.
    /// Xấp xỉ phẳng — khớp với cách zones.py phân loại H3 hex (không cần shapefile).
    ///
    /// TerritorialSea: ≤ 0.22° (≈ 24km ≈ 13nm) từ đường cơ sở ven bờ VN.
    /// Eez: trong bbox Biển Đông VN (lon 99–115°E, lat 3–23°N).
    pub fn classify_zone(&self) -> ZoneType {
        // 1. Vùng cấm (ưu tiên cao nhất)
        if self.lat >= RESTR_LAT_MIN
            && self.lat <= RESTR_LAT_MAX
            && self.lon >= RESTR_LON_MIN
            && self.lon <= RESTR_LON_MAX
        {
            return ZoneType::Restricted;
        }

        // 2. TerritorialSea — xấp xỉ: lon < 108.5°E và trong bbox VN
        if self.lat >= 8.0 && self.lat <= 23.0 && self.lon >= 99.0 && self.lon < 108.5 {
            return ZoneType::TerritorialSea;
        }

        // 3. EEZ — trong vùng biển Việt Nam (zones.py SEA_EXTENT)
        if self.lat >= 3.0 && self.lat <= 23.0 && self.lon >= 99.0 && self.lon <= 115.0 {
            return ZoneType::Eez;
        }

        ZoneType::OpenSea
    }

    /// Tạo ZoneAlert JSON để gửi qua TCP khi phát hiện vượt biên giới.
    pub fn build_zone_alert(&self, event: &ZoneEvent) -> Option<String> {
        let msg = ZoneAlert {
            msg_type: 99,
            mmsi: self.mmsi,
            timestamp: current_timestamp(),
            lat: round5(self.lat),
            lon: round5(self.lon),
            event: event.event.to_string(),
            zone_type: event.zone_type.as_str().to_string(),
        };
        serde_json::to_string(&msg).ok()
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// HELPERS
// ─────────────────────────────────────────────────────────────────────────────

/// Pick a fishing ground index on the same coastal side as the home port.
/// lon < 106°E = Gulf of Thailand (west); lon >= 106°E = South China Sea (east).
/// Prevents cross-peninsula transit paths that would route vessels over land.
fn pick_regional_ground_idx(home_lon: f64, rng: &mut impl Rng) -> usize {
    let port_is_west = home_lon < 106.0;
    let valid: Vec<usize> = FISHING_GROUNDS
        .iter()
        .enumerate()
        .filter(|(_, g)| (g.1 < 106.0) == port_is_west)
        .map(|(i, _)| i)
        .collect();
    if valid.is_empty() {
        rng.gen_range(0..FISHING_GROUNDS.len())
    } else {
        valid[rng.gen_range(0..valid.len())]
    }
}

/// Bearing từ (from_lat, from_lon) đến (to_lat, to_lon) — flat-earth, trả về độ [0, 360)
fn bearing_to(from_lat: f64, from_lon: f64, to_lat: f64, to_lon: f64) -> f64 {
    let dlat = to_lat - from_lat;
    let dlon = to_lon - from_lon;
    dlon.atan2(dlat).to_degrees().rem_euclid(360.0)
}

/// Khoảng cách Euclidean giữa 2 điểm (đơn vị độ)
fn dist_deg(lat1: f64, lon1: f64, lat2: f64, lon2: f64) -> f64 {
    let dlat = lat1 - lat2;
    let dlon = lon1 - lon2;
    (dlat * dlat + dlon * dlon).sqrt()
}

pub fn round5(v: f64) -> f64 {
    (v * 100_000.0).round() / 100_000.0
}
pub fn round1(v: f32) -> f32 {
    (v * 10.0).round() / 10.0
}

pub fn current_timestamp() -> String {
    Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string()
}
