"""
reset_db.py — Xoá và tạo lại DB sạch, sau đó seed dữ liệu tĩnh.

Usage:
    cd processor-py && python reset_db.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from config import DB_PATH
from storage import DuckDBWriter
from init_vessels_registry import load_vessels_registry


def reset() -> None:
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"[reset] Removed {DB_PATH}")
    else:
        print(f"[reset] {DB_PATH} does not exist — creating fresh")

    DuckDBWriter(DB_PATH)
    print("[reset] Schema created (raw_vms + vessels_registry + indexes)")

    load_vessels_registry()
    print("[reset] Done.")


if __name__ == "__main__":
    reset()
