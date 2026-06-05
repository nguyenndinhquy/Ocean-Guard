"""
reset_db.py — Xoá và tạo lại DB sạch, sau đó seed dữ liệu tĩnh.

Usage:
    cd processor-py && python reset_db.py
"""

import logging
import os
import sys

# ── Standalone logging ────────────────────────────────────────────────────────
# Must be configured BEFORE importing config: config.py calls logger.info /
# logger.warning at import time while loading H3 seed files.
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )

sys.path.insert(0, os.path.dirname(__file__))
from config import DB_PATH
from storage import DuckDBWriter
from init_vessels_registry import load_vessels_registry

logger = logging.getLogger(__name__)


def reset() -> None:
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        logger.info("Removed %s", DB_PATH)
    else:
        logger.info("%s does not exist — creating fresh", DB_PATH)

    DuckDBWriter(DB_PATH)
    logger.info("Schema created (raw_vms + vessels_registry + indexes)")

    load_vessels_registry()
    logger.info("Done.")


if __name__ == "__main__":
    reset()
