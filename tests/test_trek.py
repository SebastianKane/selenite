"""Offline tests for the Trek client: tile math is exact and the catalog
parser holds against a saved fixture. Network-dependent behavior (fetching
real tiles) is deliberately untested here — a CI box shouldn't hammer
NASA, and the math is where the bugs were."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "moontrek"))
import trek  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixture-catalog.json")


def test_grid_dimensions():
    assert trek.grid(0) == (2, 1)
    assert trek.grid(7) == (256, 128)
    assert trek.grid(14) == (32768, 16384)


def test_tile_roundtrip_is_exact():
    for z in (0, 7, 12, 14):
        for lon, lat in ((0.0, 0.0), (-180.0, 90.0), (119.83, 6.55),
                         (179.9, -89.9)):
            c, r = trek.to_tile(lon, lat, z)
            lon2, lat2 = trek.to_lonlat(c, r, z)
            assert abs(lon - lon2) < 1e-9 and abs(lat - lat2) < 1e-9


def test_origin_and_orientation():
    # top-left of the world is tile (0,0); latitude grows downward in rows
    c, r = trek.to_tile(-180.0, 90.0, 5)
    assert c == 0.0 and r == 0.0
    _, r_eq = trek.to_tile(0.0, 0.0, 5)
    _, r_south = trek.to_tile(0.0, -45.0, 5)
    assert r_south > r_eq


def test_catalog_offline_filtering():
    raw = json.load(open(FIX))
    all_ = trek.catalog(raw=raw)
    assert len(all_) > 1000
    king = trek.catalog(query="king crater", raw=raw)
    labels = {x["productLabel"] for x in king}
    assert "LRO_NAC_Mosaic_06N120E_50cmp" in labels
    assert "LRO_NAC_RockAbnd_06N120E_200cmp" in labels
    assert all("king" in (x.get("title", "") + x.get("productLabel", "")).lower()
               or "06n120e" in x.get("productLabel", "").lower()
               for x in king)


def test_window_covers_requested_bounds():
    # the tile span computed for a window must contain the window
    lon0, lat0, lon1, lat1 = 119.80, 5.99, 119.86, 6.05
    z = 14
    fc0, fr1 = trek.to_tile(lon0, lat0, z)
    fc1, fr0 = trek.to_tile(lon1, lat1, z)
    assert fc0 < fc1 and fr0 < fr1
    # north edge (lat1) is the SMALLER row — the classic sign error
    assert fr0 == trek.to_tile(0, lat1, z)[1]
