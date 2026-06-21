// =============================================================================
// Ocean Guard — AIS Vessel Simulator (Rust)
// =============================================================================
// Data flow: sim-rust →(TCP :5000)→ processor-py → DuckDB → dashboard
//
// AIS message types:
//   Type  1 — Position Report Class A      (Patrol / Coast Guard)
//   Type  5 — Static & Voyage Related Data (Class A, mỗi 6 phút)
//   Type 18 — Standard Class B Position    (tàu cá)
//   Type 24 — Class B Static Data          (tàu cá, mỗi 6 phút)
//
// Fleet composition (VESSEL_COUNT tàu, 95% tàu cá + 5% tuần tra):
//   55% Trawler   — Class B, vòng zigzag 2–4 knots, nav=7
//   30% Gillnet   — Class B, đặt lưới tĩnh + kiểm tra lưới chậm, nav=1/5/15
//   10% SquidBoat — Class B, hoạt động ban đêm, nav=7 khi câu mực
//    5% Patrol    — Class A, transit 15–20 knots, nav=0 (giám sát)
// =============================================================================

mod bench_metrics;
mod config;
mod messages;
mod scenario;
mod simulator;
mod vessel;
mod water_mask;

use config::{
    DEFAULT_INITIAL_SPREAD_DEG, DEFAULT_SERVER_ADDR, DEFAULT_START_AT_SEA_RATIO,
    DEFAULT_TICK_INTERVAL_SCALE, DEFAULT_VESSELS_CSV_PATH, DEFAULT_VESSEL_COUNT,
    VIOLATOR_AIS_GAP_MMSI, VIOLATOR_MMSI, VIOLATOR_OUTSIDE_EEZ_MMSI,
};
use log::{error, info};
use rand::{rngs::StdRng, seq::SliceRandom, SeedableRng};
use simulator::{
    simulate_ais_gap_vessel, simulate_outside_eez_vessel, simulate_vessel, simulate_violator_vessel,
};
use std::collections::HashSet;
use std::env;
use std::io::BufRead;
use std::sync::Arc;
use water_mask::WaterMask;

/// Khởi tạo logging: ghi đồng thời ra stderr (terminal) và file simulator.log.
/// Level mặc định là INFO, ghi đè qua biến môi trường RUST_LOG.
fn setup_logging(log_file: &str) -> Result<(), Box<dyn std::error::Error>> {
    if let Some(parent) = std::path::Path::new(log_file).parent() {
        std::fs::create_dir_all(parent)?;
    }
    let level = env::var("RUST_LOG")
        .ok()
        .and_then(|s| s.parse().ok())
        .unwrap_or(log::LevelFilter::Info);

    fern::Dispatch::new()
        .format(|out, message, record| {
            out.finish(format_args!(
                "{} [{:<5}] {}",
                chrono::Local::now().format("%Y-%m-%d %H:%M:%S"),
                record.level(),
                message
            ))
        })
        .level(level)
        .chain(std::io::stderr())
        .chain(fern::log_file(log_file)?)
        .apply()?;
    Ok(())
}

/// Đọc CSV, deduplicate MMSI (first occurrence per line), loại các violator MMSI, shuffle bằng seed.
/// Trả Vec rỗng nếu file không đọc được → caller fallback về MMSI sequential.
fn load_mmsi_from_csv(path: &str, exclude_mmsis: &[u32], seed: u64) -> Vec<u32> {
    let file = match std::fs::File::open(path) {
        Ok(f) => f,
        Err(e) => {
            info!(
                "CSV seed not found at '{}' ({}) — using sequential MMSIs",
                path, e
            );
            return Vec::new();
        }
    };
    let reader = std::io::BufReader::new(file);
    let mut lines = reader.lines();
    let _ = lines.next(); // skip header

    let mut seen: HashSet<u32> = HashSet::new();
    let mut mmsis: Vec<u32> = Vec::new();
    for line in lines.map_while(Result::ok) {
        // CSV header: " mmsi,year,..." — trim leading space on first column
        let mut parts = line.splitn(3, ',');
        let mmsi_str = parts.next().unwrap_or("").trim();
        if let Ok(mmsi) = mmsi_str.parse::<u32>() {
            if !exclude_mmsis.contains(&mmsi) && seen.insert(mmsi) {
                mmsis.push(mmsi);
            }
        }
    }

    let mut rng = StdRng::seed_from_u64(seed);
    mmsis.shuffle(&mut rng);
    info!(
        "CSV seed: {} unique MMSIs loaded from '{}' (seed={})",
        mmsis.len(),
        path,
        seed
    );
    mmsis
}

#[tokio::main]
async fn main() {
    if let Err(e) = setup_logging("../logs/simulator/sim.log") {
        eprintln!(
            "[warn] Logging setup failed: {} — falling back to stderr only",
            e
        );
        env_logger::init();
    }

    let server_addr = env::var("SERVER_ADDR").unwrap_or_else(|_| DEFAULT_SERVER_ADDR.to_string());
    let vessel_count: u32 = env::var("VESSEL_COUNT")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(DEFAULT_VESSEL_COUNT);
    let seed: u64 = env::var("SIM_SEED")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(42);
    let start_at_sea_ratio: f64 = env::var("START_AT_SEA_RATIO")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(DEFAULT_START_AT_SEA_RATIO)
        .clamp(0.0, 1.0);
    let initial_spread_deg: f64 = env::var("INITIAL_SPREAD_DEG")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(DEFAULT_INITIAL_SPREAD_DEG)
        .clamp(0.05, 2.0);
    let tick_interval_scale: f64 = env::var("TICK_INTERVAL_SCALE")
        .ok()
        .and_then(|v| v.parse::<f64>().ok())
        .map(|v| v.clamp(0.001, 2.0))
        .unwrap_or(DEFAULT_TICK_INTERVAL_SCALE);

    // ── Scenario mode (SIM_MODE=scenario) ────────────────────────────────────
    let sim_mode = env::var("SIM_MODE").unwrap_or_else(|_| "random".to_string());
    if sim_mode == "scenario" {
        let scenario_file = env::var("SCENARIO_FILE")
            .unwrap_or_else(|_| "scenarios/restricted_fishing.json".to_string());
        let gt_out = env::var("GROUND_TRUTH_OUT")
            .unwrap_or_else(|_| "../logs/ground-truth/ground_truth.jsonl".to_string());
        let sim_start = env::var("SIM_START_TIME").ok();
        info!(
            "=== Scenario Mode ===\n\
             Scenario file  : {}\n\
             Ground truth   : {}\n\
             Server         : {}\n\
             Tick scale     : {:.2}x",
            scenario_file, gt_out, server_addr, tick_interval_scale
        );
        scenario::run_scenario(
            scenario_file,
            gt_out,
            server_addr,
            tick_interval_scale,
            sim_start,
        )
        .await;
        return;
    }

    // Load water mask — try multiple candidate paths so the simulator works
    // whether launched from `sim-rust/` (cargo run) or from the repo root.
    let mask_path = env::var("WATER_MASK_PATH").unwrap_or_else(|_| {
        let candidates = [
            "../data/seeds/vietnam_water_h3_res9.json", // run from sim-rust/
            "data/seeds/vietnam_water_h3_res9.json",    // run from repo root
        ];
        candidates
            .iter()
            .find(|p| std::path::Path::new(p).exists())
            .copied()
            .unwrap_or(candidates[0])
            .to_string()
    });
    let mask = Arc::new(WaterMask::load(&mask_path));
    if mask.is_empty() {
        info!("Water mask: disabled (file not found) — vessels not snapped to water");
    } else {
        info!(
            "Water mask: {} H3 res-9 cells loaded ({})",
            mask.len(),
            mask_path
        );
    }

    // Load MMSI pool từ CSV (deterministic với SIM_SEED, fallback sequential nếu CSV lỗi)
    let csv_path =
        env::var("VESSELS_CSV_PATH").unwrap_or_else(|_| DEFAULT_VESSELS_CSV_PATH.to_string());
    let violator_mmsis = [
        VIOLATOR_MMSI,
        VIOLATOR_OUTSIDE_EEZ_MMSI,
        VIOLATOR_AIS_GAP_MMSI,
    ];
    let mmsi_pool = load_mmsi_from_csv(&csv_path, &violator_mmsis, seed);

    info!(
        "=== Ocean Guard AIS Simulator ===\n\
         Target         : {}\n\
         Vessels        : {} random + 3 violators\n\
         Violators      : V1={}(vùng cấm) V2={}(ngoài EEZ) V3={}(AIS gap)\n\
         Seed           : {} (set SIM_SEED=<n> for reproducible runs)\n\
         AtSea ratio    : {:.2} (START_AT_SEA_RATIO)\n\
         Spread deg     : {:.2} (INITIAL_SPREAD_DEG)\n\
         Tick scale     : {:.2}x (TICK_INTERVAL_SCALE)\n\
         Fleet          : 55% Trawler | 30% Gillnet | 10% SquidBoat | 5% Patrol\n\
         Types          : 1 (Pos A), 5 (Static A), 18 (Pos B), 24 (Static B)",
        server_addr,
        vessel_count,
        VIOLATOR_MMSI,
        VIOLATOR_OUTSIDE_EEZ_MMSI,
        VIOLATOR_AIS_GAP_MMSI,
        seed,
        start_at_sea_ratio,
        initial_spread_deg,
        tick_interval_scale
    );

    let _bench_metrics = bench_metrics::spawn_metrics_writer();

    // Spawn 1 Tokio task cho mỗi tàu — dùng MMSI thật từ CSV nếu có, fallback sequential
    let mut handles = Vec::new();
    for i in 1..=vessel_count {
        let candidate = mmsi_pool
            .get((i - 1) as usize)
            .copied()
            .unwrap_or(574_000_000 + i);
        // Skip tất cả violator MMSI (CSV pool đã lọc; fallback sequential cần guard)
        let mmsi: u32 = {
            let mut m = candidate;
            while m == VIOLATOR_MMSI || m == VIOLATOR_OUTSIDE_EEZ_MMSI || m == VIOLATOR_AIS_GAP_MMSI
            {
                m += 1;
            }
            m
        };
        let addr = server_addr.clone();
        handles.push(tokio::spawn(simulate_vessel(
            mmsi,
            i - 1,
            addr,
            seed,
            start_at_sea_ratio,
            initial_spread_deg,
            tick_interval_scale,
            Arc::clone(&mask),
        )));
    }

    // Violator 1 — đánh bắt trong vùng cấm Vịnh Bắc Bộ
    handles.push(tokio::spawn(simulate_violator_vessel(
        server_addr.clone(),
        seed,
        tick_interval_scale,
        Arc::clone(&mask),
    )));

    // Violator 2 — đánh bắt ngoài EEZ (lon > 115°E → is_outside_zone=true)
    handles.push(tokio::spawn(simulate_outside_eez_vessel(
        server_addr.clone(),
        seed,
        tick_interval_scale,
        Arc::clone(&mask),
    )));

    // Violator 3 — tắt AIS / nhảy vị trí đột ngột (position_quality=unreliable)
    handles.push(tokio::spawn(simulate_ais_gap_vessel(
        server_addr.clone(),
        seed,
        tick_interval_scale,
        Arc::clone(&mask),
    )));

    let abort_handles: Vec<_> = handles.iter().map(|h| h.abort_handle()).collect();

    tokio::select! {
        _ = tokio::signal::ctrl_c() => {
            info!("=== Ctrl+C — shutting down Ocean Guard gracefully ===");
            for ah in abort_handles {
                ah.abort();
            }
        }
        _ = async move {
            for handle in handles {
                if let Err(e) = handle.await {
                    if !e.is_cancelled() {
                        error!("Vessel task panicked: {:?}", e);
                    }
                }
            }
        } => {}
    }
}
