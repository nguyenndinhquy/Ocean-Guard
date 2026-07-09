# =============================================================================
# config.py — Cấu hình toàn bộ processor
#
# Nhiệm vụ:
#   Tập trung tất cả hằng số và tham số cấu hình vào 1 chỗ duy nhất.
#   Các module khác import từ đây, không hardcode giá trị rải rác.
# =============================================================================

import logging
import os
import json
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

logger = logging.getLogger(__name__)

# ── Kết nối TCP ───────────────────────────────────────────────────────────────
HOST = "0.0.0.0"
PORT = 5000

# ── DuckDB ────────────────────────────────────────────────────────────────────
# Đường dẫn tương đối từ thư mục processor-py/
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH          = os.path.join(_ROOT, "data", "db", "ocean_guard.db")
VESSELS_CSV      = os.path.join(_ROOT, "data", "seeds", "vietnam_vessels.csv")
ZONES_JSON       = os.path.join(_ROOT, "data", "seeds", "restricted_zones_h3.json")
WATER_MASK_JSON  = os.path.join(_ROOT, "data", "seeds", "vietnam_water_h3_res9.json")

# ── Batching ──────────────────────────────────────────────────────────────────
# Ghi vào DB khi đủ BATCH_SIZE bản ghi HOẶC hết BATCH_TIMEOUT_SECS giây.
# Buffer là chung cho mọi kết nối (xem ingestor._writer_loop), nên BATCH_SIZE
# đo tổng bản ghi của cả đội tàu — một tick 500 tàu lấp đầy ngay một batch.
BATCH_SIZE         = 500
BATCH_TIMEOUT_SECS = 5

# ── H3 Geofencing ─────────────────────────────────────────────────────────────
# Resolution 9 (~0.5 km hex) — độ chính xác cao hơn cho boundary detection
H3_RESOLUTION = 9

# Load từ data/seeds/restricted_zones_h3.json (3 vùng: Vịnh Bắc Bộ, Hoàng Sa, Trường Sa)
# Lookup O(1) bằng set membership
def _load_restricted_zones() -> set[str]:
    try:
        with open(ZONES_JSON, encoding="utf-8") as f:
            data = json.load(f)
        cells = set(data["all_cells"])
        logger.info("Loaded %s restricted zone H3 cells (res %s)", f"{len(cells):,}", data['resolution'])
        return cells
    except FileNotFoundError:
        logger.warning("Restricted zones seed not found: %s — RESTRICTED_ZONES empty", ZONES_JSON)
        return set()

RESTRICTED_ZONES: set[str] = _load_restricted_zones()


def _load_water_cells() -> set[str]:
    try:
        with open(WATER_MASK_JSON, encoding="utf-8") as f:
            data = json.load(f)
        cells = set(data["all_cells"])
        logger.info("Loaded %s water mask H3 cells (res %s)", f"{len(cells):,}", data['resolution'])
        return cells
    except FileNotFoundError:
        logger.warning("Water mask seed not found: %s — WATER_CELLS empty", WATER_MASK_JSON)
        return set()

WATER_CELLS: set[str] = _load_water_cells()

# ── Trip Logic ────────────────────────────────────────────────────────────────
# Nếu tàu không có tín hiệu quá TRIP_GAP_HOURS → bắt đầu chuyến đi mới
TRIP_GAP_HOURS = 6
