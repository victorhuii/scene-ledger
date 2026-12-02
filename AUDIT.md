# SceneLedger engineering audit

**82/100.** The strongest portfolio evidence is a reproducible answer to a specific question. If a new satellite catalog publishes between pages, will an analyst still see every scene from the original search once and in order? The old cursor returned all 1,000 expected IDs in a synthetic publication trial. Independent geometry checks also agreed on all 234 matches in the smaller real sample. The main uncertainty is how well the design performs across more regions, larger collections and concurrent users.

Reviewed the Phase 5 release at `6088bd7` and the changes through `5a6f473`. The rubric is an independent assessment of evidence relevant to early-career software and AI infrastructure roles. Public engineering guidance informed the review of design, regression coverage and agent tool boundaries. The score does not represent an employer assessment. [Google code review guidance](https://google.github.io/eng-practices/review/reviewer/looking-for.html) · [Anthropic on tool design](https://www.anthropic.com/research/building-effective-agents)

| Dimension | Score | Evidence and limits |
| --- | ---: | --- |
| Technical engineering depth | 17/20 | Versioned membership, exact geometry, snapshot-bound keyset pagination, verified evidence and atomic publication share a working CLI and MCP contract. |
| Originality and differentiation | 12/15 | Page receipts and a differential test suite address reproducible scene selection. STAC search, spatial indexes and metadata snapshots have established precedents. |
| Real-world industry relevance | 13/15 | Sentinel-2 metadata and a real catalog integration support a concrete analyst workflow. User adoption and time savings have not been measured. |
| Alignment with SWE and AI infrastructure roles | 12/15 | The project demonstrates data contracts, integrity checks, tool interoperability and systems evaluation. Model serving and distributed operations fall outside its scope. |
| Evaluation rigor and reproducibility | 9/10 | Frozen capture hashes, common predicates, independent geometry implementations and a forced rollback expose failure modes. A fresh upstream capture can differ from the original. |
| Systems design and scalability | 7/10 | One bounded SQLite writer publishes into a local R-tree. Measurements cover up to 4,000 synthetic scenes. There is no multiuser or long-term retention benchmark. |
| Code quality and maintainability | 8/10 | Small modules share parsing and search logic. Twenty-one automated tests pass. Transitive dependencies remain unlocked. |
| Demonstration and presentation | 4/5 | The public walkthrough reproduces real receipts and visible spatial evidence. Arbitrary queries and new captures require the local runtime. |

## Findings and fixes

| Severity | Prior behavior observed in a regression test | Verified change |
| --- | --- | --- |
| Medium | Evidence could return an altered cloud value from SQLite even though the original raw feature verified. A manifest could also change under its original snapshot ID. | Evidence reconstructs the feature projection and checks identity, timestamp, cloud, geometry, bounds and source. Manifest reads check the stored bytes against the snapshot ID. Both inconsistencies now fail. |
| Medium | Changing JSON receipt version `1` to `true` preserved Python dictionary equality and replay accepted the original hash. | Replay recomputes the digest of the supplied canonical JSON before rebuilding the page. The changed receipt fails. |
| Medium on a shared host | With umask `022`, new catalog files containing the cursor signing key had mode `0644`. A second account with access to the directory could read the key. | Fresh catalog files use `0600` and newly created catalog directories use `0700`. Existing installations and backups need appropriate filesystem permissions. [Deployment](DEPLOYMENT.md) |
| Low | An invalid offset with 60 minutes silently changed the resulting UTC instant. A JSON boolean was accepted in a one-feature page's returned count. | Timestamp and count validation now reject both malformed inputs. A valid nonzero offset still normalizes to UTC. |

The baseline passed all 15 original tests. Six new tests failed against the corresponding earlier code and passed after the fixes. The full suite passed with MCP enabled. [Capture and permissions tests](tests/test_capture.py) · [Search and evidence tests](tests/test_search.py)

## Reproduction

Independent checks hashed both recorded manifests and every original page. Reading each raw feature by page and offset reproduced all 44 snapshot memberships and their canonical revision hashes. The June window held 14 scenes in 5 pages (295,225 bytes). June–July held 30 scenes in 9 pages (631,861 bytes). The local catalog had 30 unique revisions and 14 stored page blobs. SQLite integrity and foreign-key checks passed. A wider date window accounts for the 16 additions. The experiment supplies no evidence of a provider deletion or a same-window upstream correction. [Capture receipts](docs/captures)

The three query paths used the same windows, cloud/time filters and sort order. Five warm repeats ran per window and method. Each fresh measurement opened a new connection with normal OS caching. Both exact paths matched the independently implemented Python oracle on all 36 ordered sets. A second check used Apple's native CoreGraphics intersection on the original provider features, independently applying dates and cloud limits. It found 234 matches over all 12 real windows and zero membership disagreements. The native check covers this sample's filled-area intersections. Hand-labeled hole and touch cases exercise boundary semantics separately. [Native cross-check](benchmark/check_coregraphics.py) · [Native results](docs/audit/coregraphics.json)

| Cohort | Candidates, indexed / scan | Audit warm p95, indexed / scan | Original warm p95, indexed / scan |
| --- | ---: | ---: | ---: |
| 30 real Sentinel-2 scenes | 234 / 294 | 1.31 / 1.21 ms | 1.15 / 1.24 ms |
| 1,000 synthetic scenes | 987 / 7,860 | 11.41 / 33.14 ms | 11.62 / 33.44 ms |
| 4,000 synthetic scenes | 3,913 / 31,440 | 45.91 / 138.85 ms | 45.69 / 140.71 ms |

The R-tree avoided 87.6% of candidate examinations in the 4,000-scene workload. Scanning was slightly faster on the small real sample in this rerun. Candidate counts measure records visited for refinement. The synthetic hole case yielded one false positive under envelope overlap, and both exact implementations retained the true boundary touch. On the real catalog, SQLite reported 12,288 bytes for the R-tree backing tables and 4,096 bytes for the acquisition index. The full database was 1,056,768 bytes. [Audit measurements](docs/audit/benchmark.json) · [Original measurements and methodology](docs/benchmark/README.md)

The update trial rejected an invalid synthetic publication and read the original active pointer in 83.13 ms. A successful 1,000-to-4,000-scene publication took 93.02 ms. The old cursor returned all 1,000 expected ordered IDs with zero duplicates or omissions. The new snapshot added 3,000. The checkpointed main file grew by 5,541,888 bytes. This measures logical interleaving, transaction rollback and database growth. Abrupt power loss, physical write amplification and simultaneous-writer load remain unmeasured. The rerun used arm64 macOS 15.7.3, CPython 3.14.2, SQLite 3.50.4, Shapely 2.1.2 and GEOS 3.13.1. The sandbox did not expose the CPU model.

## Interfaces and operating limits

The official MCP client negotiated protocol `2025-11-25` over stdio, called all three tools, read the active manifest and item evidence, and observed the expected unknown-snapshot error. Reproducing the public walkthrough from the originals yielded identical data after dropping three elapsed-time values. All five live Cloudflare assets matched the repository bytes over HTTPS. The response included the specified content security, anti-framing and content-type headers. JavaScript parsed successfully and static staging passed. [Deployment and client smoke](DEPLOYMENT.md) · [Hosted walkthrough](https://scene-ledger.pages.dev/)

Capture follows bounded, same-origin GET pagination. SQL data bindings and the offline, read-only MCP transport keep provider records away from executable commands. The evidence interface exposes selected typed fields. A consuming model should still treat provider content as data. The project implements deterministic spatial retrieval. Generated-answer faithfulness, prompt-driven actions, hosted authentication and remote MCP availability are outside the evaluated surface. Receipt hashes identify reproducible content. Any holder of the original bytes can calculate them. The local catalog and cursor signing key require a trusted filesystem.

The benchmark has no training or model selection step and runs all 12 predefined windows per corpus. Its larger cohorts are seeded rectangles. Real data came from one inland region and one collection. The offset-aware instant, non-antimeridian polygon and planar-intersection requirements restrict geographic coverage. Retaining raw pages preserves original evidence locally, but the public repository contains only source receipts and an attributed selection of the data. The exact real rerun requires access to the original catalog. The repository has no explicit software license, so downstream redistribution terms need the owner's decision.

Run from the checkout with the optional MCP dependency installed and a captured catalog. The CoreGraphics cross-check additionally requires macOS 13 or later.

```sh
python3 -m unittest discover -s tests -v
python3 -m benchmark.run --db data/catalog.sqlite --output artifacts/audit.json --mcp
python3 -m benchmark.check_coregraphics --db data/catalog.sqlite
node --check demo/app.js
```
