# =============================================================================
# config.py — Cấu hình toàn bộ processor
#
# Nhiệm vụ:
#   Tập trung tất cả hằng số và tham số cấu hình vào 1 chỗ duy nhất.
#   Các module khác import từ đây, không hardcode giá trị rải rác.
# =============================================================================

import os
import json
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# ── Kết nối TCP ───────────────────────────────────────────────────────────────
HOST = "0.0.0.0"
PORT = 5000

# ── DuckDB ────────────────────────────────────────────────────────────────────
# Đường dẫn tương đối từ thư mục processor-py/
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH          = os.path.join(_ROOT, "data", "db", "ocean_guard.db")
VESSELS_CSV      = os.path.join(_ROOT, "data", "seeds", "vietnam_vessels.csv")
ZONES_JSON       = os.path.join(_ROOT, "data", "seeds", "restricted_zones_h3.json")
WATER_MASK_JSON  = os.path.join(_ROOT, "data", "seeds", "vietnam_water_h3_res7.json")

# ── Batching ──────────────────────────────────────────────────────────────────
# Ghi vào DB khi đủ BATCH_SIZE bản ghi HOẶC hết BATCH_TIMEOUT_SECS giây
BATCH_SIZE         = 100
BATCH_TIMEOUT_SECS = 5

# ── H3 Geofencing ─────────────────────────────────────────────────────────────
# Resolution 7 (~5 km hex) — cân bằng giữa độ chính xác và bộ nhớ
H3_RESOLUTION = 7

# Load từ data/seeds/restricted_zones_h3.json (3 vùng: Vịnh Bắc Bộ, Hoàng Sa, Trường Sa)
# Tổng ~37k cells; lookup O(1) bằng set membership
def _load_restricted_zones() -> set[str]:
    try:
        with open(ZONES_JSON, encoding="utf-8") as f:
            data = json.load(f)
        cells = set(data["all_cells"])
        print(f"[config] Loaded {len(cells):,} restricted zone H3 cells (res {data['resolution']})")
        return cells
    except FileNotFoundError:
        print(f"[config] WARNING: {ZONES_JSON} not found — RESTRICTED_ZONES empty")
        return set()

RESTRICTED_ZONES: set[str] = _load_restricted_zones()


def _load_water_cells() -> set[str]:
    try:
        with open(WATER_MASK_JSON, encoding="utf-8") as f:
            data = json.load(f)
        cells = set(data["all_cells"])
        print(f"[config] Loaded {len(cells):,} water mask H3 cells (res {data['resolution']})")
        return cells
    except FileNotFoundError:
        print(f"[config] WARNING: {WATER_MASK_JSON} not found — WATER_CELLS empty")
        return set()

WATER_CELLS: set[str] = _load_water_cells()

# ── Trip Logic ────────────────────────────────────────────────────────────────
# Nếu tàu không có tín hiệu quá TRIP_GAP_HOURS → bắt đầu chuyến đi mới
TRIP_GAP_HOURS = 6
