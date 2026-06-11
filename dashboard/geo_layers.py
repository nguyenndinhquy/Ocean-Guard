"""
Load real Vietnam maritime boundaries from GeoPackage data files.
Returns pydeck-compatible path records for PathLayer rendering.

Sources (data/):
  eez_v12.gpkg            — EEZ 200 nm  (Marine Regions v12)
  eez_12nm_v4.gpkg        — Lãnh hải 12 nm
  eez_24nm_v4.gpkg        — Vùng tiếp giáp 24 nm
  eez_internal_waters_v4.gpkg — Nội thủy
  World_Fao_Zones.shp     — Vùng đánh cá FAO (zone 71 — Tây Thái Bình Dương)
"""

import os
import geopandas as gpd

_DATA_ROOT = os.path.join(os.path.dirname(__file__), "..", "data")
EEZ_DIR    = os.path.join(_DATA_ROOT, "geo", "eez")
FAO_DIR    = os.path.join(_DATA_ROOT, "geo", "fao")


def _geom_to_paths(geom, tolerance: float = 0.02) -> list[list]:
    """
    Simplify a Polygon / MultiPolygon and return a list of coordinate rings,
    each ring is [[lon, lat], ...].  Interior holes are included (islands, etc.)
    only when they have ≥ 4 vertices after simplification.
    """
    paths = []

    polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]

    for poly in polys:
        s = poly.simplify(tolerance, preserve_topology=True)
        ext = list(s.exterior.coords)
        if len(ext) < 3:
            continue
        paths.append([[lon, lat] for lon, lat in ext])
        # interior rings (islands / exclusions)
        for interior in s.interiors:
            ring = list(interior.coords)
            if len(ring) >= 4:
                paths.append([[lon, lat] for lon, lat in ring])

    return paths


def _load_vietnam(filepath: str, tolerance: float = 0.02) -> list[list]:
    """Read a GeoPackage, filter Vietnam rows, return simplified paths."""
    try:
        gdf = gpd.read_file(filepath)
        mask = (
            gdf.get("SOVEREIGN1", "").str.contains("Vietnam", na=False)
            | gdf.get("TERRITORY1", "").str.contains("Vietnam", na=False)
        )
        vn = gdf[mask]
        if vn.empty:
            return []
        return _geom_to_paths(vn.geometry.iloc[0], tolerance)
    except Exception as exc:
        print(f"[geo_layers] Could not load {filepath}: {exc}")
        return []


# ── Layer definitions ─────────────────────────────────────────────────────────
# Each entry: {"path": [[lon,lat],...], "name": str, "color": [R,G,B,A]}

def build_geo_boundary_layers() -> dict[str, list[dict]]:
    """
    Return a dict of layer_id → list of pydeck path records.

    Layers:
        eez_200nm         — EEZ 200 nm boundary  (gold)
        territorial_12nm  — Lãnh hải 12 nm       (cyan)
        contiguous_24nm   — Vùng tiếp giáp 24 nm (light green)
        internal_waters   — Nội thủy              (light blue)
    """
    layers: dict[str, list[dict]] = {}

    specs = [
        (
            "eez_200nm",
            "eez_v12.gpkg",
            "EEZ 200nm",
            [240, 180, 0, 230],   # gold
            0.02,
        ),
        (
            "territorial_12nm",
            "eez_12nm_v4.gpkg",
            "Lãnh hải 12nm",
            [0, 160, 200, 220],   # cyan
            0.01,
        ),
        (
            "contiguous_24nm",
            "eez_24nm_v4.gpkg",
            "Vùng tiếp giáp 24nm",
            [80, 200, 120, 180],  # light green
            0.01,
        ),
        (
            "internal_waters",
            "eez_internal_waters_v4.gpkg",
            "Nội thủy",
            [100, 180, 255, 160], # light blue
            0.005,
        ),
    ]

    for layer_id, filename, label, color, tol in specs:
        filepath = os.path.join(EEZ_DIR, filename)
        paths = _load_vietnam(filepath, tolerance=tol)
        if paths:
            layers[layer_id] = [
                {"path": p, "name": label, "color": color}
                for p in paths
            ]

    return layers


# ── FAO zone helper ───────────────────────────────────────────────────────────

def build_fao_zone_paths(zone_ids: list[int] | None = None) -> list[dict]:
    """
    Load FAO fishing zones and return pydeck path records.
    zone_ids: filter by zone number, e.g. [71] for Western Central Pacific.
    If None, return all zones.
    """
    filepath = os.path.join(FAO_DIR, "World_Fao_Zones.shp")
    try:
        fao = gpd.read_file(filepath)
        if zone_ids is not None:
            fao = fao[fao["zone"].isin(zone_ids)]

        records = []
        for _, row in fao.iterrows():
            paths = _geom_to_paths(row.geometry, tolerance=0.05)
            for p in paths:
                records.append({
                    "path": p,
                    "name": f"FAO Zone {row['zone']}",
                    "color": [255, 140, 0, 180],   # orange
                })
        return records
    except Exception as exc:
        print(f"[geo_layers] Could not load FAO zones: {exc}")
        return []
