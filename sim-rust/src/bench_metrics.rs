use chrono::Utc;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};
use std::sync::OnceLock;
use std::time::Duration;
use tokio::time::sleep;

static SENT_TOTAL: AtomicU64 = AtomicU64::new(0);
static RECONNECT_TOTAL: AtomicU32 = AtomicU32::new(0);

pub fn bench_mode_enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| {
        std::env::var("BENCH_MODE")
            .map(|v| v == "1")
            .unwrap_or(false)
    })
}

pub fn record_sent() {
    if bench_mode_enabled() {
        SENT_TOTAL.fetch_add(1, Ordering::Relaxed);
    }
}

pub fn record_reconnect() {
    if bench_mode_enabled() {
        RECONNECT_TOTAL.fetch_add(1, Ordering::Relaxed);
    }
}

pub fn spawn_metrics_writer() -> Option<tokio::task::JoinHandle<()>> {
    if !bench_mode_enabled() {
        return None;
    }
    let path = std::env::var("BENCH_METRICS_PATH").unwrap_or_default();
    if path.is_empty() {
        return None;
    }
    Some(tokio::spawn(async move {
        loop {
            sleep(Duration::from_secs(10)).await;
            let payload = serde_json::json!({
                "sent_total": SENT_TOTAL.load(Ordering::Relaxed),
                "reconnects": RECONNECT_TOTAL.load(Ordering::Relaxed),
                "ts_utc": Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string(),
            });
            if let Ok(body) = serde_json::to_string(&payload) {
                let _ = tokio::fs::write(&path, body).await;
            }
        }
    }))
}