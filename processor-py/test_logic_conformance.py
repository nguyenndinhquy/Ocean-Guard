"""Logic conformance tests — moved out of performance benchmarks."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.bench_conformance import run_conformance  # noqa: E402


def test_logic_conformance_140_cases() -> None:
    result = run_conformance(verbose=False)
    assert result.get("match_rate_pct") == 100.0
    assert result.get("n_total") == 140
    assert result.get("confusion_violation_FP") == 0
    assert result.get("confusion_violation_FN") == 0