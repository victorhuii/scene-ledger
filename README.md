# SceneLedger

SceneLedger records bounded Sentinel-2 catalog captures and lets an analyst reproduce exactly which scene IDs a spatial query returned.

See the [architecture](ARCHITECTURE.md), [research](RESEARCH.md) and [roadmap](ROADMAP.md).

## Recorded replay

[Open the hosted walkthrough](https://scene-ledger.pages.dev/) · [Install and deployment](DEPLOYMENT.md)

Watch an old June cursor continue after June–July becomes active. Select scenes to inspect their footprints, then compare receipts and local membership. [Demo instructions](demo/README.md) · [Desktop screenshot](docs/screenshots/desktop.png) · [Mobile screenshot](docs/screenshots/mobile.png)

## Reproduce the capture

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
python3 -m sceneledger capture --bbox=-121.8,37.4,-121.6,37.6 --interval 2025-06-01T00:00:00Z/2025-07-01T00:00:00Z --page-size 4
python3 -m sceneledger capture --bbox=-121.8,37.4,-121.6,37.6 --interval 2025-06-01T00:00:00Z/2025-08-01T00:00:00Z --page-size 4
python3 -m sceneledger list
python3 -m unittest discover -s tests -v
```

The observed June capture held 14 scenes in 5 pages. The June–July capture held 30 scenes in 9 pages. This is a comparison of different date windows in the same area. The capture manifests preserve page hashes and times. A fresh run has new observation times and can see different upstream content. [Capture manifests](docs/captures)

Contains modified Copernicus Sentinel data 2025. The captures use metadata supplied by Element 84 Earth Search and download no raster assets. Raw pages and the local catalog remain outside Git. [Earth Search](https://github.com/Element84/earth-search) · [Copernicus attribution FAQ](https://documentation.dataspace.copernicus.eu/FAQ.html)

## Search and replay

```sh
python3 -m sceneledger search --filter examples/tri-valley.json --limit 4
python3 -m sceneledger list
python3 -m pip install -e '.[mcp]'
python3 -m sceneledger --db data/catalog.sqlite serve
```

Use `--snapshot` to select a prior capture. Pass `next_cursor` back with the original query parameters and limit. Across new publications, a cursor continues to read the snapshot that issued it. Save the result's `receipt` object as JSON and pass it to `python3 -m sceneledger replay receipt.json`. To compare entire result sets, save a receipt from each snapshot for the same filter and run `python3 -m sceneledger diff before.json after.json`. The observed June versus June–July comparison added 16 scenes to the local result set, with zero removals and zero changed revisions.

The optional MCP server exposes `search_scenes`, `replay_receipt` and `diff_results` over stdio. Read the active manifest at `scene://catalog/active`, a pinned manifest at `scene://snapshot/{snapshot}/manifest`, and item evidence at `scene://snapshot/{snapshot}/item/{collection}/{item_id}`. Evidence resolves the raw page hash and verifies the canonical revision before returning the footprint.

## Verify and benchmark

Run the benchmark after the two captures above. This uses the active catalog snapshot, creates synthetic comparison catalogs in a temporary directory and never downloads imagery.

```sh
python3 -m benchmark.run --db data/catalog.sqlite --output artifacts/benchmark.json --mcp
```

The measured 30-scene Earth Search cohort and the 1,000- and 4,000-scene synthetic cohorts produced no ordered-result disagreements with the independent rectangle oracle. An explicit hole fixture demonstrated the false positive that exact footprint refinement removed. [Methods and measurements](docs/benchmark/README.md)
