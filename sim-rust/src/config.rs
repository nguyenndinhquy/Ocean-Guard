// config.rs — Hằng số cấu hình simulator
// Biên giới địa lý dựa theo dashboard/zones.py (UNCLOS, Marine Regions data):
//   SEA_EXTENT: lon 99–122°E, lat 3–22.5°N  (Biển Đông + Vịnh Bắc Bộ + Vịnh TL)
//   UNCLOS phân loại: nội thủy → lãnh hải (12nm) → tiếp giáp (24nm) → EEZ (200nm)
//
// Ngư trường: nằm trong vùng EEZ Việt Nam (12–200 hải lý).
// Cảng cá: nội thủy / lãnh hải (≤12 hải lý tính từ đường cơ sở).
// Vùng cấm Vịnh Bắc Bộ: vùng chồng lấn EEZ Việt Nam–Trung Quốc → restricted zone.
// =============================================================================

/// Địa chỉ TCP server mặc định (processor-py)
pub const DEFAULT_SERVER_ADDR: &str = "127.0.0.1:5000";

/// Số tàu giả lập mặc định — 500 đủ tải demo thực tế (máy 24 GB RAM)
pub const DEFAULT_VESSEL_COUNT: u32 = 500;

/// Exponential back-off: base 1s, cap 30s (wire-protocol.md § Reconnection)
pub const RECONNECT_BASE_SECS: u64 = 1;
pub const RECONNECT_CAP_SECS: u64 = 30;

// ─────────────────────────────────────────────────────────────────────────────
// VÙNG HOẠT ĐỘNG — bao phủ toàn bộ vùng biển Việt Nam
// Căn chỉnh với zones.py SEA_EXTENT: lon 99–122°E, lat 3–22.5°N
// Giới hạn thực tế: khu vực tàu cá Việt Nam hoạt động chính (không transit xa)
// ─────────────────────────────────────────────────────────────────────────────
#[allow(dead_code)]
pub const LAT_MIN: f64 = 7.0;
#[allow(dead_code)]
pub const LAT_MAX: f64 = 17.0;
#[allow(dead_code)]
pub const LON_MIN: f64 = 103.0;
#[allow(dead_code)]
pub const LON_MAX: f64 = 114.0;

// ─────────────────────────────────────────────────────────────────────────────
// NGƯ TRƯỜNG (trong EEZ Việt Nam — zone_type = "eez")
// Toạ độ xác minh nằm trong vùng EEZ theo dữ liệu eez_v12.gpkg của zones.py
// zones.py: build_zone_hex_df() sẽ phân loại H3 hex tại các vị trí này = "eez"
// ─────────────────────────────────────────────────────────────────────────────
/// (lat, lon, tên) — tất cả nằm trong EEZ Việt Nam
pub const FISHING_GROUNDS: &[(f64, f64, &str)] = &[
    (8.8, 107.0, "Ngu truong Con Dao"),       // EEZ — Đông Nam Bộ
    (10.5, 108.8, "Ngu truong Binh Thuan"),   // EEZ — Bình Thuận
    (12.5, 109.5, "Ngu truong Nam Trung Bo"), // EEZ — Khánh Hoà
    (9.5, 104.0, "Ngu truong Kien Giang"),    // EEZ — Vịnh Thái Lan
    (10.0, 107.5, "Ngu truong Vung Tau"),     // EEZ — Bà Rịa–Vũng Tàu
    (14.5, 111.0, "Ngu truong Quang Ngai"),   // EEZ — Quảng Ngãi (gần Hoàng Sa)
];

// ─────────────────────────────────────────────────────────────────────────────
// ĐIỂM NEO / LUỒNG NGOÀI KHƠI GẦN CẢNG
//
// Không dùng đúng tọa độ cảng trên đất liền, vì dashboard vẽ AIS position report
// như vị trí tàu trên mặt nước. Các điểm dưới đây được đẩy ra vùng nước ven bờ
// gần cảng tương ứng để tàu AtPort/Moored không xuất hiện trên đất.
// ─────────────────────────────────────────────────────────────────────────────
/// (lat, lon, tên cảng gần nhất)
pub const HOME_PORTS: &[(f64, f64, &str)] = &[
    (10.25, 107.24, "Vung Tau"),   // ngoài khơi Vũng Tàu
    (9.98, 104.86, "Rach Gia"),    // vùng nước phía Tây Rạch Giá
    (10.78, 108.34, "Phan Thiet"), // ngoài khơi Phan Thiết
    (8.52, 104.92, "Ca Mau"),      // vùng nước Nam/Tây Nam Cà Mau
    (16.12, 108.38, "Da Nang"),    // ngoài khơi Đà Nẵng
    (13.70, 109.36, "Quy Nhon"),   // ngoài khơi Quy Nhơn
];

// ─────────────────────────────────────────────────────────────────────────────
// VIOLATOR 1 — SCRIPTED (MMSI 574000099)
//
// Vùng cấm: Vịnh Bắc Bộ — vùng chồng lấn EEZ Việt Nam–Trung Quốc.
// Theo zones.py, build_zone_hex_df() phân loại hex ở tọa độ này = "eez"
// nhưng processor đánh dấu thêm is_restricted=True dựa trên polygon riêng.
// Biên giới khớp với Hiệp định phân định VBB 2000 (109.5°E là đường phân định).
// ─────────────────────────────────────────────────────────────────────────────
pub const VIOLATOR_MMSI: u32 = 574_000_099;

/// Vùng cấm khai thác — Vịnh Bắc Bộ (ngoài khơi, tránh bán đảo Lôi Châu)
pub const RESTR_LAT_MIN: f64 = 20.0;
pub const RESTR_LAT_MAX: f64 = 21.1;
pub const RESTR_LON_MIN: f64 = 108.7;
pub const RESTR_LON_MAX: f64 = 109.45;

/// Điểm xuất phát của violator — Vịnh Bắc Bộ, phía Tây Nam vùng cấm.
/// Toạ độ xác minh nằm trong water mask res-7 (tâm H3 cell).
pub const VIOLATOR_HOME: (f64, f64) = (20.2799, 108.2417);

/// Ngư trường mục tiêu của violator (giữa vùng cấm, ngoài khơi Vịnh Bắc Bộ)
pub const VIOLATOR_GROUND: (f64, f64) = (20.55, 109.15);

// ─────────────────────────────────────────────────────────────────────────────
// VIOLATOR 2 — TÀU NGOÀI EEZ (MMSI 574000098)
//
// Đánh bắt ở lon > 115°E → classify_zone() = OpenSea →
// processor đánh dấu is_outside_zone=true khi H3 cell không nằm trong water_cells.
// ─────────────────────────────────────────────────────────────────────────────
pub const VIOLATOR_OUTSIDE_EEZ_MMSI: u32 = 574_000_098;

// ─────────────────────────────────────────────────────────────────────────────
// VIOLATOR 3 — TÀU TẮT AIS / NHẢY VỊ TRÍ (MMSI 574000097)
//
// Tàu bình thường trong EEZ, cứ mỗi JUMP_EVERY tick thì nhảy vị trí ~3°.
// implied_speed >> MAX_REASONABLE_SPEED_KN (45 kn) →
// processor đánh dấu position_quality=unreliable.
// ─────────────────────────────────────────────────────────────────────────────
pub const VIOLATOR_AIS_GAP_MMSI: u32 = 574_000_097;

// ─────────────────────────────────────────────────────────────────────────────
// CHUYỂN ĐỘNG
// ─────────────────────────────────────────────────────────────────────────────

/// 1 knot trong 1 tick (30s Class B) tính theo độ kinh/vĩ (flat-earth).
/// 1 knot = 1.852 km/h. Trong 30s: 1.852×30/3600 ≈ 0.01543 km.
/// 1° ≈ 111 km → 0.01543/111 ≈ 0.000139°/knot/tick.
pub const KNOT_DEG_PER_TICK: f64 = 0.000_14;

// ─────────────────────────────────────────────────────────────────────────────
// KHỞI TẠO PHÂN TÁN ĐỘI TÀU
// ─────────────────────────────────────────────────────────────────────────────

/// Tỉ lệ tàu bắt đầu ngoài biển (không phải ở cảng) khi simulator khởi động.
/// Override bằng env var START_AT_SEA_RATIO (0.0–1.0).
pub const DEFAULT_START_AT_SEA_RATIO: f64 = 0.7;

/// Bán kính jitter ngẫu nhiên quanh ngư trường khi tàu bắt đầu ở pha Fishing (độ).
/// Override bằng env var INITIAL_SPREAD_DEG.
pub const DEFAULT_INITIAL_SPREAD_DEG: f64 = 0.5;

/// Hệ số tốc độ gửi tick: 1.0 = bình thường (30s Class B), 0.2 = ~6s (demo nhanh).
/// Override bằng env var TICK_INTERVAL_SCALE (clamp 0.05–2.0).
pub const DEFAULT_TICK_INTERVAL_SCALE: f64 = 1.0;

/// Đường dẫn mặc định đến vietnam_vessels.csv (tương đối từ thư mục sim-rust/).
/// Override bằng env var VESSELS_CSV_PATH.
pub const DEFAULT_VESSELS_CSV_PATH: &str = "../data/seeds/vietnam_vessels.csv";
