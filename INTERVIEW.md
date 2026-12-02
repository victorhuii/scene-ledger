# SceneLedger interview guide

## 30-second explanation

“Imagine fetching page one of a satellite search on Monday and page two after the catalog updates. Which version of the data does that second page describe? SceneLedger pins the query to a local snapshot and gives each page a receipt. I tested it by publishing a larger synthetic snapshot midway through pagination. The existing cursor still returned every one of the original 1,000 scene IDs, in order, exactly once.” [Publication experiment](AUDIT.md) · [Public walkthrough](https://scene-ledger.pages.dev/)

## Two-minute recruiter explanation

**0:00–0:35 · Start with the analyst.** Open the public walkthrough. A satellite scene has a footprint, acquisition time and an estimated cloud percentage. An analyst might select scenes to study a region, then ask a colleague to reproduce the selection weeks later. Element 84 already lets people discover scenes. This project preserves what one bounded local crawl observed and lets a colleague inspect the evidence behind a selection. [Research](RESEARCH.md) · [Recorded demo](https://scene-ledger.pages.dev/)

**0:35–1:20 · Change the active catalog.** Select **Publish June–July**, then **Continue June · page 2**. Show the active snapshot and the snapshot used for the continuation. The wider capture contains 30 scenes and June contains 14. Sixteen additions reflect the longer observation window. Select an item and show its footprint and source page position. [Workflow and screenshot](WALKTHROUGH.md) · [Original capture receipts](docs/captures/)

**1:20–2:00 · Explain one design decision.** A rectangle around a scene can overlap the study area even if the footprint itself misses it. The R-tree removes obvious misses cheaply. Exact geometry decides what remains. On the tiny real sample a full scan was slightly faster during the audit. On 4,000 synthetic scenes the indexed path examined 87.6% fewer candidates. Show the two cohorts before quoting the speed result. [Audit measurements](AUDIT.md) · [Benchmark conditions](docs/benchmark/README.md)

## Five-minute technical walkthrough

Use the installed environment and populated catalog from the setup guide. The following commands run from the repository root. A fresh Earth Search capture can have different IDs and counts. The public walkthrough retains the originally recorded example. [Setup](DEPLOYMENT.md) · [End-to-end commands](WALKTHROUGH.md)

1. **0:00–1:00.** Run the catalog listing. Trace a response page from its SHA-256 digest to a scene revision and its membership in each local snapshot. Point to the single SQLite transaction that publishes the active pointer. [Capture](sceneledger/capture.py) · [Storage](sceneledger/storage.py)
2. **1:00–2:00.** Run the Tri-Valley query. Inspect a returned acquisition and footprint. Explain how the time interval, cloud cap, R-tree and precise intersection determine eligibility. Compare a hole and an edge touch in the oracle tests. [Search](sceneledger/search.py) · [Oracle tests](tests/test_oracle.py)
3. **2:00–3:00.** In the public demo, publish the next observation and continue the earlier page. Explain why a strict boundary on the ordered acquisition, collection and item ID resolves equal-time ties. Reproduce the continuation and replay locally using the walkthrough. [Cursor and replay](sceneledger/search.py) · [Runnable continuation](WALKTHROUGH.md)
4. **3:00–4:00.** Run the SDK smoke test below. Show discovery, search, replay, full-result diff and item evidence. A CLI user and a tool-using host call the same search functions. The receipt records page content and the original snapshot required to reproduce it. [Client](scripts/smoke_installed.py) · [MCP server](sceneledger/mcp_server.py)
5. **4:00–5:00.** Show the independent real-data check, then switch to the synthetic scale trial. Explain how you would investigate a mismatch by holding predicates and sort order fixed, checking the exact scan, and examining the original geometry. [Native results](docs/audit/coregraphics.json) · [Synthetic and real results](docs/benchmark/README.md)

```sh
python3 -m sceneledger list
python3 -m sceneledger search --filter examples/tri-valley.json --limit 4
python3 scripts/smoke_installed.py --db data/catalog.sqlite --filter examples/tri-valley.json
```

## Technical questions

**What consistency does the application guarantee?** A completed local capture is published atomically. An old cursor keeps its original snapshot, normalized query, page size, strategy and last key even after publication. A multipage upstream crawl can itself span provider changes. The capture describes what the client observed. [Capture guards](sceneledger/capture.py) · [Publication](sceneledger/storage.py) · [Interleaving test](benchmark/run.py)

**Why keep raw pages, revisions and memberships separately?** A raw page establishes byte-level provenance. A canonical feature hash identifies a revision across pages. Membership records which revision a capture observed and where. That separation lets a later snapshot reuse content and still answer a historical query or locate the original feature. [Database implementation](sceneledger/storage.py) · [Evidence reconstruction](sceneledger/search.py)

**Why keyset pagination, and why sign the cursor?** Offset alone lacks an explicit last-item boundary, and a changing live result can shift an offset between requests. The snapshot fixes membership. A tuple of acquisition time, collection and item ID gives a strict continuation boundary even with time ties. The local HMAC detects tampering with cursor state. A receipt uses an unkeyed hash so another holder of the same snapshot can check page content. Neither mechanism authenticates a human user. [Cursor encoding and page replay](sceneledger/search.py) · [Negative tests](tests/test_search.py)

**Where are retrieval, ranking and RAG in this design?** The retrieval question asks which footprints intersect a polygon in a time interval. An exact spatial predicate answers membership. Acquisition time and IDs determine order. A learned similarity score would change the meaning of a match. An MCP host can pass returned evidence into a retrieval-augmented generation workflow. SceneLedger itself generates no prose and has no answer-faithfulness score. [Query implementation](sceneledger/search.py) · [Tool and resource definitions](sceneledger/mcp_server.py)

**How do you know the index is correct?** Compare ordered results and revisions against an exact full scan and a separately implemented Python oracle with the same filters. For the real sample, CoreGraphics also read original provider features and found 234 matches over 12 windows, with zero membership disagreements. Explicit fixtures exercise polygon holes and boundary touches beyond that sample. [Python oracle](benchmark/oracle.py) · [CoreGraphics check](benchmark/check_coregraphics.py) · [Audit](AUDIT.md)

**Where did exact geometry or the benchmark surprise you?** Envelope overlap accepted a synthetic query falling inside a polygon hole. Both exact paths rejected it and retained a true boundary touch. In the audit the exact scan was slightly faster on 30 real scenes, at 1.21 ms warm p95 against 1.31 ms indexed. On 4,000 synthetic scenes the corresponding values were 138.85 and 45.91 ms. Those workloads answer different questions about correctness and scale. [Benchmark driver](benchmark/run.py) · [Audit result](docs/audit/benchmark.json)

**What can break, and how would you detect it?** Bounded same-origin capture rejects pagination loops and conflicting duplicate records before publication. A rollback trial checked that invalid publication preserved the previous active pointer. The audit also found that changing a stored cloud value could survive a raw-page hash check. Item evidence now reconstructs the projection from the original feature and compares the fields. [Capture tests](tests/test_capture.py) · [Evidence tests](tests/test_search.py) · [Audit fixes](AUDIT.md)

**What are the trust boundaries?** The read-only MCP server queries a local catalog and exposes bounded evidence. The CLI performs explicit capture. Local permissions protect the signing key and catalog. Public hosting serves a recorded walkthrough. Anyone who controls the underlying files can compromise that local trust model. [Tool adapter](sceneledger/mcp_server.py) · [Deployment](DEPLOYMENT.md) · [Audit](AUDIT.md)

**What would you change for production?** First benchmark several collections and regions with realistic concurrent requests, longer retention and more complex geometries. Test antimeridian-aware geometry against an independent geographic reference before widening supported queries. If workload measurements justify a shared service, compare PostGIS with local SQLite on identical predicates and ordering. Add authentication, query quotas, key management, storage retention, monitoring and restore tests before serving private catalogs. Measure concurrent writers and crash recovery directly. Today's interleaving trial covers a logical publication between reads. [Current design](ARCHITECTURE.md) · [Operating limits](AUDIT.md)
