# SceneLedger

SceneLedger records bounded Sentinel-2 catalog captures and lets an analyst reproduce exactly which scene IDs a spatial query returned.

See the [architecture](ARCHITECTURE.md), [research](RESEARCH.md) and [roadmap](ROADMAP.md).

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
