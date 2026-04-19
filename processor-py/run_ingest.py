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

import config
from storage import DuckDBWriter
from transformer import VmsTransformer
from ingestor import TcpIngestor


def main() -> None:
    print(f"🗄️  DuckDB  : {config.DB_PATH}")
    print(f"🌐 TCP     : {config.HOST}:{config.PORT}")
    print(f"📦 Batch   : {config.BATCH_SIZE} records / {config.BATCH_TIMEOUT_SECS}s")
    print(f"🗺️  H3 res  : {config.H3_RESOLUTION}")
    print(f"🚫 Zones   : {len(config.RESTRICTED_ZONES)} restricted H3 cells")

    writer      = DuckDBWriter(config.DB_PATH)
    transformer = VmsTransformer(config.RESTRICTED_ZONES)
    ingestor    = TcpIngestor(transformer, writer)

    print(f"\n⏳ Đang chờ kết nối từ sim-rust tại {config.HOST}:{config.PORT}...\n")
    ingestor.run()


if __name__ == "__main__":
    main()
