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

The offline query service backs the CLI and local read-only MCP. One page of bounded results and item evidence supports an assistant's retrieval step. The launch scope needs neither an LLM nor a raster store. Phase 3 benchmarks validate exact set and order, pruning, latency, publication isolation and recovery. Cloudflare can serve approved static evidence while the installed engine stays local.

## Capture and storage implementation

`capture` accepts a bounded geographic box and closed provider date range. It follows same-origin GET pagination while checking that the request parameters remain fixed. A cap of 50 pages, 4 MiB per page, 32 MiB per capture and 5,000 unique scenes bounds the session. Conflicting repeated revisions, malformed footprints, unsupported datetime forms, pagination loops and mismatches with reported totals fail the capture before publication. The provider's time range is inclusive. Local querying uses half-open intervals.

The SQLite catalog deduplicates page blobs by raw SHA-256 and revisions by canonical feature SHA-256. Membership retains each scene's raw page fingerprint and zero-based feature position. A short WAL transaction writes the new snapshot, its members and the active pointer. Existing snapshots remain queryable. The manifest includes the provider request, observed time window, page URLs and hashes, total bytes and scene count. Local observation is the strongest completeness claim, because provider pages can change during a crawl.

[June receipt](docs/captures/june.json) · [June–July receipt](docs/captures/june-july.json)
