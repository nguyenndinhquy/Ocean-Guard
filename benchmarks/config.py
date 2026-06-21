"""Benchmark v2 — shared scenarios, targets, and helpers."""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

PROJ_ROOT = Path(__file__).resolve().parent.parent
if str(PROJ_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJ_ROOT))
BENCHMARKS_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BENCHMARKS_DIR / "results"
SIM_DIR = PROJ_ROOT / "sim-rust"
PROCESSOR_DIR = PROJ_ROOT / "processor-py"
DEFAULT_DB_PATH = PROJ_ROOT / "data" / "db" / "ocean_guard.db"

PROC_HOST = "127.0.0.1"
PROC_PORT = 5000

WARMUP_SECS = 30
MEASURE_SECS = 120
DEFAULT_RUNS = 3
SIM_MIN_SLEEP_MS = 500
CLASS_B_BASE_INTERVAL_S = 30.0

DEFAULT_SIM_SEED = 42


@dataclass(frozen=True)
class Scenario:
    id: str
    name: str
    vessel_count: int
    tick_scale: float
    tier: str  # operational | stress
    description: str

    @property
    def expected_msg_s(self) -> float:
        return theoretical_msg_s(self.vessel_count, self.tick_scale)


OPERATIONAL_SCENARIOS: tuple[Scenario, ...] = (
    Scenario("R1", "demo_default", 500, 1.0, "operational", "500 tàu @30s — demo mặc định"),
    Scenario("R2", "small_zone", 100, 1.0, "operational", "100 tàu @30s — vùng nhỏ"),
    Scenario("R3", "demo_fast", 500, 0.5, "operational", "500 tàu @15s — demo nhanh"),
)

STRESS_SCENARIOS: tuple[Scenario, ...] = (
    Scenario("S1", "stress_max", 500, 0.03, "stress", "500 tàu @0.9s — giới hạn hệ thống"),
)

SCENARIOS: dict[str, Scenario] = {
    s.id: s for s in (*OPERATIONAL_SCENARIOS, *STRESS_SCENARIOS)
}

TARGETS: dict[str, float] = {
    # L1 throughput (R1)
    "throughput_r1_persisted_msg_s": 15.0,
    "throughput_loss_pct": 0.0,
    # L1 pipeline latency (ms)
    "latency_p50_ms": 6_000.0,
    "latency_p95_ms": 8_000.0,
    "latency_p99_ms": 12_000.0,
    # L2a dashboard queries (ms)
    "query_p95_ms": 500.0,
    # L2b data freshness (ms)
    "freshness_p95_ms": 65_000.0,
    # Resources
    "cpu_processor_peak_pct": 80.0,
    "ram_processor_peak_mb": 512.0,
    "cpu_sim_peak_pct": 80.0,
    "ram_sim_peak_mb": 256.0,
    # Reconnect (s)
    "reconnect_p95_s": 30.0,
}


def theoretical_msg_s(vessel_count: int, tick_scale: float) -> float:
    """Expected position-report rate given simulator min sleep (500ms)."""
    interval_s = max(CLASS_B_BASE_INTERVAL_S * tick_scale, SIM_MIN_SLEEP_MS / 1000.0)
    return vessel_count / interval_s


def median(values: list[float]) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    mid = len(s) // 2
    if len(s) % 2:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2.0


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = (len(s) - 1) * pct / 100.0
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def pass_fail(actual: float, target: float, *, higher_is_better: bool) -> str:
    if math.isnan(actual):
        return "—"
    ok = actual >= target if higher_is_better else actual <= target
    return "PASS" if ok else "FAIL"