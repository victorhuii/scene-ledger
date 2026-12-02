# Spatial search benchmark

SceneLedger tested 36 windows across one real Earth Search capture and two seeded synthetic corpora. Indexed exact search and full-scan exact search matched the independent rectangle/polygon oracle on every ordered result set. Keys include acquisition time, collection, item ID and revision hash.

| Cohort | Search path | Candidates across 12 windows | Warm p95 | Fresh-connection p95 |
| --- | --- | ---: | ---: | ---: |
| 30 Earth Search scenes | R-tree + exact | 234 | 1.15 ms | 2.30 ms |
| 30 Earth Search scenes | Scan + exact | 294 | 1.24 ms | 2.00 ms |
| 1,000 synthetic scenes | R-tree + exact | 987 | 11.62 ms | 11.97 ms |
| 1,000 synthetic scenes | Scan + exact | 7,860 | 33.44 ms | 34.36 ms |
| 4,000 synthetic scenes | R-tree + exact | 3,913 | 45.69 ms | 46.43 ms |
| 4,000 synthetic scenes | Scan + exact | 31,440 | 140.71 ms | 206.03 ms |

The 4,000-scene synthetic run pruned 87.6% of candidates before exact intersection. The 30-scene real run shows that opening a connection and setting up a query can outweigh the indexing benefit on a small catalog. Envelope-only timings and outcomes for all cohorts are in the machine-readable results. Those rectangular windows produced no false positives in this sample. The separate hole case caught one envelope false positive and preserved a true boundary touch in both exact implementations. [Raw measurements](results.json)

The publication fixture fetched page one with a 1,000-scene snapshot, forced a foreign-key rollback immediately before publishing a new 4,000-scene snapshot, then exhausted the old cursor. Every old ID appeared exactly once and in oracle order. The new snapshot added 3,000 synthetic scenes. The rollback and active-snapshot read took 84.29 ms. Publishing the new snapshot took 93.27 ms and grew the checkpointed SQLite main file by 5,541,888 bytes. Main file growth includes revision, membership and raw capture data and is separate from physical disk write volume. The original page receipt still verified. An official MCP stdio client matched local search, replay and item evidence on the observed Earth Search snapshot.

## Reproduce

Run from the repository root with the optional MCP dependency installed and a catalog captured using the README workflow.

```sh
python3 -m benchmark.run --db data/catalog.sqlite --output artifacts/benchmark.json --mcp
python3 -m unittest discover -s tests -v
```

The real cohort uses the active catalog snapshot. Its recorded provider observation is [June–July](../captures/june-july.json). A repeated acquisition may observe different upstream revisions. The synthetic generator uses a fixed seed and small axis-aligned rectangles. Each corpus has 12 deterministic query boxes with different widths. Alternate queries set an inclusive cloud maximum of 30; the rest allow unknown cloud cover. All methods apply the same time, cloud and ordering rules. The independent oracle checks segment crossings, rectangle corners and polygon vertices against raw footprint coordinates without GEOS. Targeted unit tests specify expected results for holes, boundary contact and multipolygon parts.

Recorded on Apple M1 Pro running macOS 15.7.3, CPython 3.14.2, SQLite 3.50.4, Shapely 2.1.2 and GEOS 3.13.1. Warm timings include request normalization, SQL, geometry and sort-key materialization over five passes per window. Fresh timings include opening and closing one SQLite connection per window. OS page caches were not deliberately cleared. The synthetic results describe this workload. They do not establish continental-scale behavior, index performance for arbitrary polygons, or remote latency.

The [candidate pruning figure](candidates.png) uses the independent audit rerun. Regenerate it with `python3 -m benchmark.plot_candidates` and Matplotlib 3.11.2. Timing and geometry results remain separate from candidate examination counts. [Audit report](../../AUDIT.md)
