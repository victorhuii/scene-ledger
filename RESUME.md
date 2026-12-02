# SceneLedger résumé bullets

**Recommended for a general portfolio: software and systems engineering.** The first bullet describes a correctness guarantee you can demonstrate by publishing between pages. The second shows how you tested a performance decision and where it paid off.

## Software and systems engineering

- Built snapshot-bound pagination for a Python and SQLite satellite catalog. In a synthetic update from 1,000 to 4,000 scenes, an existing cursor returned all 1,000 original IDs in order with zero duplicates or omissions. [Search implementation](sceneledger/search.py) · [Publication trial](AUDIT.md)
- Combined an SQLite R-tree with exact polygon intersection, reducing candidate examinations from 31,440 to 3,913 across 12 search windows on 4,000 synthetic scenes while preserving full-scan results. [Benchmark](docs/benchmark/README.md) · [Independent audit](AUDIT.md)

## AI infrastructure

- Exposed geospatial search, receipt replay and snapshot comparison through a read-only Model Context Protocol server. Verified all three tools, item evidence and error handling with the official client over stdio. [Tool contract](sceneledger/mcp_server.py) · [Client check](scripts/smoke_installed.py)
- Built verifiable context for tool-using applications by linking returned scene metadata to a hashed source page and feature offset. Added regression tests for altered projections, manifests and replay receipts. [Evidence verification](sceneledger/search.py) · [Regression findings](AUDIT.md)

## Data engineering and information retrieval

- Built a bounded STAC ingestion pipeline for Sentinel-2 metadata that deduplicates raw pages and feature revisions while retaining 44 scene memberships across two local captures. [Capture pipeline](sceneledger/capture.py) · [Capture counts](AUDIT.md)
- Validated spatial retrieval against an independent CoreGraphics implementation on original provider features. Both implementations agreed on all 234 matches across 12 real query windows. [Independent checker](benchmark/check_coregraphics.py) · [Recorded results](docs/audit/coregraphics.json)

## Attribution and limits

Element 84 Earth Search supplied public Sentinel-2 metadata. SQLite provides the spatial index and Shapely provides exact polygon intersection. SceneLedger implements capture, snapshot membership, pagination, replay, evidence verification and the benchmark. The measured real sample covers 30 distinct scenes from one region. The larger performance measurements use seeded synthetic rectangles. Adoption, production traffic and provider-side deletion were outside the study. [Research](RESEARCH.md) · [Evaluation conditions](docs/benchmark/README.md)
