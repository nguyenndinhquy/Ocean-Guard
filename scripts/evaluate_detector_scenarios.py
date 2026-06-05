#!/usr/bin/env python3
"""
evaluate_detector_scenarios.py — Compare ground truth against DuckDB detector output.

Usage:
    python scripts/evaluate_detector_scenarios.py \
        --db data/db/ocean_guard.db \
        --truth logs/ground-truth/ground_truth.jsonl \
        [--tolerance 45] \
        [--require-scenarios restricted_fishing,position_jump]

Exit codes:
    0 — all required scenario assertions passed
    1 — one or more required assertions failed or no matching records found
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb


# ── Tolerance & Thresholds ────────────────────────────────────────────────────

DEFAULT_TOLERANCE_S = 45
# Minimum match rate (matched GT records / total GT records) to pass
MIN_MATCH_RATE = 0.50

# Required scenarios that MUST pass for exit code 0
REQUIRED_SCENARIOS = {
    "restricted_fishing",
    "position_jump",
    "legal_purse_seine_circle",
    "legal_trawler_zigzag",
    "anchored_not_fishing",
    "slow_transit_not_fishing",
    "approach_restricted_then_enter",
    "near_restricted_turn_away",
}

# ── Helpers ───────────────────────────────────────────────────────────────────


def parse_ts(ts: str) -> datetime:
    """Parse ground-truth ISO timestamps and DuckDB timestamp strings as UTC."""
    raw = str(ts).strip()
    normalized = raw
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    if "T" not in normalized and " " in normalized:
        normalized = normalized.replace(" ", "T", 1)

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        parsed = datetime.strptime(raw.rstrip("Z"), "%Y-%m-%dT%H:%M:%S")

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def abs_seconds(a: datetime, b: datetime) -> float:
    return abs((a - b).total_seconds())


# ── Ground Truth Loading ──────────────────────────────────────────────────────


def load_ground_truth(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"[WARN] ground truth line {lineno} invalid JSON: {e}", file=sys.stderr)
    return records


# ── DuckDB Query ──────────────────────────────────────────────────────────────


def load_detector_output(db_path: Path, mmsis: set[int]) -> list[dict[str, Any]]:
    """Fetch relevant raw_vms rows for the scenario MMSIs."""
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB not found: {db_path}")

    mmsi_list = ", ".join(str(m) for m in mmsis)
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        rows = conn.execute(
            f"""
            SELECT
                mmsi,
                CAST(timestamp AS VARCHAR) AS timestamp,
                COALESCE(activity_state, 'unknown')  AS activity_state,
                COALESCE(risk_level, 'unknown')      AS risk_level,
                COALESCE(position_quality, 'unknown') AS position_quality,
                COALESCE(location_method, 'unknown') AS location_method
            FROM raw_vms
            WHERE mmsi IN ({mmsi_list})
            ORDER BY mmsi, timestamp
            """
        ).fetchall()
    finally:
        conn.close()

    columns = ["mmsi", "timestamp", "activity_state", "risk_level",
               "position_quality", "location_method"]
    return [dict(zip(columns, r)) for r in rows]


# ── Matching ──────────────────────────────────────────────────────────────────


def build_index(
    detector_rows: list[dict[str, Any]],
) -> dict[int, list[dict[str, Any]]]:
    """Group detector rows by MMSI for fast lookup."""
    idx: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in detector_rows:
        idx[int(row["mmsi"])].append(row)
    return idx


def find_nearest(
    gt_ts: datetime,
    mmsi: int,
    det_index: dict[int, list[dict[str, Any]]],
    tolerance_s: int,
) -> dict[str, Any] | None:
    candidates = det_index.get(mmsi, [])
    best: dict[str, Any] | None = None
    best_delta = float("inf")
    for row in candidates:
        try:
            row_ts = parse_ts(row["timestamp"])
        except ValueError:
            continue
        delta = abs_seconds(gt_ts, row_ts)
        if delta <= tolerance_s and delta < best_delta:
            best_delta = delta
            best = row
    return best


# ── Comparison ────────────────────────────────────────────────────────────────


class FieldResult:
    def __init__(self, name: str) -> None:
        self.name = name
        self.tp = 0   # expected == actual (correct match)
        self.fp = 0   # actual positive when expected negative
        self.fn = 0   # actual negative when expected positive
        self.other = 0  # neither — misclassified differently

    def add(self, expected: str, actual: str) -> None:
        if expected == actual:
            self.tp += 1
        else:
            self.other += 1

    @property
    def total(self) -> int:
        return self.tp + self.fp + self.fn + self.other

    @property
    def accuracy(self) -> float:
        return self.tp / self.total if self.total else 0.0


def compare_records(
    gt: dict[str, Any],
    det: dict[str, Any],
    field_results: dict[str, FieldResult],
    mismatch_log: list[dict[str, Any]],
) -> None:
    checks = [
        ("activity_state", "expected_activity_state"),
        ("risk_level", "expected_risk_level"),
        ("position_quality", "expected_position_quality"),
    ]
    for det_col, gt_col in checks:
        expected = gt.get(gt_col, "unknown")
        actual = det.get(det_col, "unknown")
        field_results[det_col].add(expected, actual)
        if expected != actual:
            mismatch_log.append(
                {
                    "scenario": gt.get("scenario"),
                    "mmsi": gt.get("mmsi"),
                    "timestamp": gt.get("timestamp"),
                    "field": det_col,
                    "expected": expected,
                    "actual": actual,
                    "truth_activity": gt.get("truth_activity"),
                    "truth_violation": gt.get("truth_violation"),
                    "truth_zone": gt.get("truth_zone"),
                }
            )


# ── Scenario-level Acceptance Criteria ───────────────────────────────────────


def check_scenario_criteria(
    scenario_name: str,
    gt_records: list[dict[str, Any]],
    det_index: dict[int, list[dict[str, Any]]],
    tolerance_s: int,
) -> tuple[bool, str]:
    """Return (passed, reason) for scenario-specific acceptance criteria."""

    def get_actuals(mmsi: int, ts_str: str) -> dict[str, str] | None:
        try:
            ts = parse_ts(ts_str)
        except ValueError:
            return None
        match = find_nearest(ts, mmsi, det_index, tolerance_s)
        return match

    matched_records = [
        (r, det)
        for r in gt_records
        if (det := get_actuals(r["mmsi"], r["timestamp"])) is not None
    ]
    if not matched_records:
        return False, "No detector rows matched scenario timestamps"

    if scenario_name == "restricted_fishing":
        restricted_fishing = [
            det for r, det in matched_records
            if r.get("truth_activity") == "fishing" and r.get("truth_violation")
        ]
        critical = sum(det["risk_level"] == "critical" for det in restricted_fishing)
        if critical == 0:
            return False, "Expected at least one critical risk during restricted fishing"
        return True, f"OK ({critical}/{len(restricted_fishing)} restricted-fishing points critical)"

    elif scenario_name == "position_jump":
        jump_points = [
            det for r, det in matched_records
            if r.get("truth_anomaly") == "jump"
        ]
        unreliable = sum(det["position_quality"] == "unreliable" for det in jump_points)
        if jump_points and unreliable == 0:
            return False, "Expected at least one unreliable position for jump anomaly"
        return True, f"OK ({unreliable}/{len(jump_points)} jump points unreliable)"

    elif scenario_name == "legal_purse_seine_circle":
        critical = sum(det["risk_level"] == "critical" for _, det in matched_records)
        if critical:
            return False, f"Legal purse seine must NOT reach critical risk ({critical} points)"
        return True, "OK (no critical risk)"

    elif scenario_name == "legal_trawler_zigzag":
        critical = sum(det["risk_level"] == "critical" for _, det in matched_records)
        zigzag = [
            det for r, det in matched_records
            if r.get("truth_activity") == "zigzag"
        ]
        suspected = sum(det["activity_state"] == "suspected_fishing" for det in zigzag)
        if critical:
            return False, f"Legal zigzag trawl must NOT reach critical risk ({critical} points)"
        if zigzag and suspected / len(zigzag) < 0.50:
            return False, f"Expected majority suspected_fishing during zigzag ({suspected}/{len(zigzag)})"
        return True, f"OK ({suspected}/{len(zigzag)} zigzag points suspected_fishing; no critical risk)"

    elif scenario_name == "anchored_not_fishing":
        anchored = [
            det for r, det in matched_records
            if r.get("truth_activity") == "anchored"
        ]
        suspected = sum(det["activity_state"] == "suspected_fishing" for det in anchored)
        if suspected:
            return False, f"Anchored vessel must NOT be suspected_fishing ({suspected} points)"
        return True, "OK (no anchored points suspected_fishing)"

    elif scenario_name == "slow_transit_not_fishing":
        transit = [
            det for r, det in matched_records
            if r.get("truth_activity") == "transit"
        ]
        suspected = sum(det["activity_state"] == "suspected_fishing" for det in transit)
        rate = suspected / len(transit) if transit else 0.0
        if rate > 0.10:
            return False, f"Slow transit suspected_fishing false-positive rate too high ({rate:.1%})"
        return True, f"OK (suspected_fishing false-positive rate {rate:.1%})"

    elif scenario_name == "approach_restricted_then_enter":
        timed = [(r["timestamp"], det) for r, det in matched_records]
        timed.sort(key=lambda x: x[0])
        risk_sequence = [d["risk_level"] for _, d in timed]
        has_escalation = any(
            risk_sequence[i] in ("watch", "warning")
            and risk_sequence[j] == "critical"
            for i in range(len(risk_sequence))
            for j in range(i + 1, len(risk_sequence))
        )
        if not has_escalation:
            return False, f"Expected risk escalation to critical; sequence={risk_sequence[:10]}"
        return True, "OK"

    elif scenario_name == "near_restricted_turn_away":
        critical = sum(det["risk_level"] == "critical" for _, det in matched_records)
        if critical:
            return False, f"Near-restricted vessel that turns away must NOT reach critical risk ({critical} points)"
        return True, "OK (no critical risk)"

    return True, "OK (no specific criterion)"


# ── Main ──────────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate scenario detector output")
    parser.add_argument("--db", required=True, help="Path to ocean_guard.db")
    parser.add_argument("--truth", required=True, help="Path to ground_truth.jsonl")
    parser.add_argument("--tolerance", type=int, default=DEFAULT_TOLERANCE_S,
                        help=f"Timestamp match tolerance in seconds (default {DEFAULT_TOLERANCE_S})")
    parser.add_argument("--require-scenarios", default="",
                        help="Comma-separated scenario names that must pass (default: all known)")
    args = parser.parse_args()

    db_path = Path(args.db)
    truth_path = Path(args.truth)

    if not truth_path.exists():
        print(f"[ERROR] Ground truth file not found: {truth_path}", file=sys.stderr)
        return 1

    # ── Load ground truth ─────────────────────────────────────────────────────
    gt_all = load_ground_truth(truth_path)
    if not gt_all:
        print("[ERROR] Ground truth file is empty.", file=sys.stderr)
        return 1

    print(f"Ground truth: {len(gt_all)} records loaded from {truth_path}")

    # Determine required scenarios
    required = (
        {s.strip() for s in args.require_scenarios.split(",") if s.strip()}
        or REQUIRED_SCENARIOS
    )

    # ── Load detector output ──────────────────────────────────────────────────
    all_mmsis = {int(r["mmsi"]) for r in gt_all}
    try:
        det_rows = load_detector_output(db_path, all_mmsis)
    except FileNotFoundError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    print(f"Detector output: {len(det_rows)} rows in raw_vms for {len(all_mmsis)} MMSIs")

    if not det_rows:
        print("[ERROR] No detector output found — did the processor run?", file=sys.stderr)
        return 1

    det_index = build_index(det_rows)

    # ── Per-field accuracy ────────────────────────────────────────────────────
    field_results = {
        "activity_state": FieldResult("activity_state"),
        "risk_level": FieldResult("risk_level"),
        "position_quality": FieldResult("position_quality"),
    }
    mismatch_log: list[dict[str, Any]] = []
    matched = 0
    unmatched = 0

    for gt in gt_all:
        mmsi = int(gt["mmsi"])
        try:
            gt_ts = parse_ts(gt["timestamp"])
        except ValueError:
            unmatched += 1
            continue
        det = find_nearest(gt_ts, mmsi, det_index, args.tolerance)
        if det is None:
            unmatched += 1
            continue
        matched += 1
        compare_records(gt, det, field_results, mismatch_log)

    match_rate = matched / len(gt_all) if gt_all else 0.0

    # ── Print results ─────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("FIELD ACCURACY SUMMARY")
    print("=" * 60)
    header = f"{'Field':<25} {'Correct':>8} {'Wrong':>8} {'Total':>8} {'Accuracy':>10}"
    print(header)
    print("-" * 60)
    for name, fr in field_results.items():
        print(
            f"{name:<25} {fr.tp:>8} {fr.other:>8} {fr.total:>8} {fr.accuracy:>9.1%}"
        )

    print(f"\nRecord match rate: {matched}/{len(gt_all)} ({match_rate:.1%}) "
          f"within +/-{args.tolerance}s  |  {unmatched} unmatched")

    # ── Scenario acceptance criteria ─────────────────────────────────────────
    scenarios_in_gt: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in gt_all:
        scenarios_in_gt[r.get("scenario", "unknown")].append(r)

    print("\n" + "=" * 60)
    print("SCENARIO ACCEPTANCE CRITERIA")
    print("=" * 60)

    all_required_passed = True
    for sc_name, sc_gt in sorted(scenarios_in_gt.items()):
        passed, reason = check_scenario_criteria(
            sc_name, sc_gt, det_index, args.tolerance
        )
        status = "PASS" if passed else "FAIL"
        is_required = sc_name in required
        marker = " *" if is_required else ""
        print(f"  [{status}]{marker:2s} {sc_name:<40} {reason}")
        if is_required and not passed:
            all_required_passed = False

    # ── Top mismatches ────────────────────────────────────────────────────────
    if mismatch_log:
        print(f"\nTop mismatches (showing up to 20 of {len(mismatch_log)}):")
        for mm in mismatch_log[:20]:
            print(
                f"  {mm['scenario']}/{mm['mmsi']} @{mm['timestamp']}"
                f"  {mm['field']}: expected={mm['expected']} actual={mm['actual']}"
                f"  (act={mm['truth_activity']} zone={mm['truth_zone']})"
            )

    # ── Exit code ─────────────────────────────────────────────────────────────
    print()
    if match_rate < MIN_MATCH_RATE:
        print(
            f"[FAIL] Match rate {match_rate:.1%} below minimum {MIN_MATCH_RATE:.0%}",
            file=sys.stderr,
        )
        return 1

    if not all_required_passed:
        print("[FAIL] One or more required scenario assertions failed.", file=sys.stderr)
        return 1

    print("[PASS] All required scenario assertions passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
