// =============================================================================
// simulator.rs — Async Tokio tasks per vessel
//
// simulate_vessel      : task thông thường (1 tàu, 1 task)
// simulate_violator_vessel : task riêng cho violator scripted MMSI 574000099
// write_line           : ghi JSON Line lên TcpStream
// =============================================================================

use crate::config::{RECONNECT_BASE_SECS, RECONNECT_CAP_SECS};
use crate::vessel::VesselState;
use crate::water_mask::WaterMask;
use log::{error, info, warn};
use rand::{rngs::StdRng, SeedableRng};
use std::sync::Arc;
use std::time::Duration;
use tokio::io::AsyncWriteExt;
use tokio::net::TcpStream;
use tokio::time::sleep;

// ─────────────────────────────────────────────────────────────────────────────
// SIMULATE VESSEL
// ─────────────────────────────────────────────────────────────────────────────

#[allow(clippy::too_many_arguments)]
pub async fn simulate_vessel(
    mmsi: u32,
    vessel_index: u32,
    server_addr: String,
    seed: u64,
    start_at_sea_ratio: f64,
    initial_spread_deg: f64,
    tick_interval_scale: f64,
    mask: Arc<WaterMask>,
) {
    // Seed XOR mmsi → mỗi tàu có bộ ngẫu nhiên riêng, reproducible
    let mut rng = StdRng::seed_from_u64(seed ^ mmsi as u64);
    let mut state = VesselState::new(
        mmsi,
        vessel_index,
        &mut rng,
        start_at_sea_ratio,
        initial_spread_deg,
        &mask,
    );
    let mut backoff_secs = RECONNECT_BASE_SECS;

    info!(
        "Vessel MMSI={} style={} class={} name='{}' callsign={} home=({:.3},{:.3})",
        mmsi,
        state.style_label(),
        match state.class {
            crate::vessel::VesselClass::A => "A",
            crate::vessel::VesselClass::B => "B",
        },
        state.vessel_name,
        state.call_sign,
        state.home_lat,
        state.home_lon,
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
        'send: loop {
            let zone_event = state.tick(&mut rng, &mask);

            let interval_ms = state.send_interval_ms();

            // Gửi position report (Type 1 hoặc Type 18)
            let (pos_json, pos_type) = match state.build_position_report() {
                Ok(pair) => pair,
                Err(e) => {
                    error!("MMSI={} serialisation error: {}", mmsi, e);
                    break 'send;
                }
            };
            if let Err(e) = write_line(&mut stream, &pos_json).await {
                warn!(
                    "MMSI={} [Type {}] write error: {} — reconnecting",
                    mmsi, pos_type, e
                );
                break 'send;
            }
            info!(
                "MMSI={} [Type {:2}] {} lat={:.5} lon={:.5} spd={:.1} nav={}",
                mmsi,
                pos_type,
                state.style_label(),
                state.lat,
                state.lon,
                state.speed,
                state.nav_status.as_u8()
            );

            // Phát hiện vượt biên giới vùng biển → gửi ZoneAlert ngay lập tức
            if let Some(ref ze) = zone_event {
                warn!(
                    "MMSI={} zone boundary crossed: {} {} at ({:.5},{:.5})",
                    mmsi,
                    ze.event,
                    ze.zone_type.as_str(),
                    state.lat,
                    state.lon
                );
                if let Some(alert_json) = state.build_zone_alert(ze) {
                    if let Err(e) = write_line(&mut stream, &alert_json).await {
                        warn!("MMSI={} zone alert write error: {} — reconnecting", mmsi, e);
                        break 'send;
                    }
                }
            }

            // Gửi static report theo lịch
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

            let sleep_ms = ((interval_ms as f64) * tick_interval_scale).round() as u64;
            sleep(Duration::from_millis(sleep_ms.max(500))).await;
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// SIMULATE VIOLATOR VESSEL (MMSI 574000099)
// ─────────────────────────────────────────────────────────────────────────────

pub async fn simulate_violator_vessel(
    server_addr: String,
    seed: u64,
    tick_interval_scale: f64,
    mask: Arc<WaterMask>,
) {
    use crate::config::VIOLATOR_MMSI;

    let mut rng = StdRng::seed_from_u64(seed ^ VIOLATOR_MMSI as u64);
    let mut state = VesselState::new_violator(&mut rng, &mask);
    let mut backoff_secs = RECONNECT_BASE_SECS;

    info!(
        "Violator MMSI={} starting at lat={:.3} lon={:.3} → target ({:.2},{:.2})",
        VIOLATOR_MMSI,
        state.lat,
        state.lon,
        crate::config::VIOLATOR_GROUND.0,
        crate::config::VIOLATOR_GROUND.1,
    );

    loop {
        let mut stream = match TcpStream::connect(&server_addr).await {
            Ok(s) => {
                backoff_secs = RECONNECT_BASE_SECS;
                info!(
                    "Violator MMSI={} connected to {}",
                    VIOLATOR_MMSI, server_addr
                );
                s
            }
            Err(e) => {
                warn!(
                    "Violator MMSI={} connect failed: {} — retry in {}s",
                    VIOLATOR_MMSI, e, backoff_secs
                );
                sleep(Duration::from_secs(backoff_secs)).await;
                backoff_secs = (backoff_secs * 2).min(RECONNECT_CAP_SECS);
                continue;
            }
        };

        'send: loop {
            let zone_event = state.tick(&mut rng, &mask);

            let (pos_json, _pos_type) = match state.build_position_report() {
                Ok(pair) => pair,
                Err(e) => {
                    error!("Violator MMSI={} serialisation error: {}", VIOLATOR_MMSI, e);
                    break 'send;
                }
            };
            if let Err(e) = write_line(&mut stream, &pos_json).await {
                warn!(
                    "Violator MMSI={} write error: {} — reconnecting",
                    VIOLATOR_MMSI, e
                );
                break 'send;
            }
            info!(
                "Violator MMSI={} lat={:.5} lon={:.5} nav={} speed={:.1}",
                VIOLATOR_MMSI,
                state.lat,
                state.lon,
                state.nav_status.as_u8(),
                state.speed,
            );

            // Zone-crossing alert cho violator
            if let Some(ref ze) = zone_event {
                warn!(
                    "Violator MMSI={} zone boundary crossed: {} {} at ({:.5},{:.5})",
                    VIOLATOR_MMSI,
                    ze.event,
                    ze.zone_type.as_str(),
                    state.lat,
                    state.lon
                );
                if let Some(alert_json) = state.build_zone_alert(ze) {
                    if let Err(e) = write_line(&mut stream, &alert_json).await {
                        warn!(
                            "Violator MMSI={} zone alert write error: {} — reconnecting",
                            VIOLATOR_MMSI, e
                        );
                        break 'send;
                    }
                }
            }

            if state.should_send_static() {
                for (json, msg_type) in state.build_static_reports() {
                    if let Err(e) = write_line(&mut stream, &json).await {
                        warn!(
                            "Violator MMSI={} [Type {}] static error: {} — reconnecting",
                            VIOLATOR_MMSI, msg_type, e
                        );
                        break 'send;
                    }
                }
            }

            let v_sleep_ms =
                ((state.send_interval_ms() as f64) * tick_interval_scale).round() as u64;
            sleep(Duration::from_millis(v_sleep_ms.max(500))).await;
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// HELPER
// ─────────────────────────────────────────────────────────────────────────────

/// Ghi một JSON Lines frame lên stream (kết thúc bằng '\n')
pub async fn write_line(stream: &mut TcpStream, json: &str) -> Result<(), std::io::Error> {
    let mut line = String::with_capacity(json.len() + 1);
    line.push_str(json);
    line.push('\n');
    stream.write_all(line.as_bytes()).await
}
