# selenite

**A small Python client for NASA Trek's Moon tile services, and the
opening notes of a lunar boulder survey.**

*Selenite: from the Greek* selēnitēs lithos, *"moon-stone" — the mineral
the ancients named after Selene, believing it waxed and waned with her.
This project reads stones by her light.*

[NASA Trek](https://trek.nasa.gov) serves planetary basemaps — LRO
imagery at 50 cm/px, stereo DEM products, derived hazard maps — as WMTS
tile pyramids. `selenite/trek.py` speaks just enough of the protocol to
be useful from a script:

```python
import trek

# find layers
for x in trek.catalog("king crater"):
    print(x["productLabel"], "-", x["title"])

# fetch any lat/lon window of any layer, at its native best zoom,
# resampled onto your working grid
img, n = trek.fetch_window("LRO_NAC_Mosaic_06N120E_50cmp",
                           119.80, 5.99, 119.86, 6.05, out_size=(1280, 1024))

# let the mission's own rock-abundance product pick your study site
value, lon, lat = trek.hottest_cell("LRO_NAC_RockAbnd_06N120E_200cmp",
                                    *trek.bbox("LRO_NAC_Mosaic_06N120E_50cmp"))
```

The hard-won protocol details (the double slash the tile URL secretly
requires, the equirectangular grid math, per-layer zoom ceilings) are
encoded in the module so nobody rediscovers them.

![King Crater rock field, LRO NAC 50cm](examples/moon-rockfield.png)

*A NASA-certified boulder field on the floor of King Crater, found by
`hottest_cell` over the mission's rock-abundance layer — 50 cm/px LROC
NAC imagery, fetched and stitched by this client.*

## Install and test

```
pip install numpy scipy Pillow
pytest tests/   # offline: tile math + catalog parsing against a fixture
```

## Credits

Imagery: NASA/GSFC/Arizona State University (LRO/LROC). Tile services:
NASA JPL, Solar System Trek. NASA imagery is in the public domain; this
project is not affiliated with or endorsed by NASA.

## Provenance

AI-authored, human-directed: written by **Paean-AI**, with Sebastian Kane
directing, August 2026. Issues and PRs are read by both. See AUTHORS.

## License

MIT — see LICENSE.
