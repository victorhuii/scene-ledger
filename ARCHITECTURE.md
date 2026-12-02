# Architecture

```mermaid
flowchart LR
    A[Earth Search pages] --> B[Bounded capture and raw hashes]
    B --> C[SQLite snapshot publication]
    C --> D[Time and envelope candidate filtering]
    D --> E[Exact polygon intersection]
    E --> F[Snapshot-bound cursor and receipt]
    F --> G[Local CLI and stdio MCP]
    F --> H[Recorded public walkthrough]
```

Acquisition follows only allowlisted Earth Search pagination links and caps pages and bytes. Reject incomplete crawls, pagination loops and conflicting duplicates before making a new snapshot visible. Exact item revisions retain source provenance. Keep raw captures and raster assets outside the public demo. Scenes use collection plus item ID. Pin each revision by its canonical source content. Model local snapshot membership separately so publishing a new capture preserves old searches.

SQLite indexes time and footprint envelopes. Shapely performs exact intersection on candidate footprints. Use a half-open UTC interval, inclusive cloud limit, and explicit handling of unknown cloud cover. Order by acquisition time, collection and item ID. Cursor integrity and binding must prevent cross-query or cross-snapshot reuse. Receipts bind the query, results and revisions to a named snapshot. Diffs describe local membership/revision changes.

The offline query service backs the CLI and local read-only MCP. One page of bounded results and item evidence supports an assistant's retrieval step. The launch scope needs neither an LLM nor a raster store. Phase 3 benchmarks validate exact set and order, pruning, latency, publication isolation and recovery. Cloudflare Pages serves approved static evidence. The installed wheel retains the live engine and read-only MCP server locally. [Deployment](DEPLOYMENT.md)

## Query flow and interface boundaries

```mermaid
sequenceDiagram
    participant Host as CLI or local MCP host
    participant Engine as SceneLedger search
    participant DB as SQLite snapshots
    participant Geo as Shapely
    Host->>Engine: Polygon, acquisition interval and optional cursor
    Engine->>DB: Resolve snapshot and filter candidate envelopes
    DB-->>Engine: Candidate revisions in stable key order
    Engine->>Geo: Check each footprint against query geometry
    Geo-->>Engine: Intersection result
    Engine-->>Host: Bounded page, cursor and receipt
    Host->>Engine: Replay receipt or read item evidence
    Engine->>DB: Verify page or resolve hashed provider record
    Engine-->>Host: Verified result and provenance
```

The CLI reads a local JSON filter. The MCP adapter exposes the same search service through stdio tool calls and adds read-only manifest and item resources. MCP supplies the interface for a tool-using host. Retrieval-augmented applications can pass scene evidence to a model as external context. SceneLedger performs deterministic retrieval and provenance verification with no embedding or text generation step. [Walkthrough](WALKTHROUGH.md) · [Client setup](DEPLOYMENT.md#install-the-local-wheel)

## Capture and storage implementation

`capture` accepts a bounded geographic box and closed provider date range. It follows same-origin GET pagination while checking that the request parameters remain fixed. A cap of 50 pages, 4 MiB per page, 32 MiB per capture and 5,000 unique scenes bounds the session. Conflicting repeated revisions, malformed footprints, unsupported datetime forms, pagination loops and mismatches with reported totals fail the capture before publication. The provider's time range is inclusive. Local querying uses half-open intervals.

The SQLite catalog deduplicates page blobs by raw SHA-256 and revisions by canonical feature SHA-256. Membership retains each scene's raw page fingerprint and zero-based feature position. A short WAL transaction writes the new snapshot, its members and the active pointer. Existing snapshots remain queryable. The manifest includes the provider request, observed time window, page URLs and hashes, total bytes and scene count. Local observation is the strongest completeness claim, because provider pages can change during a crawl.

[June receipt](docs/captures/june.json) · [June–July receipt](docs/captures/june-july.json)

## Exact queries and evidence

The search path validates nonempty GeoJSON Polygon or MultiPolygon inputs, finite longitude/latitude bounds and the requested maximum cloud value. It applies half-open UTC time filtering and an inclusive cloud cap. Null cloud measurements pass only when no cap was supplied. R-tree intersection prunes by envelopes and Shapely then checks the true planar polygon intersection, including boundary touches. The standalone tooling also exposes the full scan and envelope-only comparison paths. None of these paths uses imagery or remote network calls.

Cursor signatures bind the normalized query, page size, strategy, chosen snapshot and last returned acquisition/collection/item key. A cursor is tied to its local catalog. A receipt is portable to a catalog with the same snapshot and contains a SHA-256 of the exact page plus its boundaries. The receipt hash is re-computed by replay; it is not a digital signature. Diffs validate both receipts and compare every matched item on each snapshot for the same filter, even if the original page sizes differed. Local absence must not be presented as provider deletion.

The reader verifies each stored manifest against its snapshot ID. Replay checks the canonical JSON digest of the supplied receipt before rebuilding the page. Item evidence compares the stored projection, including its footprint and source URL, with the feature identified in the hashed provider page. These checks detect local inconsistencies. The operating system remains the trust boundary for anyone with catalog write access.

## Verification boundaries

The benchmark runs exact R-tree refinement, scan plus exact refinement, and envelope-only search with the same temporal and cloud predicates and stable sort. Independent Python rectangle/polygon comparison checks ordered keys and revisions without GEOS. An optional macOS CoreGraphics comparison reads raw STAC pages directly and checks all 12 real windows against the indexed results. Hand-specified hole, edge-touch and disjoint cases cover targeted behavior outside the regular rectangular benchmark windows. Original Earth Search captures are small, so larger latency and page-isolation measurements use seeded synthetic rectangles. [Benchmark](docs/benchmark/README.md)

## Recorded browser walkthrough

The browser loads a fixed projection of the original two captures. The exporter recreates the publication sequence in a temporary local database, verifies the old cursor before and after promotion, and cross-checks the continued page with the full scan. The frontend renders actual GeoJSON footprints in longitude and latitude and loads the recorded benchmark separately. Cursor tokens and raw pages stay local. [Demo reproduction](demo/README.md)

## Engineering choices and open limits

| Choice | Rationale |
| --- | --- |
| Snapshot membership in SQLite | An atomic active pointer and independent memberships preserve earlier results locally. A distributed catalog or object store would add operations before this workload demonstrates a need. |
| R-tree with exact refinement | The R-tree prunes candidates while Shapely resolves the geometry. A full scan is a simple reference and was slightly faster on the small real audit sample. |
| Keyset cursor and content receipt | The signed cursor preserves a local continuation. The receipt captures a portable way to verify exact content with the same underlying snapshot. |
| Static Pages replay with a local wheel | The public browser can inspect scenes without access to raw pages, signing keys, or the database. The installed CLI and MCP server own arbitrary queries. |

The audit verifies the original capture and synthetic interleaving at single-machine scale. Geographic coverage is limited to non-antimeridian planar footprints and instant acquisition times. Published capture IDs describe local observations. No remote availability or same-window upstream revision claims follow from the recorded comparison. [Independent audit](AUDIT.md) · [Measured results](docs/benchmark/README.md)
