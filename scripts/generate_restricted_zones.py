#!/usr/bin/env python3
"""
generate_restricted_zones.py — Sinh restricted_zones_h3.json từ polygon nguồn.

Đọc data/seeds/restricted_zones.geojson, polyfill từng polygon sang H3 res-9,
ghi lại data/seeds/restricted_zones_h3.json với schema hiện tại:

    {
        "resolution": 9,
        "metadata":   { "generated_from": "...", "generated_at": "..." },
        "zones":      { "<zone_id>": ["<h3_cell>", ...], ... },
        "all_cells":  ["<h3_cell>", ...]
    }

Chạy: python scripts/generate_restricted_zones.py
"""

import json
import os
import sys
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

try:
    import h3
except ImportError:
    print("ERROR: h3 package chưa được cài. Chạy: pip install h3", file=sys.stderr)
    sys.exit(1)

ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC     = os.path.join(ROOT, "data", "seeds", "restricted_zones.geojson")
OUT     = os.path.join(ROOT, "data", "seeds", "restricted_zones_h3.json")
RES     = 9


def _polyfill(geometry: dict) -> list[str]:
    """Polyfill một GeoJSON geometry dict thành H3 cells (h3-py >= 4.x)."""
    try:
        return list(h3.geo_to_cells(geometry, RES))
    except AttributeError:
        # h3-py 3.x fallback
        return list(h3.polyfill_geojson(geometry, RES))


def main() -> None:
    # ── Load source GeoJSON ────────────────────────────────────────────────────
    if not os.path.exists(SRC):
        print(f"ERROR: không tìm thấy {SRC}", file=sys.stderr)
        sys.exit(1)

    with open(SRC, encoding="utf-8") as f:
        geojson = json.load(f)

    features = geojson.get("features", [])
    if not features:
        print("ERROR: GeoJSON không có feature nào.", file=sys.stderr)
        sys.exit(1)

    # ── Polyfill từng zone ─────────────────────────────────────────────────────
    zones: dict[str, list[str]] = {}
    for feat in features:
        props    = feat.get("properties", {})
        zone_id  = props.get("zone_id") or props.get("zone_name", "unknown")
        geometry = feat.get("geometry", {})

        cells = _polyfill(geometry)
        if not cells:
            print(f"  [WARN] zone '{zone_id}': 0 cells — kiểm tra polygon coordinates", file=sys.stderr)
        else:
            print(f"  {zone_id}: {len(cells):,} cells")
        zones[zone_id] = sorted(cells)

    # ── Validate: không có cell trùng giữa các zone ────────────────────────────
    seen: dict[str, str] = {}
    duplicates: list[tuple[str, str, str]] = []
    for zone_id, cells in zones.items():
        for c in cells:
            if c in seen:
                duplicates.append((c, seen[c], zone_id))
            else:
                seen[c] = zone_id

    if duplicates:
        print(f"\n[WARN] {len(duplicates)} cell(s) xuất hiện ở nhiều zone:", file=sys.stderr)
        for c, z1, z2 in duplicates[:5]:
            print(f"  {c}  ({z1} ∩ {z2})", file=sys.stderr)
        if len(duplicates) > 5:
            print(f"  ... và {len(duplicates) - 5} cell(s) khác", file=sys.stderr)

    # ── Build all_cells (union) ────────────────────────────────────────────────
    all_cells = sorted(seen.keys())

    # ── Validate tổng count ────────────────────────────────────────────────────
    zone_total = sum(len(v) for v in zones.values())
    union_total = len(all_cells)
    if zone_total != union_total:
        overlap = zone_total - union_total
        print(f"\n[INFO] {overlap} cell(s) bị overlap giữa các zone (bình thường nếu polygon tiếp giáp).")

    # ── Collect zone_metadata (display name + color) từ GeoJSON properties ────
    zone_metadata: dict[str, dict] = {}
    for feat in features:
        props   = feat.get("properties", {})
        zid     = props.get("zone_id") or props.get("zone_name", "unknown")
        zone_metadata[zid] = {
            "zone_name": props.get("zone_name", zid.replace("_", " ")),
            "zone_type": props.get("zone_type", "restricted"),
            "color":     props.get("color", [200, 40, 40, 55]),
        }

    # ── Write output ───────────────────────────────────────────────────────────
    output = {
        "resolution": RES,
        "metadata": {
            "generated_from": os.path.basename(SRC),
            "generated_at":   datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "zone_metadata": zone_metadata,
        "zones":         zones,
        "all_cells":     all_cells,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, separators=(",", ":"))

    print(f"\nXuất: {OUT}")
    print(f"  zones: {list(zones.keys())}")
    print(f"  tổng cells (union): {union_total:,}")


if __name__ == "__main__":
    main()
