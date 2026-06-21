// =============================================================================
// simulator.rs — Async Tokio tasks per vessel
//
// simulate_vessel      : task thông thường (1 tàu, 1 task)
// simulate_violator_vessel : task riêng cho violator scripted MMSI 574000099
// write_line           : ghi JSON Line lên TcpStream
// =============================================================================

use crate::bench_metrics::{record_reconnect, record_sent};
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

fn record_successful_write(mmsi: u32, msgs_sent: &mut u64, reconnect_count: u32) {
    *msgs_sent += 1;
    record_sent();
    if (*msgs_sent).is_multiple_of(60) {
        info!(
            "MMSI={} metrics: sent={} msgs total, reconnects={}",
            mmsi, *msgs_sent, reconnect_count
        );
    }
}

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
    let mut msgs_sent: u64 = 0;
    let mut reconnect_count: u32 = 0;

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
                if msgs_sent > 0 {
                    reconnect_count += 1;
                    record_reconnect();
                }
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
            record_successful_write(mmsi, &mut msgs_sent, reconnect_count);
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
                    record_successful_write(mmsi, &mut msgs_sent, reconnect_count);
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
                    record_successful_write(mmsi, &mut msgs_sent, reconnect_count);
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
    let mut msgs_sent: u64 = 0;
    let mut reconnect_count: u32 = 0;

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
                if msgs_sent > 0 {
                    reconnect_count += 1;
                    record_reconnect();
                }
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
            record_successful_write(VIOLATOR_MMSI, &mut msgs_sent, reconnect_count);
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
                    record_successful_write(VIOLATOR_MMSI, &mut msgs_sent, reconnect_count);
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
                    record_successful_write(VIOLATOR_MMSI, &mut msgs_sent, reconnect_count);
                }
            }

            let v_sleep_ms =
                ((state.send_interval_ms() as f64) * tick_interval_scale).round() as u64;
            sleep(Duration::from_millis(v_sleep_ms.max(500))).await;
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// VIOLATOR 2 — TÀU NGOÀI EEZ (MMSI 574000098)
// ─────────────────────────────────────────────────────────────────────────────

/// Tàu đánh bắt ở vị trí ngoài EEZ Việt Nam (lon > 115°E → OpenSea).
///
/// Dùng custom loop thay cho tick() để tránh water-mask snap kéo tàu về EEZ.
/// Vị trí được quản lý thủ công: vòng tròn đánh bắt tại (15.5°N, 117°E).
/// nav_status=7 (Fishing) liên tục → processor: is_outside_zone=true + is_fishing=true.
pub async fn simulate_outside_eez_vessel(
    server_addr: String,
    seed: u64,
    tick_interval_scale: f64,
    _mask: Arc<WaterMask>, // giữ để nhất quán với các hàm khác
) {
    use crate::config::VIOLATOR_OUTSIDE_EEZ_MMSI;
    use crate::vessel::NavStatus;
    use rand::Rng;

    // Trung tâm vòng đánh bắt — ngoài EEZ (lon > 115°E)
    const CENTER_LAT: f64 = 15.5;
    const CENTER_LON: f64 = 117.0;
    const LOOP_RADIUS: f64 = 0.05; // ~5.5 km

    let mut rng = StdRng::seed_from_u64(seed ^ VIOLATOR_OUTSIDE_EEZ_MMSI as u64);
    let mut state = VesselState::new_outside_eez_violator(&mut rng);
    let mut loop_angle: f64 = 0.0;
    let mut backoff_secs = RECONNECT_BASE_SECS;
    let mut msgs_sent: u64 = 0;
    let mut reconnect_count: u32 = 0;

    info!(
        "V2-OutsideEEZ MMSI={} đánh bắt tại lat={:.2} lon={:.2} (ngoài EEZ, lon > 115°E)",
        VIOLATOR_OUTSIDE_EEZ_MMSI, CENTER_LAT, CENTER_LON,
    );

    loop {
        let mut stream = match TcpStream::connect(&server_addr).await {
            Ok(s) => {
                backoff_secs = RECONNECT_BASE_SECS;
                if msgs_sent > 0 {
                    reconnect_count += 1;
                    record_reconnect();
                }
                info!(
                    "V2-OutsideEEZ MMSI={} connected to {}",
                    VIOLATOR_OUTSIDE_EEZ_MMSI, server_addr
                );
                s
            }
            Err(e) => {
                warn!(
                    "V2-OutsideEEZ MMSI={} connect failed: {} — retry in {}s",
                    VIOLATOR_OUTSIDE_EEZ_MMSI, e, backoff_secs
                );
                sleep(Duration::from_secs(backoff_secs)).await;
                backoff_secs = (backoff_secs * 2).min(RECONNECT_CAP_SECS);
                continue;
            }
        };

        'send: loop {
            // Cập nhật vị trí thủ công — vòng tròn đánh bắt, không dùng tick()
            state.lat = CENTER_LAT + LOOP_RADIUS * loop_angle.cos();
            state.lon = CENTER_LON + LOOP_RADIUS * loop_angle.sin();
            loop_angle = (loop_angle + 0.04) % std::f64::consts::TAU;
            state.speed = rng.gen_range(1.5_f32..3.5);
            state.nav_status = NavStatus::Fishing; // nav=7 → is_fishing=true
            state.course = ((loop_angle.to_degrees() + 90.0) as f32).rem_euclid(360.0);
            state.position_count += 1;

            let (pos_json, _) = match state.build_position_report() {
                Ok(pair) => pair,
                Err(e) => {
                    error!(
                        "V2-OutsideEEZ MMSI={} serialisation error: {}",
                        VIOLATOR_OUTSIDE_EEZ_MMSI, e
                    );
                    break 'send;
                }
            };
            if let Err(e) = write_line(&mut stream, &pos_json).await {
                warn!(
                    "V2-OutsideEEZ MMSI={} write error: {} — reconnecting",
                    VIOLATOR_OUTSIDE_EEZ_MMSI, e
                );
                break 'send;
            }
            record_successful_write(VIOLATOR_OUTSIDE_EEZ_MMSI, &mut msgs_sent, reconnect_count);
            info!(
                "V2-OutsideEEZ MMSI={} lat={:.5} lon={:.5} nav=7 (ngoài EEZ)",
                VIOLATOR_OUTSIDE_EEZ_MMSI, state.lat, state.lon,
            );

            if state.should_send_static() {
                for (json, msg_type) in state.build_static_reports() {
                    if let Err(e) = write_line(&mut stream, &json).await {
                        warn!(
                            "V2-OutsideEEZ MMSI={} [Type {}] static error: {} — reconnecting",
                            VIOLATOR_OUTSIDE_EEZ_MMSI, msg_type, e
                        );
                        break 'send;
                    }
                    record_successful_write(
                        VIOLATOR_OUTSIDE_EEZ_MMSI,
                        &mut msgs_sent,
                        reconnect_count,
                    );
                }
            }

            let sleep_ms = ((state.send_interval_ms() as f64) * tick_interval_scale).round() as u64;
            sleep(Duration::from_millis(sleep_ms.max(500))).await;
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// VIOLATOR 3 — TÀU TẮT AIS / NHẢY VỊ TRÍ (MMSI 574000097)
// ─────────────────────────────────────────────────────────────────────────────

/// Tàu Trawler bình thường trong EEZ, cứ mỗi JUMP_EVERY tick thì nhảy vị trí ~3°.
///
/// Khoảng cách nhảy >> (MAX_REASONABLE_SPEED_KN × 30s/3600) → implied_speed >> 45 kn
/// → processor đánh dấu position_quality=unreliable.
pub async fn simulate_ais_gap_vessel(
    server_addr: String,
    seed: u64,
    tick_interval_scale: f64,
    mask: Arc<WaterMask>,
) {
    use crate::config::VIOLATOR_AIS_GAP_MMSI;

    /// Cứ mỗi JUMP_EVERY tick thì nhảy vị trí
    const JUMP_EVERY: u32 = 20;
    /// Các offset nhảy — luân phiên, giữ trong vùng biển EEZ Việt Nam
    const JUMP_OFFSETS: [(f64, f64); 4] = [(3.2, 2.5), (-2.8, 3.0), (2.5, -2.8), (-3.0, -2.5)];

    let mut rng = StdRng::seed_from_u64(seed ^ VIOLATOR_AIS_GAP_MMSI as u64);
    let mut state = VesselState::new_ais_gap_violator(&mut rng, &mask);
    let mut backoff_secs = RECONNECT_BASE_SECS;
    let mut tick_count: u32 = 0;
    let mut jump_idx: usize = 0;
    let mut msgs_sent: u64 = 0;
    let mut reconnect_count: u32 = 0;

    info!(
        "V3-AisGap MMSI={} starting lat={:.3} lon={:.3} (nhảy vị trí mỗi {} tick)",
        VIOLATOR_AIS_GAP_MMSI, state.lat, state.lon, JUMP_EVERY,
    );

    loop {
        let mut stream = match TcpStream::connect(&server_addr).await {
            Ok(s) => {
                backoff_secs = RECONNECT_BASE_SECS;
                if msgs_sent > 0 {
                    reconnect_count += 1;
                    record_reconnect();
                }
                info!(
                    "V3-AisGap MMSI={} connected to {}",
                    VIOLATOR_AIS_GAP_MMSI, server_addr
                );
                s
            }
            Err(e) => {
                warn!(
                    "V3-AisGap MMSI={} connect failed: {} — retry in {}s",
                    VIOLATOR_AIS_GAP_MMSI, e, backoff_secs
                );
                sleep(Duration::from_secs(backoff_secs)).await;
                backoff_secs = (backoff_secs * 2).min(RECONNECT_CAP_SECS);
                continue;
            }
        };

        'send: loop {
            let zone_event = state.tick(&mut rng, &mask);
            tick_count += 1;

            // Ghi đè vị trí SAU tick() để tạo position jump
            // (processor đọc vị trí này, so sánh với tick trước → implied_speed >> 45kn)
            if tick_count.is_multiple_of(JUMP_EVERY) {
                let (dlat, dlon) = JUMP_OFFSETS[jump_idx % JUMP_OFFSETS.len()];
                jump_idx += 1;
                state.lat = (state.lat + dlat).clamp(8.0, 21.0);
                state.lon = (state.lon + dlon).clamp(104.0, 114.5);
                if !mask.is_water(state.lat, state.lon) {
                    (state.lat, state.lon) = mask.snap_to_nearest_water(state.lat, state.lon);
                }
                warn!(
                    "V3-AisGap MMSI={} POSITION JUMP → lat={:.3} lon={:.3} (tick {})",
                    VIOLATOR_AIS_GAP_MMSI, state.lat, state.lon, tick_count,
                );
            }

            let (pos_json, _) = match state.build_position_report() {
                Ok(pair) => pair,
                Err(e) => {
                    error!(
                        "V3-AisGap MMSI={} serialisation error: {}",
                        VIOLATOR_AIS_GAP_MMSI, e
                    );
                    break 'send;
                }
            };
            if let Err(e) = write_line(&mut stream, &pos_json).await {
                warn!(
                    "V3-AisGap MMSI={} write error: {} — reconnecting",
                    VIOLATOR_AIS_GAP_MMSI, e
                );
                break 'send;
            }
            record_successful_write(VIOLATOR_AIS_GAP_MMSI, &mut msgs_sent, reconnect_count);
            info!(
                "V3-AisGap MMSI={} lat={:.5} lon={:.5} nav={} tick={}",
                VIOLATOR_AIS_GAP_MMSI,
                state.lat,
                state.lon,
                state.nav_status.as_u8(),
                tick_count,
            );

            if let Some(ref ze) = zone_event {
                if let Some(alert_json) = state.build_zone_alert(ze) {
                    if let Err(e) = write_line(&mut stream, &alert_json).await {
                        warn!(
                            "V3-AisGap MMSI={} zone alert error: {} — reconnecting",
                            VIOLATOR_AIS_GAP_MMSI, e
                        );
                        break 'send;
                    }
                    record_successful_write(VIOLATOR_AIS_GAP_MMSI, &mut msgs_sent, reconnect_count);
                }
            }

            if state.should_send_static() {
                for (json, msg_type) in state.build_static_reports() {
                    if let Err(e) = write_line(&mut stream, &json).await {
                        warn!(
                            "V3-AisGap MMSI={} [Type {}] static error: {} — reconnecting",
                            VIOLATOR_AIS_GAP_MMSI, msg_type, e
                        );
                        break 'send;
                    }
                    record_successful_write(VIOLATOR_AIS_GAP_MMSI, &mut msgs_sent, reconnect_count);
                }
            }

            let sleep_ms = ((state.send_interval_ms() as f64) * tick_interval_scale).round() as u64;
            sleep(Duration::from_millis(sleep_ms.max(500))).await;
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
