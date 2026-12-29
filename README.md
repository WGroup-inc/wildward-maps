# Wildward map regions

Offline vector maps downloaded by the Wildward app.

- **v1** release: Vietnam regions (PMTiles, OpenMapTiles schema), used by app 1.0.x.
- **world-YYYYMMDD** releases: the whole world, cut from a [Protomaps](https://protomaps.com) basemap build
  (PMTiles, Protomaps schema, zoom 0-15) into pieces under 2 GB. `world.json` lists the pieces by
  tile `z/x/y`; the app finds the piece that holds a position and downloads only the area around it
  with HTTP range requests. The app reads the fixed URL `releases/download/world/world.json`,
  which each run repoints at the newest build.

## Building a world release

Actions → **World map** → Run workflow (optionally a Protomaps build date). The workflow
([`.github/workflows/world.yml`](.github/workflows/world.yml)):

1. `world/plan.py` sizes the z4 tile grid with `pmtiles extract --dry-run`, splits tiles over 1.8 GB,
   merges small neighbours, and writes `plan.json`.
2. `world/cut.py` runs in parallel batches: extract one piece → upload to the release → delete it.
   Reruns skip pieces that are already uploaded.
3. `world/manifest.py` writes `world.json` with the real file sizes.

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0): https://www.openstreetmap.org/copyright.
Basemap tiles built by Protomaps (https://protomaps.com).
