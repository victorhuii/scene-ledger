# SceneLedger portfolio evidence

SceneLedger helps Earth-observation analysts reproduce satellite scene selection across bounded catalog captures. It combines exact spatial retrieval, atomic publication, snapshot-bound keyset cursors and verifiable page receipts.

- **Original observations.** A June capture had 14 scenes. The wider June–July capture had 30. The recorded walkthrough lets a reviewer inspect the old page and receipt after the newer capture activates.
- **Geometry.** Both exact paths matched the Python oracle on 36 ordered windows. The independent CoreGraphics check matched all 234 results across 12 real windows. A synthetic hole case shows where bounding-box overlap alone goes wrong.
- **Systems.** A synthetic publish preserved all 1,000 old ordered IDs with no duplicates or omissions. On 4,000 synthetic scenes, the indexed path pruned 87.6% of candidate examinations. A scan was slightly faster on the small real cohort in the audit.
- **Interface.** The wheel runs live local search, receipt replay, diffs and a read-only stdio MCP adapter. The hosted Cloudflare Pages walkthrough shows recorded results.

[Demo](https://scene-ledger.pages.dev/) · [Desktop screenshot](screenshots/desktop.png) · [Mobile screenshot](screenshots/mobile.png) · [Benchmark](benchmark/README.md) · [Audit](../AUDIT.md)

[Résumé bullets](../RESUME.md) · [Interview guide](../INTERVIEW.md)
