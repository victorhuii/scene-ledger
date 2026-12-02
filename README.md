# SceneLedger

[Recorded walkthrough](https://scene-ledger.pages.dev/) · [Architecture](ARCHITECTURE.md) · [Benchmarks](docs/benchmark/README.md) · [Audit](AUDIT.md) · [Deployment](DEPLOYMENT.md)

SceneLedger makes satellite scene searches replayable. It captures bounded Sentinel-2 metadata, finds the exact footprints intersecting a query area, and lets an analyst verify the same result after a new capture publishes.

An Earth-observation analyst might page through a result while the catalog changes. A stable cursor keeps that search on the capture it started with. Each page also carries a receipt and each scene keeps a link to its provider evidence. Existing STAC services help discover imagery. SceneLedger focuses on reproducible selection from versioned local observations. [Research](RESEARCH.md) · [Earth Search](https://github.com/Element84/earth-search)

![SceneLedger showing June page 2 after June–July becomes active, with an actual footprint and query area](docs/screenshots/desktop.png)

## Try the recorded walkthrough

1. Start with **June · page 1**.
2. Select **Publish June–July**, then **Continue June · page 2**. The active snapshot changes and the cursor continues to read June.
3. Select a scene to inspect its actual footprint, query area and Earth Search item. Expand the receipt to see the original filter and page hashes.
4. Open the latest capture and compare **14 → 30** local results. The 16 additions reflect a larger date window.

The hosted walkthrough uses recorded outputs from the local search engine. Arbitrary queries and local MCP calls run in the installed engine. [Public demo](https://scene-ledger.pages.dev/) · [Mobile screenshot](docs/screenshots/mobile.png) · [Reproduce the export](demo/README.md)

## How it works

```mermaid
flowchart LR
    A["Earth Search STAC pages"] --> B["Validate bounded capture"]
    B --> C["SQLite raw pages, revisions and snapshot membership"]
    C --> D["R-tree candidate selection"]
    D --> E["Shapely exact footprint test"]
    E --> F["Ordered page and receipt"]
    F --> G["Local CLI and stdio MCP"]
    F --> H["Recorded Pages walkthrough"]
```

- **Capture.** Bound each upstream operation by area, time and page limits. Store raw page hashes, canonical feature revisions and versioned membership.
- **Search.** Apply acquisition and cloud filters, prune by bounding box with SQLite R-tree, and then test exact polygon intersection with Shapely. Order by acquisition time, collection and item ID.
- **Pagination.** Bind the cursor to its snapshot, normalized filter and sort key with a catalog-local HMAC. A SQLite transaction updates the active snapshot while preserving earlier memberships.
- **Receipts.** Recompute a page hash from its query, snapshot and results. Compare two receipts with the same filter to explain local additions, absences and changed revisions. Use the item resource for a raw page hash and zero-based feature offset. [Architecture and trade-offs](ARCHITECTURE.md)

Built with Python, SQLite WAL/R-tree, Shapely/GEOS, the official MCP Python SDK, plain HTML/CSS/JavaScript and Cloudflare Pages.

## Measured evidence

Both exact paths matched the independent Python oracle on **36 ordered windows**. A separate macOS CoreGraphics check from raw provider features matched **234 results across all 12 real windows**. The synthetic publication trial returned all **1,000** original ordered IDs after promotion with zero duplicates or omissions. [Audit](AUDIT.md) · [Native check output](docs/audit/coregraphics.json)

| Cohort | Candidates, indexed / scan | Audit warm p95, indexed / scan |
| --- | ---: | ---: |
| 30 real Sentinel-2 scenes | 234 / 294 | 1.31 / 1.21 ms |
| 1,000 seeded synthetic scenes | 987 / 7,860 | 11.41 / 33.14 ms |
| 4,000 seeded synthetic scenes | 3,913 / 31,440 | 45.91 / 138.85 ms |

![Share of candidate examinations avoided by R-tree in the real and synthetic audit cohorts](docs/benchmark/candidates.png)

The 4,000-scene synthetic trial pruned **87.6%** of examined candidates before exact refinement. A full scan was slightly faster on the small real cohort in the audit rerun. The separate synthetic hole case produced a false positive under envelope-only search. Exact refinement removed it and preserved a true boundary touch. [Benchmarks and measurement conditions](docs/benchmark/README.md) · [Audit timing JSON](docs/audit/benchmark.json)

## Reproduce the capture

Requires Python 3.11+, Shapely and SQLite R-tree support. The release was verified with Python 3.14.2 on Apple Silicon.

```sh
git clone https://github.com/victorhuii/scene-ledger.git
cd scene-ledger
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install '.[mcp]'
python3 -m sceneledger capture --bbox=-121.8,37.4,-121.6,37.6 \
  --interval 2025-06-01T00:00:00Z/2025-07-01T00:00:00Z --page-size 4
python3 -m sceneledger capture --bbox=-121.8,37.4,-121.6,37.6 \
  --interval 2025-06-01T00:00:00Z/2025-08-01T00:00:00Z --page-size 4
python3 -m sceneledger list
```

The original captures observed 14 and 30 scenes. A new crawl has a new observation time and can see different upstream rows. Its snapshot IDs reflect the resulting local capture. [Original observation receipts](docs/captures/)

## Search and replay

```sh
python3 -m sceneledger search --filter examples/tri-valley.json --limit 4
python3 scripts/smoke_installed.py --db data/catalog.sqlite --filter examples/tri-valley.json
python3 -m unittest discover -s tests -v
```

The CLI returns a `next_cursor` and a page `receipt`. Continue with the original filter and page size. Save the receipt object for `replay`, or compare two saved receipts with `diff`. The walkthrough includes commands for all three operations. [Runnable walkthrough](WALKTHROUGH.md)

The local stdio server exposes `search_scenes`, `replay_receipt` and `diff_results`. Manifest and item resources supply evidence on demand. Configure a client to launch `python3 -m sceneledger --db /absolute/path/to/catalog.sqlite serve` with the environment's absolute Python path. All 21 tests passed after the audit fixes, including real SDK transport tests using local fixtures. [Wheel install and host configuration](DEPLOYMENT.md) · [CI](https://github.com/victorhuii/scene-ledger/actions)

## Repository

| Path | Contents |
| --- | --- |
| [sceneledger/](sceneledger/) | Capture, storage, spatial search, receipts, CLI and MCP |
| [benchmark/](benchmark/) | Oracle, timed workloads and CoreGraphics cross-check |
| [docs/](docs/) | Capture receipts, measurements, portfolio evidence and screenshots |
| [demo/](demo/) | Public replay, capture exporter and Pages bundle |
| [tests/](tests/) | Validation, exact geometry, recovery and integration checks |

## Scope and attribution

A bounded capture describes what the crawl observed locally. It cannot establish provider-wide completeness, upstream deletion or a same-window revision from this two-window comparison. Queries use valid non-antimeridian polygons, planar footprint intersection and instant UTC acquisitions. The benchmark covers one real region and one collection, plus larger synthetic workloads. [Audit boundaries](AUDIT.md) · [Portfolio evidence](docs/PORTFOLIO.md)

Contains modified Copernicus Sentinel data 2025. Element 84 Earth Search supplied the STAC metadata. Raw pages, imagery and the SQLite catalog stay outside the repository and Pages bundle. [Copernicus attribution](https://documentation.dataspace.copernicus.eu/FAQ.html) · [Earth Search](https://github.com/Element84/earth-search)
