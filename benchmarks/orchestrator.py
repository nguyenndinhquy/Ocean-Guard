"""Benchmark v2 — spawn/kill processor + simulator, DB prep, metadata."""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from benchmarks.config import (
    DEFAULT_DB_PATH,
    DEFAULT_SIM_SEED,
    PROC_HOST,
    PROC_PORT,
    PROCESSOR_DIR,
    PROJ_ROOT,
    RESULTS_DIR,
    SIM_DIR,
    Scenario,
)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass


def _python_exe() -> str:
    venv = PROJ_ROOT / ".venv" / "Scripts" / "python.exe"
    if venv.exists():
        return str(venv)
    venv_unix = PROJ_ROOT / ".venv" / "bin" / "python"
    if venv_unix.exists():
        return str(venv_unix)
    return sys.executable


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJ_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip() or None
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def _rustc_version() -> str | None:
    try:
        out = subprocess.run(
            ["rustc", "--version"],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def collect_metadata(sim_seed: int = DEFAULT_SIM_SEED) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "run_id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:8],
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "rustc_version": _rustc_version(),
        "platform": platform.platform(),
        "sim_seed": sim_seed,
        "git_commit": _git_commit(),
    }
    try:
        import psutil  # noqa: WPS433

        meta["cpu_count"] = psutil.cpu_count(logical=True)
        meta["ram_gb"] = round(psutil.virtual_memory().total / 1_024**3, 2)
    except ImportError:
        pass
    return meta


def find_sim_binary() -> Path:
    candidates = [
        SIM_DIR / "target" / "release" / "ais_simulator.exe",
        SIM_DIR / "target" / "release" / "ais_simulator",
        SIM_DIR / "target" / "release" / "sim-rust.exe",
        SIM_DIR / "target" / "release" / "sim-rust",
    ]
    for path in candidates:
        if path.exists():
            return path
    print("[build] Building sim-rust --release ...")
    subprocess.run(["cargo", "build", "--release"], cwd=SIM_DIR, check=True)
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Simulator binary not found after cargo build --release")


def wait_for_port(host: str, port: int, timeout: float = 60.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def port_is_listening(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def clean_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    for suffix in ("", ".wal", ".tmp"):
        p = Path(str(db_path) + suffix) if suffix else db_path
        if p.exists():
            p.unlink()


@dataclass
class Orchestrator:
    run_dir: Path
    sim_seed: int = DEFAULT_SIM_SEED
    db_path: Path = DEFAULT_DB_PATH
    processor: subprocess.Popen[Any] | None = field(default=None, init=False)
    simulator: subprocess.Popen[Any] | None = field(default=None, init=False)
    metadata: dict[str, Any] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.metadata = collect_metadata(self.sim_seed)
        self.metadata["run_dir"] = str(self.run_dir)
        self.metadata["db_path"] = str(self.db_path)
        self._write_metadata()

    def _write_metadata(self) -> None:
        path = self.run_dir / "metadata.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.metadata, f, indent=2, ensure_ascii=False)

    @property
    def processor_metrics_path(self) -> Path:
        return self.run_dir / "processor_metrics.json"

    @property
    def sim_metrics_path(self) -> Path:
        return self.run_dir / "sim_metrics.json"

    def start_processor(self, *, clean: bool = False) -> None:
        if clean:
            clean_db(self.db_path)
        env = os.environ.copy()
        env["BENCH_MODE"] = "1"
        env["AUTO_SEED"] = "0"
        env["BENCH_METRICS_PATH"] = str(self.processor_metrics_path)
        env["LOG_LEVEL"] = "WARNING"
        self.processor = subprocess.Popen(
            [_python_exe(), "run_ingest.py"],
            cwd=PROCESSOR_DIR,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not wait_for_port(PROC_HOST, PROC_PORT, timeout=90.0):
            self.stop_all()
            raise RuntimeError(f"processor did not listen on {PROC_HOST}:{PROC_PORT}")

    def start_sim(self, scenario: Scenario) -> None:
        binary = find_sim_binary()
        env = os.environ.copy()
        env["SERVER_ADDR"] = f"{PROC_HOST}:{PROC_PORT}"
        env["VESSEL_COUNT"] = str(scenario.vessel_count)
        env["TICK_INTERVAL_SCALE"] = str(scenario.tick_scale)
        env["SIM_SEED"] = str(self.sim_seed)
        env["BENCH_MODE"] = "1"
        env["BENCH_METRICS_PATH"] = str(self.sim_metrics_path)
        self.simulator = subprocess.Popen(
            [str(binary)],
            cwd=SIM_DIR,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop_sim(self) -> None:
        if self.simulator is None:
            return
        self.simulator.terminate()
        try:
            self.simulator.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.simulator.kill()
        self.simulator = None

    def stop_processor(self) -> None:
        if self.processor is None:
            return
        self.processor.terminate()
        try:
            self.processor.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.processor.kill()
        self.processor = None

    def stop_all(self) -> None:
        self.stop_sim()
        self.stop_processor()

    def read_json_metrics(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}

    def update_latest_link(self) -> None:
        latest = RESULTS_DIR / "latest"
        if latest.exists() or latest.is_symlink():
            if latest.is_dir() and not latest.is_symlink():
                shutil.rmtree(latest)
            else:
                latest.unlink()
        try:
            latest.symlink_to(self.run_dir.name, target_is_directory=True)
        except OSError:
            dest = RESULTS_DIR / "latest"
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(self.run_dir, dest)


def create_run_dir() -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    meta = collect_metadata()
    run_dir = RESULTS_DIR / meta["run_id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir