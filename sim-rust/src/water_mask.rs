// =============================================================================
// water_mask.rs — Vietnam H3 res-9 water mask
//
// Loads data/seeds/vietnam_water_h3_res9.json (~6.4M cells).
// Empty mask (file missing) → is_water always returns true (no-op fallback).
// =============================================================================

use h3o::{CellIndex, LatLng, Resolution};
use std::collections::HashSet;

pub struct WaterMask {
    cells: HashSet<u64>,
}

impl WaterMask {
    /// Load from JSON path. On any error, returns a permissive empty mask.
    pub fn load(path: &str) -> Self {
        match Self::try_load(path) {
            Ok(m) => m,
            Err(e) => {
                log::warn!("Water mask not loaded ({}): vessel snapping disabled", e);
                Self {
                    cells: HashSet::new(),
                }
            }
        }
    }

    fn try_load(path: &str) -> Result<Self, Box<dyn std::error::Error + Send + Sync>> {
        let data = std::fs::read_to_string(path).map_err(|e| format!("cannot read {path}: {e}"))?;
        let val: serde_json::Value = serde_json::from_str(&data)?;
        let arr = val["all_cells"]
            .as_array()
            .ok_or("missing all_cells key in water mask JSON")?;
        let mut cells: HashSet<u64> = HashSet::with_capacity(arr.len());
        for item in arr {
            if let Some(s) = item.as_str() {
                if let Ok(cell) = s.parse::<CellIndex>() {
                    cells.insert(u64::from(cell));
                }
            }
        }
        Ok(Self { cells })
    }

    pub fn len(&self) -> usize {
        self.cells.len()
    }

    /// True when no file was loaded — every position is treated as water.
    pub fn is_empty(&self) -> bool {
        self.cells.is_empty()
    }

    /// Returns true when (lat, lon) falls in a water cell.
    /// Always returns true for an empty (disabled) mask.
    pub fn is_water(&self, lat: f64, lon: f64) -> bool {
        if self.cells.is_empty() {
            return true;
        }
        // The offshore Vinh Bac Bo restricted demo zone is outside the Vietnam EEZ
        // water seed, so keep it navigable without allowing the old land overlap.
        if (crate::config::RESTR_LAT_MIN..=crate::config::RESTR_LAT_MAX).contains(&lat)
            && (crate::config::RESTR_LON_MIN..=crate::config::RESTR_LON_MAX).contains(&lon)
        {
            return true;
        }
        match cell_at(lat, lon) {
            Some(c) => self.cells.contains(&u64::from(c)),
            None => false,
        }
    }

    /// Return the center (lat, lon) of the nearest water cell via expanding
    /// ring search (grid_ring_fast). Falls back to the original coordinates
    /// if nothing found within k=400 (~210 km at res-9).
    pub fn snap_to_nearest_water(&self, lat: f64, lon: f64) -> (f64, f64) {
        let origin = match cell_at(lat, lon) {
            Some(c) => c,
            None => return (lat, lon),
        };
        for k in 0u32..=400 {
            for cell in origin.grid_ring_fast(k).flatten() {
                if self.cells.contains(&u64::from(cell)) {
                    let center = LatLng::from(cell);
                    return (center.lat(), center.lng());
                }
            }
        }
        (lat, lon)
    }
}

fn cell_at(lat: f64, lon: f64) -> Option<CellIndex> {
    let ll = LatLng::new(lat, lon).ok()?;
    Some(ll.to_cell(Resolution::Nine))
}

// ─────────────────────────────────────────────────────────────────────────────
// Unit tests
// ─────────────────────────────────────────────────────────────────────────────
#[cfg(test)]
mod tests {
    use super::{LatLng, WaterMask};
    use h3o::CellIndex;
    use std::env;
    use std::fs;

    fn load_mask() -> WaterMask {
        // Path relative to sim-rust/ working directory during `cargo test`
        let candidates = [
            "../data/seeds/vietnam_water_h3_res9.json",
            "data/seeds/vietnam_water_h3_res9.json",
        ];
        for p in candidates {
            let m = WaterMask::load(p);
            if !m.is_empty() {
                return m;
            }
        }
        panic!("Could not load water mask for tests — run generate_water_mask.py first");
    }

    #[test]
    fn test_load_non_empty_when_file_exists() {
        let m = WaterMask::load("../data/seeds/vietnam_water_h3_res9.json");
        assert!(!m.is_empty(), "Water mask seed file should load");
        assert!(
            m.len() > 1_000_000,
            "Water mask should contain the generated res-9 Vietnam water cells"
        );
    }

    #[test]
    fn test_missing_file_returns_empty_permissive_mask() {
        let m = WaterMask::load("nonexistent_file_xyz123.json");
        assert!(m.is_empty());
        assert!(m.is_water(10.0, 106.0));
    }

    #[test]
    fn test_known_cell_returns_true_unknown_returns_false() {
        let path = env::temp_dir().join("ocean_guard_test_mask.json");
        fs::write(&path, r#"{"all_cells":["89414000003ffff"],"resolution":9}"#)
            .unwrap();

        let m = WaterMask::load(path.to_str().unwrap());
        assert!(!m.is_empty());

        let cell: CellIndex = "89414000003ffff".parse().unwrap();
        let center = LatLng::from(cell);
        assert!(m.is_water(center.lat(), center.lng()));
        assert!(!m.is_water(0.0, 0.0));

        let _ = fs::remove_file(path);
    }

    #[test]
    fn test_restr_zone_always_returns_true_for_nonempty_mask() {
        let path = env::temp_dir().join("ocean_guard_test_mask_restr.json");
        fs::write(&path, r#"{"all_cells":["89414000003ffff"],"resolution":9}"#)
            .unwrap();

        let m = WaterMask::load(path.to_str().unwrap());
        assert!(!m.is_empty());
        assert!(m.is_water(20.5, 109.0));
        assert!(!m.is_water(15.0, 100.0));

        let _ = fs::remove_file(path);
    }

    #[test]
    fn known_port_is_water() {
        let m = load_mask();
        // Vũng Tàu offshore (HOME_PORTS[0])
        assert!(
            m.is_water(10.25, 107.24),
            "Vung Tau offshore should be water"
        );
    }

    #[test]
    fn known_ground_is_water() {
        let m = load_mask();
        // Ngư trường Con Dao (FISHING_GROUNDS[0])
        assert!(m.is_water(8.8, 107.0), "Con Dao ground should be water");
    }

    #[test]
    fn inland_hanoi_is_not_water() {
        let m = load_mask();
        // Hanoi — inland, never water
        assert!(!m.is_water(21.03, 105.83), "Hanoi should NOT be water");
    }

    #[test]
    fn old_leizhou_restricted_target_is_not_water() {
        let m = load_mask();
        // Former V1 target on/near the Leizhou mainland, north of Hainan.
        assert!(
            !m.is_water(20.8, 110.0),
            "Old V1 target should not be treated as water"
        );
    }

    #[test]
    fn snap_returns_valid_water_cell() {
        let m = load_mask();
        // Hanoi → snap should give a water cell
        let (lat, lon) = m.snap_to_nearest_water(21.03, 105.83);
        assert!(
            m.is_water(lat, lon),
            "Snapped position ({lat},{lon}) should be water"
        );
    }

    #[test]
    fn all_home_ports_are_water() {
        use crate::config::HOME_PORTS;
        let m = load_mask();
        for (lat, lon, name) in HOME_PORTS {
            assert!(
                m.is_water(*lat, *lon),
                "HOME_PORT '{name}' ({lat},{lon}) should be water — update coordinates in config.rs"
            );
        }
    }

    #[test]
    fn all_fishing_grounds_are_water() {
        use crate::config::FISHING_GROUNDS;
        let m = load_mask();
        for (lat, lon, name) in FISHING_GROUNDS {
            assert!(
                m.is_water(*lat, *lon),
                "FISHING_GROUND '{name}' ({lat},{lon}) should be water — update coordinates in config.rs"
            );
        }
    }

    #[test]
    fn violator_home_and_ground_are_water() {
        use crate::config::{VIOLATOR_GROUND, VIOLATOR_HOME};
        let m = load_mask();
        assert!(
            m.is_water(VIOLATOR_HOME.0, VIOLATOR_HOME.1),
            "VIOLATOR_HOME ({},{}) should be water",
            VIOLATOR_HOME.0,
            VIOLATOR_HOME.1
        );
        assert!(
            m.is_water(VIOLATOR_GROUND.0, VIOLATOR_GROUND.1),
            "VIOLATOR_GROUND ({},{}) should be water",
            VIOLATOR_GROUND.0,
            VIOLATOR_GROUND.1
        );
    }
}
