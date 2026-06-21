"""Stress appendix — max sustained throughput (no pass/fail)."""

from __future__ import annotations

import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

from benchmarks.bench_pipeline_throughput import run_throughput
from benchmarks.config import STRESS_SCENARIOS
from benchmarks.orchestrator import create_run_dir


def run_stress(*, runs: int = 1, verbose: bool = True) -> list[dict]:
    run_dir = create_run_dir()
    if verbose:
        print("=" * 60)
        print("BENCHMARK v2: STRESS (appendix)")
        print("=" * 60)
    return run_throughput(list(STRESS_SCENARIOS), runs=runs, run_dir=run_dir, verbose=verbose)


if __name__ == "__main__":
    run_stress(runs=1, verbose=True)