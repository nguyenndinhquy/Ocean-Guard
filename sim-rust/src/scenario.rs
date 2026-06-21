// =============================================================================
// scenario.rs — Deterministic JSON scenario runner for detector testing
//
// Usage: SIM_MODE=scenario SCENARIO_FILE=... GROUND_TRUTH_OUT=...
//
// Flow:
//   1. Parse JSON scenario file
//   2. Expand each vessel's segments into timed AIS points
//   3. Write ground truth JSONL (before TCP tasks start)
//   4. Spawn one Tokio task per vessel; each replays pre-generated points
//
// Ground truth is written outside AIS wire messages — processor cannot see it.
// Simulation clock advances by tick_seconds per tick, independent of wall-clock.
// =============================================================================

use chrono::{DateTime, Duration, Utc};
use log::{error, info, warn};
use serde::{Deserialize, Serialize};
use std::fs;
use std::io::{BufWriter, Write};
use std::path::Path;
use std::time::Duration as StdDuration;
use tokio::time::sleep;

use crate::config::{
    RECONNECT_BASE_SECS, RECONNECT_CAP_SECS, RESTR_LAT_MAX, RESTR_LAT_MIN, RESTR_LON_MAX,
    RESTR_LON_MIN,
};
use crate::messages::{
    PositionReportA, PositionReportB, StaticDataBPartA, StaticDataBPartB, StaticVoyageData,
    ZoneAlert,
};
use crate::simulator::write_line;
use crate::vessel::{round1, round5};

// 1 nautical mile ≈ 1/60 degree of latitude (flat-earth approximation)
const NM_PER_DEG: f64 = 60.0;
// Zigzag cycles across the full duration
const ZIGZAG_CYCLES: f64 = 3.0;

// ─────────────────────────────────────────────────────────────────────────────
// JSON Deserialization Structs
// ─────────────────────────────────────────────────────────────────────────────

#[derive(Deserialize)]
pub struct Scenario {
    pub name: String,
    pub start_time: String,
    pub tick_seconds: u32,
    pub vessels: Vec<ScenarioVessel>,
}

#[derive(Deserialize)]
pub struct ScenarioVessel {
    pub mmsi: u32,
    /// "A" or "B"
    pub class: String,
    /// "fishing" or "patrol"
    pub ship_type: String,
    pub vessel_name: String,
    #[serde(default = "default_callsign")]
    pub call_sign: String,
    pub segments: Vec<Segment>,
}

fn default_callsign() -> String {
    "XVSC0000".to_string()
}

#[derive(Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Segment {
    Transit {
        from: [f64; 2],
        to: [f64; 2],
        duration_min: f64,
        speed_kn: f64,
        nav_status: u8,
        truth_activity: String,
        truth_violation: bool,
        truth_anomaly: String,
    },
    Circle {
        center: [f64; 2],
        radius_nm: f64,
        duration_min: f64,
        speed_kn: f64,
        nav_status: u8,
        truth_activity: String,
        truth_violation: bool,
        truth_anomaly: String,
    },
    Zigzag {
        /// Starting position
        from: [f64; 2],
        /// Forward bearing in degrees (0 = north)
        bearing_deg: f64,
        amplitude_nm: f64,
        duration_min: f64,
        speed_kn: f64,
        nav_status: u8,
        truth_activity: String,
        truth_violation: bool,
        truth_anomaly: String,
    },
    Stationary {
        position: [f64; 2],
        duration_min: f64,
        nav_status: u8,
        truth_activity: String,
        truth_violation: bool,
        truth_anomaly: String,
    },
    /// Single large position jump — triggers outlier detection
    Jump {
        /// Recorded for documentation; the send loop starts at `to`.
        #[serde(rename = "from")]
        _from: [f64; 2],
        to: [f64; 2],
        nav_status: u8,
        truth_activity: String,
        truth_violation: bool,
        truth_anomaly: String,
    },
    /// Signal gap — no AIS emitted; time still advances
    Gap {
        position: [f64; 2],
        duration_min: f64,
        truth_activity: String,
        truth_violation: bool,
        truth_anomaly: String,
    },
}

// ─────────────────────────────────────────────────────────────────────────────
// Ground Truth
// ─────────────────────────────────────────────────────────────────────────────

#[derive(Serialize)]
pub struct GroundTruthRecord {
    pub scenario: String,
    pub timestamp: String,
    pub mmsi: u32,
    pub truth_activity: String,
    pub truth_violation: bool,
    pub truth_zone: String,
    pub truth_anomaly: String,
    pub expected_activity_state: String,
    pub expected_risk_level: String,
    pub expected_position_quality: String,
}

// ─────────────────────────────────────────────────────────────────────────────
// Timed Point (internal — pre-generated before TCP send loop)
// ─────────────────────────────────────────────────────────────────────────────

#[derive(Clone)]
struct TimedPoint {
    timestamp: String,
    lat: f64,
    lon: f64,
    speed: f64,
    course: f32,
    nav_status: u8,
    /// false for gap segments — clock advances but no AIS is sent
    emit_ais: bool,
    truth_activity: String,
}

// ─────────────────────────────────────────────────────────────────────────────
// Zone classification (mirrors vessel.rs classify_zone for scenario mode)
// ─────────────────────────────────────────────────────────────────────────────

fn zone_str(lat: f64, lon: f64) -> &'static str {
    if (RESTR_LAT_MIN..=RESTR_LAT_MAX).contains(&lat)
        && (RESTR_LON_MIN..=RESTR_LON_MAX).contains(&lon)
    {
        return "restricted";
    }
    if (8.0..=23.0).contains(&lat) && (99.0..108.5).contains(&lon) {
        return "territorial_sea";
    }
    if (3.0..=23.0).contains(&lat) && (99.0..=115.0).contains(&lon) {
        return "eez";
    }
    "open_sea"
}

fn prev_zone_str(lat: f64, lon: f64) -> &'static str {
    zone_str(lat, lon)
}

// ─────────────────────────────────────────────────────────────────────────────
// Expected field derivation
// ─────────────────────────────────────────────────────────────────────────────

fn derive_expected(
    truth_activity: &str,
    truth_violation: bool,
    truth_zone: &str,
    truth_anomaly: &str,
) -> (String, String, String) {
    let expected_activity_state = match truth_activity {
        "fishing" | "circle" | "zigzag" => "suspected_fishing",
        "transit" => "moving",
        "stopped" | "anchored" | "moored" | "stationary" => "stopped",
        _ => "unknown",
    }
    .to_string();

    // Risk level derivation (mirrors processor-py/transformer.py _analyze_spatial_risk):
    //   truth_violation=true              → "critical"  (fishing + restricted zone)
    //   truth_zone="restricted", no viol  → "warning"   (non-fishing in restricted;
    //                                                     predicted_restricted likely true)
    //   fishing/circle/zigzag elsewhere   → "watch"
    //   otherwise                         → "normal"
    let expected_risk_level = if truth_violation {
        "critical"
    } else if truth_zone == "restricted" {
        "warning"
    } else {
        match truth_activity {
            "fishing" | "circle" | "zigzag" => "watch",
            _ => "normal",
        }
    }
    .to_string();

    let expected_position_quality = match truth_anomaly {
        "jump" => "unreliable",
        "gap" => "unreliable",
        _ => "good",
    }
    .to_string();

    (
        expected_activity_state,
        expected_risk_level,
        expected_position_quality,
    )
}

// ─────────────────────────────────────────────────────────────────────────────
// Bearing helper (flat-earth, returns 0–360°)
// ─────────────────────────────────────────────────────────────────────────────

fn bearing_between(from_lat: f64, from_lon: f64, to_lat: f64, to_lon: f64) -> f32 {
    let dlat = to_lat - from_lat;
    let dlon = to_lon - from_lon;
    if dlat.abs() < 1e-9 && dlon.abs() < 1e-9 {
        return 0.0;
    }
    dlon.atan2(dlat).to_degrees().rem_euclid(360.0) as f32
}

// ─────────────────────────────────────────────────────────────────────────────
// Segment expansion → Vec<(lat, lon)>
// Courses are computed from consecutive positions after all points are generated.
// ─────────────────────────────────────────────────────────────────────────────

struct ExpandedSegment {
    /// Parallel vecs — same length
    lats: Vec<f64>,
    lons: Vec<f64>,
    speeds: Vec<f64>,
    nav_statuses: Vec<u8>,
    emit_ais: Vec<bool>,
    truth_activity: String,
    truth_violation: bool,
    truth_anomaly: String,
}

fn n_ticks(duration_min: f64, tick_seconds: u32) -> usize {
    ((duration_min * 60.0 / tick_seconds as f64).round() as usize).max(1)
}

fn expand_segment(seg: &Segment, tick_seconds: u32) -> ExpandedSegment {
    match seg {
        Segment::Transit {
            from,
            to,
            duration_min,
            speed_kn,
            nav_status,
            truth_activity,
            truth_violation,
            truth_anomaly,
        } => {
            let n = n_ticks(*duration_min, tick_seconds);
            let mut lats = Vec::with_capacity(n);
            let mut lons = Vec::with_capacity(n);
            let denom = if n > 1 { (n - 1) as f64 } else { 1.0 };
            for i in 0..n {
                let t = i as f64 / denom;
                lats.push(from[0] + t * (to[0] - from[0]));
                lons.push(from[1] + t * (to[1] - from[1]));
            }
            ExpandedSegment {
                speeds: vec![*speed_kn; n],
                nav_statuses: vec![*nav_status; n],
                emit_ais: vec![true; n],
                truth_activity: truth_activity.clone(),
                truth_violation: *truth_violation,
                truth_anomaly: truth_anomaly.clone(),
                lats,
                lons,
            }
        }

        Segment::Circle {
            center,
            radius_nm,
            duration_min,
            speed_kn,
            nav_status,
            truth_activity,
            truth_violation,
            truth_anomaly,
        } => {
            let n = n_ticks(*duration_min, tick_seconds);
            // Angular velocity: arc_per_tick / radius (radians)
            let arc_per_tick_nm = speed_kn * tick_seconds as f64 / 3600.0;
            let angle_per_tick = arc_per_tick_nm / radius_nm;
            let radius_deg = radius_nm / NM_PER_DEG;
            let mut lats = Vec::with_capacity(n);
            let mut lons = Vec::with_capacity(n);
            for i in 0..n {
                let angle = i as f64 * angle_per_tick;
                lats.push(center[0] + radius_deg * angle.cos());
                lons.push(center[1] + radius_deg * angle.sin());
            }
            ExpandedSegment {
                speeds: vec![*speed_kn; n],
                nav_statuses: vec![*nav_status; n],
                emit_ais: vec![true; n],
                truth_activity: truth_activity.clone(),
                truth_violation: *truth_violation,
                truth_anomaly: truth_anomaly.clone(),
                lats,
                lons,
            }
        }

        Segment::Zigzag {
            from,
            bearing_deg,
            amplitude_nm,
            duration_min,
            speed_kn,
            nav_status,
            truth_activity,
            truth_violation,
            truth_anomaly,
        } => {
            let n = n_ticks(*duration_min, tick_seconds);
            let fwd_rad = bearing_deg.to_radians();
            // Perpendicular to forward direction (90° CCW in lat/lon space)
            let perp_lat = -fwd_rad.sin();
            let perp_lon = fwd_rad.cos();
            let forward_per_tick_deg = speed_kn * tick_seconds as f64 / 3600.0 / NM_PER_DEG;
            let amplitude_deg = amplitude_nm / NM_PER_DEG;
            let mut lats = Vec::with_capacity(n);
            let mut lons = Vec::with_capacity(n);
            for i in 0..n {
                let fwd_dist = forward_per_tick_deg * i as f64;
                let phase = std::f64::consts::TAU * ZIGZAG_CYCLES * i as f64 / n as f64;
                let lateral = amplitude_deg * phase.sin();
                lats.push(from[0] + fwd_dist * fwd_rad.cos() + lateral * perp_lat);
                lons.push(from[1] + fwd_dist * fwd_rad.sin() + lateral * perp_lon);
            }
            ExpandedSegment {
                speeds: vec![*speed_kn; n],
                nav_statuses: vec![*nav_status; n],
                emit_ais: vec![true; n],
                truth_activity: truth_activity.clone(),
                truth_violation: *truth_violation,
                truth_anomaly: truth_anomaly.clone(),
                lats,
                lons,
            }
        }

        Segment::Stationary {
            position,
            duration_min,
            nav_status,
            truth_activity,
            truth_violation,
            truth_anomaly,
        } => {
            let n = n_ticks(*duration_min, tick_seconds);
            ExpandedSegment {
                lats: vec![position[0]; n],
                lons: vec![position[1]; n],
                speeds: vec![0.0; n],
                nav_statuses: vec![*nav_status; n],
                emit_ais: vec![true; n],
                truth_activity: truth_activity.clone(),
                truth_violation: *truth_violation,
                truth_anomaly: truth_anomaly.clone(),
            }
        }

        Segment::Jump {
            _from: _,
            to,
            nav_status,
            truth_activity,
            truth_violation,
            truth_anomaly,
        } => {
            // Single point at `to` — large distance from previous segment = outlier
            ExpandedSegment {
                lats: vec![to[0]],
                lons: vec![to[1]],
                speeds: vec![0.0],
                nav_statuses: vec![*nav_status],
                emit_ais: vec![true],
                truth_activity: truth_activity.clone(),
                truth_violation: *truth_violation,
                truth_anomaly: truth_anomaly.clone(),
            }
        }

        Segment::Gap {
            position,
            duration_min,
            truth_activity,
            truth_violation,
            truth_anomaly,
        } => {
            let n = n_ticks(*duration_min, tick_seconds);
            ExpandedSegment {
                lats: vec![position[0]; n],
                lons: vec![position[1]; n],
                speeds: vec![0.0; n],
                nav_statuses: vec![0; n],
                emit_ais: vec![false; n], // gap: advance time but do NOT send AIS
                truth_activity: truth_activity.clone(),
                truth_violation: *truth_violation,
                truth_anomaly: truth_anomaly.clone(),
            }
        }
    }
}

/// Compute COG from consecutive positions; last point reuses previous course.
fn compute_courses(lats: &[f64], lons: &[f64]) -> Vec<f32> {
    if lats.is_empty() {
        return Vec::new();
    }
    // Compute bearing for each consecutive pair (n-1 values)
    let mut courses: Vec<f32> = lats
        .windows(2)
        .zip(lons.windows(2))
        .map(|(ls, lo)| bearing_between(ls[0], lo[0], ls[1], lo[1]))
        .collect();
    // Repeat last course (or 0.0 for a single-point segment) so len == lats.len()
    let last = courses.last().copied().unwrap_or(0.0);
    courses.push(last);
    courses
}

// ─────────────────────────────────────────────────────────────────────────────
// Build all timed points for one vessel
// ─────────────────────────────────────────────────────────────────────────────

// Multiple parallel arrays must be accessed by index simultaneously — range loop is required.
#[allow(clippy::needless_range_loop)]
fn build_vessel_points(
    vessel: &ScenarioVessel,
    scenario_name: &str,
    start_time: DateTime<Utc>,
    tick_seconds: u32,
) -> (Vec<TimedPoint>, Vec<GroundTruthRecord>) {
    let mut points: Vec<TimedPoint> = Vec::new();
    let mut gt_records: Vec<GroundTruthRecord> = Vec::new();
    let mut sim_time = start_time;

    for seg in &vessel.segments {
        let expanded = expand_segment(seg, tick_seconds);
        let n = expanded.lats.len();
        let courses = compute_courses(&expanded.lats, &expanded.lons);

        for i in 0..n {
            let ts = sim_time.format("%Y-%m-%dT%H:%M:%SZ").to_string();
            let lat = expanded.lats[i];
            let lon = expanded.lons[i];
            let emit = expanded.emit_ais[i];

            let tp = TimedPoint {
                timestamp: ts.clone(),
                lat,
                lon,
                speed: expanded.speeds[i],
                course: courses[i],
                nav_status: expanded.nav_statuses[i],
                emit_ais: emit,
                truth_activity: expanded.truth_activity.clone(),
            };

            // Ground truth only for points where AIS is emitted
            if emit {
                let truth_zone = zone_str(lat, lon);
                let (exp_act, exp_risk, exp_quality) = derive_expected(
                    &expanded.truth_activity,
                    expanded.truth_violation,
                    truth_zone,
                    &expanded.truth_anomaly,
                );
                gt_records.push(GroundTruthRecord {
                    scenario: scenario_name.to_string(),
                    timestamp: ts,
                    mmsi: vessel.mmsi,
                    truth_activity: expanded.truth_activity.clone(),
                    truth_violation: expanded.truth_violation,
                    truth_zone: truth_zone.to_string(),
                    truth_anomaly: expanded.truth_anomaly.clone(),
                    expected_activity_state: exp_act,
                    expected_risk_level: exp_risk,
                    expected_position_quality: exp_quality,
                });
            }

            points.push(tp);
            sim_time += Duration::seconds(tick_seconds as i64);
        }
    }

    (points, gt_records)
}

// ─────────────────────────────────────────────────────────────────────────────
// Zone alert detection (per-vessel send loop)
// ─────────────────────────────────────────────────────────────────────────────

fn check_zone_event(prev: &str, lat: f64, lon: f64) -> Option<(String, String)> {
    let current = zone_str(lat, lon);
    if current != prev {
        let (event, zone) = match (prev, current) {
            (_, "restricted") => ("entered", "restricted"),
            ("restricted", z) => ("exited", z),
            (_, z) => ("entered", z),
        };
        Some((event.to_string(), zone.to_string()))
    } else {
        None
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Message builders (with explicit timestamp — not Utc::now())
// ─────────────────────────────────────────────────────────────────────────────

fn build_position_msg(vessel: &ScenarioVessel, pt: &TimedPoint) -> (String, u8) {
    if vessel.class == "A" {
        let msg = PositionReportA {
            msg_type: 1,
            mmsi: vessel.mmsi,
            timestamp: pt.timestamp.clone(),
            sent_at_utc: None,
            lat: round5(pt.lat),
            lon: round5(pt.lon),
            speed: round1(pt.speed as f32),
            course: round1(pt.course),
            heading: pt.course as u16,
            nav_status: pt.nav_status,
        };
        (serde_json::to_string(&msg).unwrap_or_default(), 1)
    } else {
        let msg = PositionReportB {
            msg_type: 18,
            mmsi: vessel.mmsi,
            timestamp: pt.timestamp.clone(),
            sent_at_utc: None,
            lat: round5(pt.lat),
            lon: round5(pt.lon),
            speed: round1(pt.speed as f32),
            course: round1(pt.course),
            heading: pt.course as u16,
            nav_status: pt.nav_status,
        };
        (serde_json::to_string(&msg).unwrap_or_default(), 18)
    }
}

fn build_static_msgs(vessel: &ScenarioVessel, timestamp: &str) -> Vec<(String, u8)> {
    let ship_type_u8: u8 = if vessel.ship_type == "patrol" { 55 } else { 30 };
    let mut out = Vec::new();
    if vessel.class == "A" {
        let msg = StaticVoyageData {
            msg_type: 5,
            mmsi: vessel.mmsi,
            timestamp: timestamp.to_string(),
            imo: 0,
            call_sign: vessel.call_sign.clone(),
            vessel_name: vessel.vessel_name.clone(),
            ship_type: ship_type_u8,
            destination: "VUNG TAU".to_string(),
            draught: 2.5,
            eta: "00-00T00:00".to_string(),
        };
        if let Ok(j) = serde_json::to_string(&msg) {
            out.push((j, 5u8));
        }
    } else {
        let part_a = StaticDataBPartA {
            msg_type: 24,
            part: 0,
            mmsi: vessel.mmsi,
            timestamp: timestamp.to_string(),
            vessel_name: vessel.vessel_name.clone(),
        };
        if let Ok(j) = serde_json::to_string(&part_a) {
            out.push((j, 24u8));
        }
        let part_b = StaticDataBPartB {
            msg_type: 24,
            part: 1,
            mmsi: vessel.mmsi,
            timestamp: timestamp.to_string(),
            ship_type: ship_type_u8,
            call_sign: vessel.call_sign.clone(),
        };
        if let Ok(j) = serde_json::to_string(&part_b) {
            out.push((j, 24u8));
        }
    }
    out
}

// ─────────────────────────────────────────────────────────────────────────────
// Vessel send task
// ─────────────────────────────────────────────────────────────────────────────

async fn send_vessel(
    vessel: ScenarioVessel,
    points: Vec<TimedPoint>,
    server_addr: String,
    tick_interval_scale: f64,
    tick_seconds: u32,
) {
    let sleep_ms = ((tick_seconds as f64) * 1000.0 * tick_interval_scale).round() as u64;
    let mut backoff = RECONNECT_BASE_SECS;
    let mut point_idx = 0usize;
    let mut position_count = 0u32;
    let mut prev_zone = if !points.is_empty() {
        prev_zone_str(points[0].lat, points[0].lon).to_string()
    } else {
        "eez".to_string()
    };

    info!(
        "Scenario vessel MMSI={} name='{}' class={} — {} timed points",
        vessel.mmsi,
        vessel.vessel_name,
        vessel.class,
        points.len()
    );

    // Send initial static report
    if !points.is_empty() {
        let static_msgs = build_static_msgs(&vessel, &points[0].timestamp);
        // Connect to send static (will reconnect in main loop if needed)
        if let Ok(mut stream) = tokio::net::TcpStream::connect(&server_addr).await {
            backoff = RECONNECT_BASE_SECS;
            for (json, t) in &static_msgs {
                if write_line(&mut stream, json).await.is_ok() {
                    info!("MMSI={} [Type {:2}] initial static sent", vessel.mmsi, t);
                }
            }
        }
    }

    'outer: loop {
        if point_idx >= points.len() {
            info!(
                "Scenario MMSI={} — all points sent, task complete",
                vessel.mmsi
            );
            return;
        }

        // Connect with exponential back-off
        let mut stream = match tokio::net::TcpStream::connect(&server_addr).await {
            Ok(s) => {
                backoff = RECONNECT_BASE_SECS;
                s
            }
            Err(e) => {
                warn!(
                    "Scenario MMSI={} connect failed: {} — retry in {}s",
                    vessel.mmsi, e, backoff
                );
                sleep(StdDuration::from_secs(backoff)).await;
                backoff = (backoff * 2).min(RECONNECT_CAP_SECS);
                continue 'outer;
            }
        };

        // Send loop from current point_idx
        while point_idx < points.len() {
            let pt = &points[point_idx];

            if pt.emit_ais {
                let (pos_json, pos_type) = build_position_msg(&vessel, pt);
                if let Err(e) = write_line(&mut stream, &pos_json).await {
                    warn!(
                        "Scenario MMSI={} [Type {}] write error: {} — reconnecting",
                        vessel.mmsi, pos_type, e
                    );
                    break; // reconnect
                }
                info!(
                    "Scenario MMSI={} [Type {:2}] lat={:.5} lon={:.5} spd={:.1} nav={} act={}",
                    vessel.mmsi,
                    pos_type,
                    pt.lat,
                    pt.lon,
                    pt.speed,
                    pt.nav_status,
                    pt.truth_activity,
                );

                // Zone alert on boundary crossing
                if let Some((event, zone)) = check_zone_event(&prev_zone, pt.lat, pt.lon) {
                    warn!(
                        "Scenario MMSI={} zone boundary: {} {} at ({:.5},{:.5})",
                        vessel.mmsi, event, zone, pt.lat, pt.lon
                    );
                    let alert = ZoneAlert {
                        msg_type: 99,
                        mmsi: vessel.mmsi,
                        timestamp: pt.timestamp.clone(),
                        lat: round5(pt.lat),
                        lon: round5(pt.lon),
                        event: event.clone(),
                        zone_type: zone.clone(),
                    };
                    if let Ok(json) = serde_json::to_string(&alert) {
                        if let Err(e) = write_line(&mut stream, &json).await {
                            warn!(
                                "Scenario MMSI={} zone alert write error: {} — reconnecting",
                                vessel.mmsi, e
                            );
                            break;
                        }
                    }
                    prev_zone = zone;
                }

                position_count += 1;

                // Static report every 12 position ticks
                if position_count > 0 && position_count.is_multiple_of(12) {
                    let statics = build_static_msgs(&vessel, &pt.timestamp);
                    for (json, t) in &statics {
                        if let Err(e) = write_line(&mut stream, json).await {
                            warn!(
                                "Scenario MMSI={} [Type {}] static write error: {} — reconnecting",
                                vessel.mmsi, t, e
                            );
                            break;
                        }
                    }
                }
            } else {
                // Gap tick — advance time, no AIS
                info!(
                    "Scenario MMSI={} gap tick at ({:.5},{:.5})",
                    vessel.mmsi, pt.lat, pt.lon
                );
            }

            point_idx += 1;
            sleep(StdDuration::from_millis(sleep_ms.max(50))).await;
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Public entry point
// ─────────────────────────────────────────────────────────────────────────────

/// Load scenario from `scenario_path`, write ground truth to `ground_truth_out`,
/// then run all vessel tasks concurrently against `server_addr`.
pub async fn run_scenario(
    scenario_path: String,
    ground_truth_out: String,
    server_addr: String,
    tick_interval_scale: f64,
    sim_start_time: Option<String>,
) {
    // ── Load scenario ─────────────────────────────────────────────────────────
    let json_bytes = match fs::read(&scenario_path) {
        Ok(b) => b,
        Err(e) => {
            error!("Cannot read scenario file '{}': {}", scenario_path, e);
            return;
        }
    };
    let scenario: Scenario = match serde_json::from_slice(&json_bytes) {
        Ok(s) => s,
        Err(e) => {
            error!("Cannot parse scenario '{}': {}", scenario_path, e);
            return;
        }
    };

    let start_str = sim_start_time.as_deref().unwrap_or(&scenario.start_time);

    let start_time: DateTime<Utc> = match start_str.parse() {
        Ok(t) => t,
        Err(e) => {
            error!("Cannot parse start_time '{}': {}", start_str, e);
            return;
        }
    };

    info!(
        "=== Scenario Mode: '{}' | start={} | tick={}s | vessels={} ===",
        scenario.name,
        start_time.format("%Y-%m-%dT%H:%M:%SZ"),
        scenario.tick_seconds,
        scenario.vessels.len()
    );

    // ── Pre-generate all points and ground truth ──────────────────────────────
    let mut all_vessel_points: Vec<(ScenarioVessel, Vec<TimedPoint>)> = Vec::new();
    let mut gt_count = 0usize;

    // Ensure ground truth directory exists
    if let Some(parent) = Path::new(&ground_truth_out).parent() {
        if !parent.as_os_str().is_empty() {
            if let Err(e) = fs::create_dir_all(parent) {
                error!("Cannot create ground truth directory: {}", e);
                return;
            }
        }
    }

    let gt_file = match fs::File::create(&ground_truth_out) {
        Ok(f) => f,
        Err(e) => {
            error!(
                "Cannot create ground truth file '{}': {}",
                ground_truth_out, e
            );
            return;
        }
    };
    let mut gt_writer = BufWriter::new(gt_file);

    for vessel in scenario.vessels {
        let (points, gt_records) =
            build_vessel_points(&vessel, &scenario.name, start_time, scenario.tick_seconds);

        for rec in &gt_records {
            if let Ok(line) = serde_json::to_string(rec) {
                if let Err(e) = writeln!(gt_writer, "{}", line) {
                    error!("Ground truth write error: {}", e);
                }
                gt_count += 1;
            }
        }

        all_vessel_points.push((vessel, points));
    }

    if let Err(e) = gt_writer.flush() {
        error!("Ground truth flush error: {}", e);
    }

    info!(
        "Ground truth: {} records written to '{}'",
        gt_count, ground_truth_out
    );

    // ── Spawn one task per vessel ─────────────────────────────────────────────
    let mut handles = Vec::new();
    for (vessel, points) in all_vessel_points {
        let addr = server_addr.clone();
        let tick_sec = scenario.tick_seconds;
        handles.push(tokio::spawn(send_vessel(
            vessel,
            points,
            addr,
            tick_interval_scale,
            tick_sec,
        )));
    }

    let abort_handles: Vec<_> = handles.iter().map(|h| h.abort_handle()).collect();

    tokio::select! {
        _ = tokio::signal::ctrl_c() => {
            info!("Scenario interrupted by Ctrl+C");
            for ah in abort_handles {
                ah.abort();
            }
        }
        _ = async move {
            for h in handles {
                if let Err(e) = h.await {
                    if !e.is_cancelled() {
                        error!("Scenario vessel task panicked: {:?}", e);
                    }
                }
            }
        } => {
            info!("Scenario '{}' complete — all vessels finished", scenario.name);
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Unit tests
// ─────────────────────────────────────────────────────────────────────────────

#[cfg(test)]
mod tests {
    use super::*;

    fn make_transit(from: [f64; 2], to: [f64; 2], dur_min: f64, tick_sec: u32) -> ExpandedSegment {
        expand_segment(
            &Segment::Transit {
                from,
                to,
                duration_min: dur_min,
                speed_kn: 10.0,
                nav_status: 0,
                truth_activity: "transit".to_string(),
                truth_violation: false,
                truth_anomaly: "none".to_string(),
            },
            tick_sec,
        )
    }

    // ── JSON parsing ──────────────────────────────────────────────────────────

    #[test]
    fn test_parse_scenario_json() {
        let json = r#"{
            "name": "test",
            "start_time": "2026-05-31T10:00:00Z",
            "tick_seconds": 30,
            "vessels": [{
                "mmsi": 574000001,
                "class": "B",
                "ship_type": "fishing",
                "vessel_name": "TEST 01",
                "segments": [{
                    "type": "transit",
                    "from": [10.0, 107.0],
                    "to": [10.5, 107.5],
                    "duration_min": 30.0,
                    "speed_kn": 10.0,
                    "nav_status": 0,
                    "truth_activity": "transit",
                    "truth_violation": false,
                    "truth_anomaly": "none"
                }]
            }]
        }"#;
        let s: Scenario = serde_json::from_str(json).expect("parse failed");
        assert_eq!(s.name, "test");
        assert_eq!(s.tick_seconds, 30);
        assert_eq!(s.vessels.len(), 1);
        assert_eq!(s.vessels[0].mmsi, 574000001);
        assert_eq!(s.vessels[0].segments.len(), 1);
    }

    #[test]
    fn test_parse_all_segment_types() {
        let json = r#"{
            "name": "types_test",
            "start_time": "2026-05-31T10:00:00Z",
            "tick_seconds": 30,
            "vessels": [{
                "mmsi": 574000002,
                "class": "B",
                "ship_type": "fishing",
                "vessel_name": "TEST 02",
                "segments": [
                    {"type":"transit","from":[10.0,107.0],"to":[10.5,107.5],"duration_min":10.0,"speed_kn":10.0,"nav_status":0,"truth_activity":"transit","truth_violation":false,"truth_anomaly":"none"},
                    {"type":"circle","center":[10.5,107.5],"radius_nm":2.0,"duration_min":10.0,"speed_kn":3.0,"nav_status":7,"truth_activity":"fishing","truth_violation":false,"truth_anomaly":"none"},
                    {"type":"zigzag","from":[10.5,107.5],"bearing_deg":90.0,"amplitude_nm":1.0,"duration_min":10.0,"speed_kn":3.0,"nav_status":7,"truth_activity":"zigzag","truth_violation":false,"truth_anomaly":"none"},
                    {"type":"stationary","position":[10.5,107.5],"duration_min":5.0,"nav_status":1,"truth_activity":"anchored","truth_violation":false,"truth_anomaly":"none"},
                    {"type":"jump","from":[10.5,107.5],"to":[15.0,112.0],"nav_status":0,"truth_activity":"transit","truth_violation":false,"truth_anomaly":"jump"},
                    {"type":"gap","position":[15.0,112.0],"duration_min":30.0,"truth_activity":"transit","truth_violation":false,"truth_anomaly":"gap"}
                ]
            }]
        }"#;
        let s: Scenario = serde_json::from_str(json).expect("parse failed");
        assert_eq!(s.vessels[0].segments.len(), 6);
    }

    // ── Transit expansion ─────────────────────────────────────────────────────

    #[test]
    fn test_transit_n_ticks() {
        // 30 min, 30s tick → 60 ticks
        let es = make_transit([10.0, 107.0], [10.5, 107.5], 30.0, 30);
        assert_eq!(es.lats.len(), 60);
    }

    #[test]
    fn test_transit_first_and_last_points() {
        let es = make_transit([10.0, 107.0], [10.5, 107.5], 10.0, 30);
        assert!((es.lats[0] - 10.0).abs() < 1e-9);
        assert!((es.lons[0] - 107.0).abs() < 1e-9);
        let n = es.lats.len();
        assert!((es.lats[n - 1] - 10.5).abs() < 1e-9);
        assert!((es.lons[n - 1] - 107.5).abs() < 1e-9);
    }

    // ── Circle expansion ──────────────────────────────────────────────────────

    #[test]
    fn test_circle_points_on_circumference() {
        let es = expand_segment(
            &Segment::Circle {
                center: [10.5, 107.5],
                radius_nm: 2.0,
                duration_min: 20.0,
                speed_kn: 3.0,
                nav_status: 7,
                truth_activity: "fishing".to_string(),
                truth_violation: false,
                truth_anomaly: "none".to_string(),
            },
            30,
        );
        let radius_deg = 2.0 / NM_PER_DEG;
        for (lat, lon) in es.lats.iter().zip(es.lons.iter()) {
            let dlat = lat - 10.5;
            let dlon = lon - 107.5;
            let r = (dlat * dlat + dlon * dlon).sqrt();
            assert!(
                (r - radius_deg).abs() < 1e-6,
                "Point not on circle: r={r:.6} expected={radius_deg:.6}"
            );
        }
    }

    // ── Zigzag expansion ──────────────────────────────────────────────────────

    #[test]
    fn test_zigzag_monotone_forward_progress() {
        let es = expand_segment(
            &Segment::Zigzag {
                from: [10.0, 107.0],
                bearing_deg: 0.0, // north
                amplitude_nm: 1.0,
                duration_min: 20.0,
                speed_kn: 3.0,
                nav_status: 7,
                truth_activity: "zigzag".to_string(),
                truth_violation: false,
                truth_anomaly: "none".to_string(),
            },
            30,
        );
        // With bearing_deg=0 (north), forward is lat; lat should increase overall
        let first_lat = es.lats[0];
        let last_lat = *es.lats.last().unwrap();
        assert!(
            last_lat > first_lat,
            "Expected northward progress: {first_lat:.5} → {last_lat:.5}"
        );
    }

    // ── Stationary ────────────────────────────────────────────────────────────

    #[test]
    fn test_stationary_all_same_position() {
        let es = expand_segment(
            &Segment::Stationary {
                position: [20.8, 110.0],
                duration_min: 15.0,
                nav_status: 1,
                truth_activity: "anchored".to_string(),
                truth_violation: false,
                truth_anomaly: "none".to_string(),
            },
            30,
        );
        for (lat, lon) in es.lats.iter().zip(es.lons.iter()) {
            assert!((lat - 20.8).abs() < 1e-9);
            assert!((lon - 110.0).abs() < 1e-9);
        }
        assert!(es.emit_ais.iter().all(|&e| e));
    }

    // ── Jump ──────────────────────────────────────────────────────────────────

    #[test]
    fn test_jump_single_point_at_destination() {
        let es = expand_segment(
            &Segment::Jump {
                _from: [10.0, 107.0],
                to: [20.8, 110.0],
                nav_status: 0,
                truth_activity: "transit".to_string(),
                truth_violation: false,
                truth_anomaly: "jump".to_string(),
            },
            30,
        );
        assert_eq!(es.lats.len(), 1);
        assert!((es.lats[0] - 20.8).abs() < 1e-9);
        assert!((es.lons[0] - 110.0).abs() < 1e-9);
        assert!(es.emit_ais[0]);
        assert_eq!(es.truth_anomaly, "jump");
    }

    // ── Gap ───────────────────────────────────────────────────────────────────

    #[test]
    fn test_gap_no_ais_emitted() {
        let es = expand_segment(
            &Segment::Gap {
                position: [10.0, 107.0],
                duration_min: 30.0,
                truth_activity: "transit".to_string(),
                truth_violation: false,
                truth_anomaly: "gap".to_string(),
            },
            30,
        );
        assert_eq!(es.lats.len(), 60);
        assert!(es.emit_ais.iter().all(|&e| !e));
    }

    // ── Ground truth line count ───────────────────────────────────────────────

    #[test]
    fn test_gt_count_equals_ais_count() {
        let vessel: ScenarioVessel = serde_json::from_str(r#"{
            "mmsi": 574000010,
            "class": "B",
            "ship_type": "fishing",
            "vessel_name": "GT TEST",
            "segments": [
                {"type":"transit","from":[10.0,107.0],"to":[10.3,107.3],"duration_min":10.0,"speed_kn":10.0,"nav_status":0,"truth_activity":"transit","truth_violation":false,"truth_anomaly":"none"},
                {"type":"gap","position":[10.3,107.3],"duration_min":5.0,"truth_activity":"transit","truth_violation":false,"truth_anomaly":"gap"},
                {"type":"stationary","position":[10.3,107.3],"duration_min":5.0,"nav_status":1,"truth_activity":"anchored","truth_violation":false,"truth_anomaly":"none"}
            ]
        }"#).unwrap();

        let start: DateTime<Utc> = "2026-05-31T10:00:00Z".parse().unwrap();
        let (points, gt) = build_vessel_points(&vessel, "test", start, 30);

        let ais_count = points.iter().filter(|p| p.emit_ais).count();
        assert_eq!(
            ais_count,
            gt.len(),
            "GT records ({}) must equal AIS points ({})",
            gt.len(),
            ais_count
        );
    }

    // ── Simulation clock ──────────────────────────────────────────────────────

    #[test]
    fn test_sim_clock_advances_by_tick_seconds() {
        let vessel: ScenarioVessel = serde_json::from_str(r#"{
            "mmsi": 574000011,
            "class": "B",
            "ship_type": "fishing",
            "vessel_name": "CLOCK TEST",
            "segments": [
                {"type":"transit","from":[10.0,107.0],"to":[10.5,107.5],"duration_min":10.0,"speed_kn":10.0,"nav_status":0,"truth_activity":"transit","truth_violation":false,"truth_anomaly":"none"}
            ]
        }"#).unwrap();

        let tick_sec = 30u32;
        let start: DateTime<Utc> = "2026-05-31T10:00:00Z".parse().unwrap();
        let (points, _) = build_vessel_points(&vessel, "test", start, tick_sec);

        assert!(points.len() >= 2);
        let t0: DateTime<Utc> = points[0].timestamp.parse().unwrap();
        let t1: DateTime<Utc> = points[1].timestamp.parse().unwrap();
        let diff = (t1 - t0).num_seconds();
        assert_eq!(
            diff, tick_sec as i64,
            "Clock should advance by tick_seconds"
        );
    }

    // ── Course matches movement direction ─────────────────────────────────────

    #[test]
    fn test_transit_course_matches_bearing() {
        let es = make_transit([10.0, 107.0], [10.0, 108.0], 30.0, 30); // pure east
        let courses = compute_courses(&es.lats, &es.lons);
        // Pure east: dlon > 0, dlat = 0 → atan2(dlon, dlat) ≈ 90°
        for &c in &courses[..courses.len() - 1] {
            assert!((c - 90.0).abs() < 1.0, "Expected ~90° (east), got {c:.1}°");
        }
    }

    // ── Expected field derivation ─────────────────────────────────────────────

    #[test]
    fn test_derive_fishing_in_restricted() {
        let (act, risk, qual) = derive_expected("fishing", true, "restricted", "none");
        assert_eq!(act, "suspected_fishing");
        assert_eq!(risk, "critical");
        assert_eq!(qual, "good");
    }

    #[test]
    fn test_derive_transit_in_restricted_not_violation() {
        // Transit vessel in restricted zone is NOT a violation under the new rule
        // (is_violation = is_fishing AND in_restricted_zone).
        // expected_risk_level = "warning" because the processor's predicted_restricted
        // path fires for a vessel already inside the restricted zone (non-fishing).
        let (act, risk, qual) = derive_expected("transit", false, "restricted", "none");
        assert_eq!(act, "moving");
        assert_eq!(risk, "warning");
        assert_eq!(qual, "good");
    }

    #[test]
    fn test_derive_legal_fishing_eez() {
        let (act, risk, qual) = derive_expected("fishing", false, "eez", "none");
        assert_eq!(act, "suspected_fishing");
        assert_eq!(risk, "watch");
        assert_eq!(qual, "good");
    }

    #[test]
    fn test_derive_jump_anomaly() {
        let (_, _, qual) = derive_expected("transit", false, "eez", "jump");
        assert_eq!(qual, "unreliable");
    }

    #[test]
    fn test_derive_stopped() {
        let (act, _, _) = derive_expected("anchored", false, "eez", "none");
        assert_eq!(act, "stopped");
    }
}
