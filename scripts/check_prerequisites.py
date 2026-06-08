#!/usr/bin/env python3
"""Pre-demo prerequisite checker for Ocean Guard.

Usage:
    python scripts/check_prerequisites.py

Exit codes:
    0 - all critical checks passed
    1 - one or more critical checks failed
"""

from __future__ import annotations

import importlib
import socket
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

CRITICAL_PACKAGES = ["polars", "duckdb", "h3"]
WARN_PACKAGES = ["streamlit", "pandas", "geopandas", "shapely", "pydeck"]

SEED_FILES = [
    ROOT / "data/seeds/vietnam_vessels.csv",
    ROOT / "data/seeds/restricted_zones_h3.json",
    ROOT / "data/seeds/vietnam_water_h3_res9.json",
]

GEO_FILES = [
    ROOT / "data/seeds/Data_AIS_VN_2024_Filtered.parquet",
    ROOT / "data/seeds/Data_Vessels_VN_Filtered.parquet",
    ROOT / "data/seeds/restricted_zones.geojson",
]

failures: list[str] = []
critical_total = 1 + len(CRITICAL_PACKAGES) + len(SEED_FILES)
critical_passed = 0


def _line(status: str, label: str, detail: str = "") -> None:
    suffix = f" - {detail}" if detail else ""
    print(f"[{status}] {label}{suffix}")


def ok(label: str, detail: str = "") -> None:
    _line("PASS", label, detail)


def fail(label: str, detail: str = "") -> None:
    failures.append(label)
    _line("FAIL", label, detail)


def warn(label: str, detail: str = "") -> None:
    _line("WARN", label, detail)


def info(label: str, detail: str = "") -> None:
    _line("INFO", label, detail)


def check_python_version() -> int:
    found = f"{sys.version_info.major}.{sys.version_info.minor}"
    if sys.version_info >= (3, 10):
        ok("Python >= 3.10", found)
        return 1
    fail("Python >= 3.10", f"found {found}; upgrade required")
    return 0


def check_packages(packages: list[str], critical: bool) -> int:
    passed = 0
    for package in packages:
        try:
            importlib.import_module(package)
        except ImportError:
            if critical:
                fail(f"package {package}", "not installed")
            else:
                warn(f"package {package}", "not installed")
            continue
        ok(f"package {package}")
        if critical:
            passed += 1
    return passed


def check_files(paths: list[Path], critical: bool, prefix: str) -> int:
    passed = 0
    for path in paths:
        label = f"{prefix} {path.name}"
        if path.exists():
            ok(label)
            if critical:
                passed += 1
        elif critical:
            fail(label, "not found")
        else:
            warn(label, "not found")
    return passed


def check_port_5000() -> None:
    try:
        with socket.create_connection(("127.0.0.1", 5000), timeout=1):
            info("port 5000 in use", "processor may already be running")
    except OSError:
        info("port 5000 free", "ready to start processor")


def check_cargo() -> None:
    try:
        result = subprocess.run(
            ["cargo", "--version"],
            capture_output=True,
            check=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        warn("cargo available", "not found; install Rust from https://rustup.rs")
        return
    ok("cargo available", result.stdout.strip())


def main() -> int:
    global critical_passed

    print("Ocean Guard - Pre-Demo Checklist")
    print("==================================")
    print()

    critical_passed += check_python_version()
    critical_passed += check_packages(CRITICAL_PACKAGES, critical=True)
    check_packages(WARN_PACKAGES, critical=False)
    critical_passed += check_files(SEED_FILES, critical=True, prefix="seed")
    check_files(GEO_FILES, critical=False, prefix="geo")
    check_port_5000()
    check_cargo()

    print()
    print("==================================")
    if failures:
        print(f"FAIL - {len(failures)} critical check(s) failed:")
        for item in failures:
            print(f"  - {item}")
        print("Run: pip install -r requirements.txt")
        return 1

    print(f"PASS - {critical_passed}/{critical_total} critical checks OK. Ready to demo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
