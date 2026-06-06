#!/usr/bin/env python3
"""
generate_water_mask.py — Sinh vietnam_water_h3_res9.json từ các file GPKG EEZ.

Union toàn bộ polygon Việt Nam trong:
  eez_internal_waters_v4.gpkg
  eez_12nm_v4.gpkg
  eez_24nm_v4.gpkg
  eez_v12.gpkg

Sau đó polyfill H3 resolution 9 (~0.5 km/cell) để tạo water mask.

Chạy: python scripts/generate_water_mask.py
"""

import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import geopandas as gpd
import h3
import pandas as pd
from shapely.ops import unary_union

ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EEZ_DIR = os.path.join(ROOT, "data", "geo", "eez")
OUT     = os.path.join(ROOT, "data", "seeds", "vietnam_water_h3_res9.json")

RESOLUTION = 9
GPKG_FILES = [
    # eez_internal_waters_v4.gpkg intentionally excluded: its H3 polyfill creates
    # cells over the Mekong Delta interior and river mouths that appear on land in
    # the dashboard basemap. The 12nm + 24nm + EEZ zones already cover all sea areas.
    "eez_12nm_v4.gpkg",
    "eez_24nm_v4.gpkg",
    "eez_v12.gpkg",
]


def _geom_to_cells(geom) -> set[str]:
    """Polyfill một shapely geometry thành H3 cells (h3-py >= 4.x)."""
    geo = geom.__geo_interface__
    try:
        # h3-py 4.x
        return set(h3.geo_to_cells(geo, RESOLUTION))
    except AttributeError:
        # h3-py 3.x fallback
        return set(h3.polyfill_geojson(geo, RESOLUTION))


def main() -> None:
    all_geoms = []

    for fname in GPKG_FILES:
        path = os.path.join(EEZ_DIR, fname)
        if not os.path.exists(path):
            print(f"[SKIP] {fname} không tồn tại", file=sys.stderr)
            continue

        print(f"Đọc {fname} ...", flush=True)
        gdf = gpd.read_file(path)

        # Filter theo tên cột có trong Marine Regions GPKG (SOVEREIGN1 / TERRITORY1)
        def _vn_mask(col: str) -> pd.Series:
            if col in gdf.columns:
                return gdf[col].astype(str).str.contains("Vietnam", na=False)
            return pd.Series(False, index=gdf.index)

        mask = _vn_mask("SOVEREIGN1") | _vn_mask("TERRITORY1")
        vn = gdf[mask]
        if vn.empty:
            print(f"  [WARN] Không tìm thấy hàng Vietnam trong {fname}, bỏ qua")
            continue

        for geom in vn.geometry:
            if geom is not None and not geom.is_empty:
                all_geoms.append(geom)
        print(f"  Thêm {len(vn)} polygon(s)")

    if not all_geoms:
        print("LỖI: Không tìm thấy geometry nào", file=sys.stderr)
        sys.exit(1)

    print(f"\nUnion {len(all_geoms)} geometry ...", flush=True)
    union = unary_union(all_geoms)

    print(f"Polyfill H3 resolution {RESOLUTION} ...", flush=True)
    cells: set[str] = set()

    if union.geom_type == "MultiPolygon":
        geoms = list(union.geoms)
        for i, sub in enumerate(geoms, 1):
            cells |= _geom_to_cells(sub)
            if i % 5 == 0 or i == len(geoms):
                print(f"  {i}/{len(geoms)} sub-polygons — {len(cells):,} cells", flush=True)
    else:
        cells = _geom_to_cells(union)

    print(f"\nTổng: {len(cells):,} water cells")

    out = {
        "resolution": RESOLUTION,
        "description": "Vietnam EEZ + 24nm + 12nm + internal waters (H3 res-9)",
        "count": len(cells),
        "all_cells": sorted(cells),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"Đã lưu: {OUT}")


if __name__ == "__main__":
    main()
