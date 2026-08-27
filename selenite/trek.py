#!/usr/bin/env python3
"""trek.py — a small client for NASA Trek WMTS tile services.

NASA Trek (trek.nasa.gov) serves planetary basemaps — LRO imagery, DEMs,
derived hazard products — as WMTS tile pyramids. This module speaks just
enough of the protocol to be useful from a script: search the layer
catalog, read a layer's zoom range, and fetch any lat/lon window as a
stitched numpy array, resampled to the grid you ask for.

Hard-won details encoded here rather than rediscovered:
  - the tile URL wants a DOUBLE slash after the version and .png regardless
    of what the sample URLs suggest;
  - the equirectangular grid at zoom z is 2^(z+1) columns x 2^z rows over
    360 x 180 degrees, origin at (-180, +90);
  - different layers top out at very different zooms (50cm imagery at 14,
    2m DEM products at 12, regional priors at 7) — always ask the layer.

Imagery credit: NASA/GSFC/Arizona State University (LRO/LROC); NASA JPL
Trek for the services. NASA imagery is in the public domain.
"""
import io
import json
import re
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image

CATALOG_URL = ("https://trek.nasa.gov/moon/TrekServices/ws/index/eq/"
               "searchItems?start=0&rows=2147483647&facetKeys="
               "itemType%7CproductCat2%7CserviceTypes%7CthumbnailURLDir"
               "&facetValues=product%7C-%28DEM%20ConfidenceRaw%20Slope%29"
               "%7CMosaic%7C%5B%2A%20TO%20%2A%5D")
TILE_URL = ("https://trek.nasa.gov/tiles/Moon/EQ/{layer}/1.0.0//default/"
            "default028mm/{z}/{row}/{col}.png")
CAPS_URL = ("https://trek.nasa.gov/tiles/Moon/EQ/{layer}/1.0.0/"
            "WMTSCapabilities.xml")


def _get(url, timeout=30):
    return urllib.request.urlopen(url, timeout=timeout).read()


def catalog(query=None, raw=None):
    """The Moon layer catalog as a list of dicts (title, productLabel, ...).
    `query` filters case-insensitively over title+label. Pass `raw` (a
    parsed catalog JSON) to work offline from a saved copy."""
    d = raw if raw is not None else json.loads(_get(CATALOG_URL, 60))
    docs = d["response"]["docs"]
    if query:
        q = query.lower()
        docs = [x for x in docs
                if q in (x.get("title", "") + x.get("productLabel", "")).lower()]
    return docs


def max_zoom(layer):
    """Highest TileMatrix identifier a layer serves."""
    xml = _get(CAPS_URL.format(layer=layer)).decode("utf-8", "replace")
    ids = [int(m) for m in
           re.findall(r"<ows:Identifier>(\d+)</ows:Identifier>", xml)]
    if not ids:
        raise ValueError(f"no TileMatrix identifiers for {layer}")
    return max(ids)


def bbox(layer):
    """(lon0, lat0, lon1, lat1) of a layer's coverage."""
    xml = _get(CAPS_URL.format(layer=layer)).decode("utf-8", "replace")
    lo = re.search(r"<ows:LowerCorner>([-\d.]+) ([-\d.]+)", xml)
    hi = re.search(r"<ows:UpperCorner>([-\d.]+) ([-\d.]+)", xml)
    if not (lo and hi):
        raise ValueError(f"no bounding box for {layer}")
    return (float(lo.group(1)), float(lo.group(2)),
            float(hi.group(1)), float(hi.group(2)))


def grid(z):
    """(cols, rows) of the equirectangular grid at zoom z."""
    return 2 ** (z + 1), 2 ** z


def to_tile(lon, lat, z):
    """Fractional (col, row) of a lon/lat at zoom z."""
    cols, rows = grid(z)
    return (lon + 180.0) / 360.0 * cols, (90.0 - lat) / 180.0 * rows


def to_lonlat(col, row, z):
    """Inverse of to_tile."""
    cols, rows = grid(z)
    return col / cols * 360.0 - 180.0, 90.0 - row / rows * 180.0


def fetch_tile(layer, z, row, col, timeout=25):
    """One 256px tile as an RGB array, or None where the pyramid is empty."""
    url = TILE_URL.format(layer=layer, z=z, row=row, col=col)
    try:
        return np.asarray(Image.open(io.BytesIO(_get(url, timeout)))
                          .convert("RGB"))
    except Exception:
        return None


def fetch_window(layer, lon0, lat0, lon1, lat1, z=None, out_size=None,
                 timeout=25):
    """A lat/lon window of a layer, stitched and cropped to the exact
    bounds. z defaults to the layer's max zoom. out_size=(w,h) resamples
    onto your target grid — how two layers of different resolution are
    brought into registration. Returns (array, tiles_fetched)."""
    if z is None:
        z = max_zoom(layer)
    fc0, fr1 = to_tile(lon0, lat0, z)
    fc1, fr0 = to_tile(lon1, lat1, z)
    c0, c1 = int(fc0), int(np.ceil(fc1))
    r0, r1 = int(fr0), int(np.ceil(fr1))
    big = Image.new("RGB", ((c1 - c0) * 256, (r1 - r0) * 256))
    ok = 0
    for r in range(r0, r1):
        for c in range(c0, c1):
            t = fetch_tile(layer, z, r, c, timeout)
            if t is not None:
                big.paste(Image.fromarray(t), ((c - c0) * 256, (r - r0) * 256))
                ok += 1
    x0 = (fc0 - c0) * 256
    x1 = (fc1 - c0) * 256
    y0 = (fr0 - r0) * 256
    y1 = (fr1 - r0) * 256
    out = big.crop((int(x0), int(y0), int(np.ceil(x1)), int(np.ceil(y1))))
    if out_size:
        out = out.resize(out_size, Image.LANCZOS)
    return np.asarray(out), ok


def hottest_cell(layer, lon0, lat0, lon1, lat1, z=None, smooth=5):
    """Scan a prior layer (e.g. a rock-abundance product) over a window and
    return (value, lon, lat) of its highest smoothed cell — letting the
    mission's own science pick your site instead of a texture guess."""
    from scipy import ndimage as ndi
    if z is None:
        z = max_zoom(layer)
    fc0, fr1 = to_tile(lon0, lat0, z)
    fc1, fr0 = to_tile(lon1, lat1, z)
    best = (0.0, None, None)
    for r in range(int(fr0), int(np.ceil(fr1)) + 1):
        for c in range(int(fc0), int(np.ceil(fc1)) + 1):
            t = fetch_tile(layer, z, r, c)
            if t is None:
                continue
            sm = ndi.uniform_filter(t.mean(axis=-1), smooth)
            v = float(sm.max())
            if v > best[0]:
                yy, xx = np.unravel_index(np.argmax(sm), sm.shape)
                lon, lat = to_lonlat(c + xx / 256.0, r + yy / 256.0, z)
                best = (v, lon, lat)
    return best
