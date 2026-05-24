# =============================================================================
# run_ingest.py — Entry point của processor
#
# Nhiệm vụ:
#   Khởi tạo các thành phần (DuckDBWriter, VmsTransformer, TcpIngestor)
#   và bắt đầu vòng lặp nhận dữ liệu.
#
# Cách chạy:
#   cd processor-py && python run_ingest.py
# =============================================================================

import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import config
from storage import DuckDBWriter
from transformer import VmsTransformer
from ingestor import TcpIngestor
from init_vessels_registry import ensure_vessels_registry


def main() -> None:
    print(f"[DB]    DuckDB  : {config.DB_PATH}")
    print(f"[NET]   TCP     : {config.HOST}:{config.PORT}")
    print(f"[BATCH] Batch   : {config.BATCH_SIZE} records / {config.BATCH_TIMEOUT_SECS}s")
    print(f"[H3]    H3 res  : {config.H3_RESOLUTION}")
    print(f"[ZONES] Zones   : {len(config.RESTRICTED_ZONES)} restricted H3 cells")
    print(f"[WATER] Mask    : {len(config.WATER_CELLS)} water H3 cells")

    writer      = DuckDBWriter(config.DB_PATH)
    ensure_vessels_registry()
    transformer = VmsTransformer(config.RESTRICTED_ZONES, config.WATER_CELLS)
    ingestor    = TcpIngestor(transformer, writer)

    print(f"\n⏳ Đang chờ kết nối từ sim-rust tại {config.HOST}:{config.PORT}...\n")
    ingestor.run()


if __name__ == "__main__":
    main()
