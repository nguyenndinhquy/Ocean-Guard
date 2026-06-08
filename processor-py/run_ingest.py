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

import os
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import logging
from pathlib import Path


def _setup_logging() -> None:
    log_dir = Path(__file__).parent.parent / "logs" / "processor"
    log_dir.mkdir(parents=True, exist_ok=True)

    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
    }
    level_raw = os.environ.get("LOG_LEVEL", "INFO")
    level = level_map.get(level_raw.upper(), logging.INFO)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(level)

    # Terminal
    stream_h = logging.StreamHandler(sys.stdout)
    stream_h.setFormatter(fmt)
    root.addHandler(stream_h)

    # File
    file_h = logging.FileHandler(log_dir / "processor.log", encoding="utf-8")
    file_h.setFormatter(fmt)
    root.addHandler(file_h)

    logging.getLogger(__name__).log(
        max(level, logging.INFO),
        "Processor logging started: level=%s (LOG_LEVEL=%r)",
        logging.getLevelName(level),
        os.environ.get("LOG_LEVEL", "not set"),
    )


_setup_logging()

import config
from storage import DuckDBWriter
from transformer import VmsTransformer
from ingestor import TcpIngestor
from init_vessels_registry import ensure_vessels_registry

logger = logging.getLogger(__name__)


def main() -> None:
    logger.info("DuckDB  : %s", config.DB_PATH)
    logger.info("TCP     : %s:%s", config.HOST, config.PORT)
    logger.info("Batch   : %s records / %ss", config.BATCH_SIZE, config.BATCH_TIMEOUT_SECS)
    logger.info("H3 res  : %s", config.H3_RESOLUTION)
    logger.info("Zones   : %s restricted H3 cells", len(config.RESTRICTED_ZONES))
    logger.info("Mask    : %s water H3 cells", len(config.WATER_CELLS))

    writer      = DuckDBWriter(config.DB_PATH)
    ensure_vessels_registry()
    transformer = VmsTransformer(config.RESTRICTED_ZONES, config.WATER_CELLS)
    ingestor    = TcpIngestor(transformer, writer)

    logger.info("Đang chờ kết nối từ sim-rust tại %s:%s...", config.HOST, config.PORT)
    ingestor.run()


if __name__ == "__main__":
    main()
