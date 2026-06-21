"""Shared path constants for standalone scripts.

Import from here instead of computing Path(__file__).resolve().parent.parent
in every script individually.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "db" / "ocean_guard.db"
