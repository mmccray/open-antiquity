# Atlas Packs Attribution

Relief tiles of the lands of the Bible, without names or marks, for Miqra's atlas.
Baked by Miqra's `scripts/bake_land.py`. The tiles as published here are under
CC BY 4.0. All they are made from is in the public domain; none of the sources'
makers endorses this project or the changes made.

## Levant (`levant.zip`)

30.80 to 33.60 N, 33.03 to 37.79 E, at 61.4 and 30.7 metres to a pixel.

| Source | Licence | Changes |
|---|---|---|
| [NASA Shuttle Radar Topography Mission Global 1 arc second V003 (SRTMGL1), NASA/USGS](https://doi.org/10.5067/MEASURES/SRTM/SRTMGL1.003) | [Public domain](https://data.usgs.gov/datacatalog/data/USGS:EROS5e83a3ee1af480c5) | Smoothed lightly, shaded and coloured by height |
| [Natural Earth 1:10m, version 5.1.2](https://www.naturalearthdata.com/) | [Public domain](https://www.naturalearthdata.com/about/terms-of-use/) | Shores smoothed; rivers cut to the stretch that bears the name, smoothed and drawn as tapering lines |

The heights are SRTM's: 17 tiles, N30 to N33 by E033 to E037. NASA filled the few gaps in
the radar's own heights (about 0.1% here) from other elevation models before it published
version 3. The sea, the lakes and the rivers (Jordan, Yarmuk, Jabbok, Arnon) are Natural
Earth's. The Kishon, the Besor, the Zered and the Brook of Egypt are not in Natural Earth,
and are not drawn.

`build.json` in the ZIP lists every file the tiles were made from, with its address and
SHA-256.

Made with Natural Earth.
