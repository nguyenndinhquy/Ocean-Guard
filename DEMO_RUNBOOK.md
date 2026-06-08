# Ocean Guard — Demo Runbook

> **Goal:** Any person can follow this document cold and reproduce the full demo.
> Last updated: 2026-06-06

---

## 1. Prerequisites

### 1.1 System Requirements

| Requirement | Minimum | Tested |
|---|---|---|
| Python | 3.10+ | 3.14.3 |
| Rust toolchain | 1.75+ | 1.95.0 |
| RAM | 8 GB | 24 GB (500-vessel demo) |
| Free disk | 2 GB | — |

### 1.2 Python Dependencies

```bash
# From project root (ocean-guard/)
pip install -r requirements.txt
```

Key packages installed: `polars`, `duckdb`, `h3`, `streamlit`, `pydeck`, `geopandas`, `shapely`.

### 1.3 Required Data Files (already in repo)

All seed files live in `data/seeds/` and are committed:

| File | Used by |
|---|---|
| `vietnam_vessels.csv` | Simulator MMSI seeds |
| `vietnam_water_h3_res9.json` | Water mask (processor + dashboard) |
| `restricted_zones_h3.json` | Restricted-zone H3 cells (processor) |
| `Data_AIS_VN_2024_Filtered.parquet` | Historical AIS layer (dashboard) |
| `Data_Vessels_VN_Filtered.parquet` | Vessel registry (dashboard) |

### 1.4 Geo Data (download separately)

Download and place files **before** running the dashboard:

| Files | Target directory | Source |
|---|---|---|
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | [Marine Regions](https://www.marineregions.org/downloads.php) |
| `World_Fao_Zones.shp` + sidecar files (`.dbf`, `.prj`, `.sbn`, `.shx`) | `data/geo/fao/` | [FAO GeoNetwork](https://www.fao.org/fishery/en/area/search) |

> **Without geo files:** dashboard launches but zone boundary layers will not render.
> A yellow warning banner appears — this is expected in dev mode.

### 1.5 Environment Variables (optional)

| Variable | Default | Notes |
|---|---|---|
| `SERVER_ADDR` | `127.0.0.1:5000` | Processor TCP address |
| `VESSEL_COUNT` | `500` | Fleet size for random mode |
| `SIM_SEED` | random | Set for deterministic runs |
| `TICK_INTERVAL_SCALE` | `1.0` | >1 = slower, <1 = faster |
| `SIM_MODE` | `random` | `random` or `scenario` |

---

## 2. Pre-Run Checklist

```
[ ] pip install -r requirements.txt  (first run only)
[ ] cargo build --manifest-path sim-rust/Cargo.toml  (first run only)
[ ] data/geo/eez/ and data/geo/fao/ contain the required files  (dashboard zones)
[ ] Port 5000 is free  (processor TCP listener)
[ ] No other process has data/db/ocean_guard.db open  (DuckDB single-writer lock)
```

---

## 3. Reset Database (fresh demo start)

```bash
# Option A — delete and recreate (processor auto-creates schema on start)
rm data/db/ocean_guard.db

# Option B — keep schema, wipe data only
python - <<'EOF'
import duckdb
conn = duckdb.connect("data/db/ocean_guard.db")
conn.execute("DELETE FROM raw_vms")
conn.execute("DELETE FROM zone_events")
conn.execute("DELETE FROM vessel_static")
conn.close()
print("Tables cleared.")
EOF
```

---

## 4. Demo Run Order

Run each step in its own terminal from the project root (`ocean-guard/`).

### Step 1 — Terminal 1: Start Processor

```bash
cd processor-py && python run_ingest.py
```

**Expected startup output:**
```
[INFO] TCP server listening on 0.0.0.0:5000
[INFO] DuckDB schema ready: data/db/ocean_guard.db
```

Keep this terminal open. The processor must be running before the simulator.

---

### Step 2 — Terminal 2: Seed Historical Data (recommended for demo)

Seeds realistic vessel history from the last known timestamp to now, filling any gap
since the previous session. Run this once per fresh DB or after a long idle period.

```bash
python scripts/seed_history.py --vessels 500 --tick-secs 30
```

**Options:**
```
--vessels N       Fleet size (default 500)
--tick-secs N     Seconds between ticks (default 30 — lower = denser data)
--from ISO_TS     Override start timestamp (default: MAX(raw_vms.timestamp) or now-6h)
--db PATH         Override DB path (default: data/db/ocean_guard.db)
```

**Expected output:**
```
[seed] DB path: data/db/ocean_guard.db
[seed] Start: 2026-06-05T18:00:00+00:00  End: 2026-06-06T10:30:00+00:00
[seed] Fleet: 500 vessels + 3 violators
[seed] Batch 1/N — 5000 rows written ...
[seed] Done. Total rows: ~360,000 | Elapsed: ~45s
```

Violator rows seeded (verify after):
```python
import duckdb
conn = duckdb.connect("data/db/ocean_guard.db")
print(conn.execute("""
    SELECT mmsi,
           COUNT(*)                    AS ticks,
           SUM(is_violation::INT)      AS violations,
           SUM(is_outside_zone::INT)   AS outside,
           SUM(CASE WHEN position_quality='unreliable' THEN 1 ELSE 0 END) AS unreliable
    FROM raw_vms
    WHERE mmsi IN (574000097, 574000098, 574000099)
    GROUP BY mmsi ORDER BY mmsi DESC
""").df())
conn.close()
```

Expected: V1 (574000099) → all violations; V2 (574000098) → all outside; V3 (574000097) → ~5% unreliable.

---

### Step 3 — Terminal 2: Start Random Simulator (live data)

```bash
cd sim-rust && cargo run
# OR with explicit fleet size:
VESSEL_COUNT=500 cargo run
```

**Expected startup log (3 violator lines must appear):**
```
[INFO] Spawning 500 regular vessels
[INFO] Spawning violator V1 MMSI=574000099 (restricted zone)
[INFO] Spawning violator V2 MMSI=574000098 (outside EEZ)
[INFO] Spawning violator V3 MMSI=574000097 (AIS gap)
[INFO] All vessels connected to 127.0.0.1:5000
```

Vessels send AIS messages every ~30 s. Terminal 1 (processor) will log ingest lines.

---

### Step 4 — (Optional) Run All 8 Scenarios

Used for thesis/evaluation. Requires processor running (Step 1). Stop the random
simulator (Step 3) first to avoid DB conflicts, or run in parallel (both write safely).

```bash
# Tick-scale 0.01 → ~10 minutes for all 8 scenarios
python scripts/run_all_scenarios.py --tick-scale 0.01
```

**Expected output:**
```
[runner] Processor reachable at 127.0.0.1:5000
[runner] Scenario 1/8: restricted_fishing.json ...  DONE (N records)
[runner] Scenario 2/8: position_jump.json ...        DONE (N records)
...
[runner] All 8 scenarios complete.
[runner] Ground truth written to: logs/ground-truth/ground_truth.jsonl
[runner] Evaluate with:
         python scripts/evaluate_detector_scenarios.py \
           --db data/db/ocean_guard.db \
           --truth logs/ground-truth/ground_truth.jsonl
```

---

### Step 5 — (Optional) Run Evaluator

```bash
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl
```

**Expected output (citable in thesis):**
```
=== Detector Evaluation ===
Ground truth records : 2367
Matched (±45 s)      : 2367 / 2367  (100.0%)

Field accuracy
  activity_state     : 100.0%
  risk_level         : 100.0%
  position_quality   : 100.0%

Scenario results
  restricted_fishing           : PASS
  position_jump                : PASS
  approach_restricted_then_enter: PASS
  near_restricted_turn_away    : PASS
  legal_trawler_zigzag         : PASS
  legal_purse_seine_circle     : PASS
  slow_transit_not_fishing     : PASS
  anchored_not_fishing         : PASS

Overall: 8/8 PASS
```

---

### Step 6 — Terminal 3: Launch Dashboard

```bash
cd dashboard && streamlit run main.py
```

Open browser at **http://localhost:8501**.

---

## 5. Expected Dashboard Outputs

### DuckDB Verification

After seeding or running live/scenario data, verify the database contents:

```bash
python scripts/verify_duckdb.py
```

Expected output includes row counts for `raw_vms`, `vessels_registry`,
`vessel_static`, and `zone_events`, plus `raw_vms` summary metrics:
violations, outside-zone rows, distinct vessels, and timestamp range.

### Dashboard Panels

| Panel | Expected content |
|---|---|
| Live map | ~500 vessel dots + heading arrows over Vietnamese EEZ |
| Maritime zones | EEZ boundary, 12 nm, 24 nm, internal waters overlays |
| Restricted zones | Red H3 hexagons in Gulf of Tonkin |
| IUU Violations | At least 1 vessel (MMSI 574000099) flagged `is_violation=true` |
| Outside monitoring zone | At least 1 vessel (MMSI 574000098) flagged `is_outside_zone=true` |
| Selected vessel trail | Coloured line (green→red by risk) + timestamp slider |
| Data health | All green when geo files present; yellow warnings if missing FAO/EEZ |

---

## 6. Troubleshooting

### Port 5000 already in use

```bash
# Find and kill process using port 5000
netstat -ano | findstr :5000          # Windows
lsof -i :5000 | grep LISTEN           # macOS/Linux
```

Or change the processor address:
```bash
# Terminal 1
SERVER_ADDR=127.0.0.1:5001 python run_ingest.py
# Terminal 2
SERVER_ADDR=127.0.0.1:5001 cargo run
```

---

### DuckDB file locked (only one writer allowed)

```
duckdb.duckdb.IOException: Could not set lock on file "data/db/ocean_guard.db"
```

Close all other Python processes that have the DB open (another processor, a notebook, etc.).

```bash
# Check which process holds the lock (Linux/macOS)
fuser data/db/ocean_guard.db
# Windows — check running Python processes
tasklist | findstr python
```

---

### Missing Parquet file (AIS 2024 layer)

```
FileNotFoundError: data/seeds/Data_AIS_VN_2024_Filtered.parquet
```

The AIS 2024 historical layer is required for the "Historical AIS" dashboard tab.
The file is committed in `data/seeds/`. If missing, re-clone the repo or restore from backup.

---

### Water mask not loading

```
[WARNING] Water mask not found, all positions treated as water
```

Expected path: `data/seeds/vietnam_water_h3_res9.json`.
File is committed in the repo. Run `git status data/seeds/` to verify.

---

### Dashboard shows empty map after seed

Refresh browser (F5). If still empty: confirm processor wrote rows:
```bash
python -c "import duckdb; c=duckdb.connect('data/db/ocean_guard.db',read_only=True); print(c.execute('SELECT COUNT(*) FROM raw_vms').fetchone())"
```

---

### Simulator connects but no DB rows appear

Verify processor is running first — simulator silently retries TCP connection until
the processor is up. Check Terminal 1 for `[INFO] TCP server listening`.

---

### cargo run takes too long / Rust not found

```bash
# Install Rust (if not present)
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
# Build release for faster startup on next run
cargo build --release --manifest-path sim-rust/Cargo.toml
./sim-rust/target/release/sim-rust
```

---

## 7. Quick Reference — Exact Commands

```bash
# 0. Install deps (once)
pip install -r requirements.txt

# 1. Reset DB
rm data/db/ocean_guard.db

# 2. Terminal 1 — Processor
cd processor-py && python run_ingest.py

# 3. Seed history (optional, recommended)
python scripts/seed_history.py --vessels 500 --tick-secs 30

# 4. Verify DuckDB contents
python scripts/verify_duckdb.py

# 5. Terminal 2 — Random simulator (live demo)
cd sim-rust && cargo run

# 6. Run all 8 scenarios + evaluator (thesis evaluation)
python scripts/run_all_scenarios.py --tick-scale 0.01
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl

# 7. Terminal 3 — Dashboard
cd dashboard && streamlit run main.py
# → http://localhost:8501
```
