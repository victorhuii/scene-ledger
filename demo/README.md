# Recorded SceneLedger walkthrough

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory demo
```

Open http://127.0.0.1:8000. The four buttons replay a June page, publication of the June–July snapshot, continuation of the June cursor and a new query against the newer snapshot. Choose a scene to inspect its actual footprint, query boundary and provider citation. The receipt disclosure carries the full snapshot and page hashes and the original search filter.

The capture script reprojects original features from the local catalog into a temporary database. It publishes June, reads two pages, publishes June–July, and reads the old cursor again. It checks that the continued page matches the pre-publication receipt, a replay, and a full-scan slice. It also checks that forcing the June cursor onto the June–July snapshot fails. The original catalog stays read-only during export.

With both original captures retained locally, run the following from the repository root.

```sh
python3 -m demo.export
cp docs/benchmark/results.json demo/benchmark.json
```

The frozen capture manifests supply the original snapshot IDs. A fresh Earth Search crawl produces new observation IDs and can observe a different source revision. The demo publishes selected item IDs, metadata, footprints, hashes and output from the two specific captures. Raw provider responses, raster assets, SQLite files and cursor signing keys stay local. The posted benchmark labels both seeded synthetic corpora separately from the real Earth Search measurement.

Contains modified Copernicus Sentinel data 2025. Metadata from Element 84 Earth Search. [Desktop screenshot](../docs/screenshots/desktop.png) · [Mobile screenshot](../docs/screenshots/mobile.png) · [Benchmark details](../docs/benchmark/README.md)
