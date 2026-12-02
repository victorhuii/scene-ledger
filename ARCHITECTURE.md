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
