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

mod config;
mod messages;
mod simulator;
mod vessel;
mod water_mask;

use config::{
    DEFAULT_INITIAL_SPREAD_DEG, DEFAULT_SERVER_ADDR, DEFAULT_START_AT_SEA_RATIO,
    DEFAULT_TICK_INTERVAL_SCALE, DEFAULT_VESSEL_COUNT, VIOLATOR_MMSI,
};
use log::{error, info};
use simulator::{simulate_vessel, simulate_violator_vessel};
use std::env;
use std::sync::Arc;
use water_mask::WaterMask;

#[tokio::main]
async fn main() {
    env_logger::init();

    let server_addr = env::var("SERVER_ADDR")
        .unwrap_or_else(|_| DEFAULT_SERVER_ADDR.to_string());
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
        .map(|v| v.clamp(0.05, 2.0))
        .unwrap_or(DEFAULT_TICK_INTERVAL_SCALE);

    // Load water mask (../data/seeds/ relative to sim-rust/ working dir)
    let mask_path = env::var("WATER_MASK_PATH")
        .unwrap_or_else(|_| "../data/seeds/vietnam_water_h3_res7.json".to_string());
    let mask = Arc::new(WaterMask::load(&mask_path));
    if mask.is_empty() {
        info!("Water mask: disabled (file not found) — vessels not snapped to water");
    } else {
        info!("Water mask: {} H3 res-7 cells loaded ({})", mask.len(), mask_path);
    }

    info!(
        "=== Ocean Guard AIS Simulator ===\n\
         Target         : {}\n\
         Vessels        : {} + 1 violator (MMSI={})\n\
         Seed           : {} (set SIM_SEED=<n> for reproducible runs)\n\
         AtSea ratio    : {:.2} (START_AT_SEA_RATIO)\n\
         Spread deg     : {:.2} (INITIAL_SPREAD_DEG)\n\
         Tick scale     : {:.2}x (TICK_INTERVAL_SCALE)\n\
         Fleet          : 55% Trawler | 30% Gillnet | 10% SquidBoat | 5% Patrol\n\
         Types          : 1 (Pos A), 5 (Static A), 18 (Pos B), 24 (Static B)",
        server_addr, vessel_count, VIOLATOR_MMSI, seed,
        start_at_sea_ratio, initial_spread_deg, tick_interval_scale
    );

    // Spawn 1 Tokio task cho mỗi tàu (MMSI prefix 574 = VN, ITU)
    let mut handles = Vec::new();
    for i in 1..=vessel_count {
        let mmsi = 574_000_000 + i;
        let addr = server_addr.clone();
        handles.push(tokio::spawn(simulate_vessel(
            mmsi, i - 1, addr, seed,
            start_at_sea_ratio, initial_spread_deg, tick_interval_scale,
            Arc::clone(&mask),
        )));
    }

    // Violator scripted — kiểm tra e2e violation detection
    handles.push(tokio::spawn(simulate_violator_vessel(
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
