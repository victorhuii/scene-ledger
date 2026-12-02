# Follow a query through SceneLedger

The **Tri-Valley** example looks for Sentinel-2 footprints intersecting a rectangle east of San Francisco between June 1 and August 1, 2025 UTC. In the original catalog the first result is `S2B_10SFG_20250602_0_L2A`. An analyst can ask which footprint matched, which snapshot supplied it, and whether a receipt reproduces the same result. [Query filter](examples/tri-valley.json) · [Live recorded walkthrough](https://scene-ledger.pages.dev/)

## 1. Capture a reproducible observation

Follow the [capture commands](README.md#reproduce-the-capture) to install the software and create two local observations. Each capture queries Earth Search, an API that follows SpatioTemporal Asset Catalog (STAC) conventions. A STAC feature describes an acquisition and its footprint. SceneLedger stores the response pages and selected feature metadata, while imagery stays with the provider.

The capture uses the same collection, rectangle, date range and page size throughout pagination. It bounds page count, bytes and scenes, rejecting loops and changed query parameters. Duplicate scene identifiers can only repeat the same feature hash. The resulting manifest records observation times and page digests. [Provider validation](sceneledger/capture.py#L53) · [Capture loop](sceneledger/capture.py#L70) · [Feature projection](sceneledger/capture.py#L133) · [Capture tests](tests/test_capture.py)

`publish` appends snapshot membership and updates the active pointer inside one SQLite transaction. Raw pages and revisions are deduplicated by content. Earlier snapshots retain membership references. In the two recorded observations, the June rows also appear in the longer June–July window. The local capture IDs and page hashes are available in the public manifests. A new crawl generally has different IDs because its observation times differ. [Database and transaction](sceneledger/storage.py#L77) · [Recorded manifests](docs/captures/)

## 2. Search by area, time and cloud cover

With a populated catalog, create a temporary directory for the results. Run these commands in one shell session from the checkout.

```sh
study_dir=$(mktemp -d)
python3 -m sceneledger list > "$study_dir/catalog.json"
python3 -m sceneledger search --filter examples/tri-valley.json --limit 4 > "$study_dir/page1.json"
```

The CLI reads a GeoJSON polygon and passes the selected filter to `search_scenes`. Time uses a half-open interval. The lower boundary is included and the upper one excluded. An optional cloud cap includes known values at or below that threshold. The example omits the cap, allowing scenes with missing cloud values. The requested snapshot defaults to the active capture when there is no cursor. [CLI](sceneledger/__main__.py#L13) · [Query normalization](sceneledger/search.py#L15) · [Search](sceneledger/search.py#L116)

The R-tree stores a rectangle around each footprint and quickly removes rectangles outside the query bounds. Two bounding boxes can overlap even when the original shapes do not. The engine checks each surviving full polygon in Shapely, including boundary contact. The benchmark has a hole example where envelope-only search admits an item the exact paths reject. [SQL and exact refinement](sceneledger/search.py#L56) · [Hole case](benchmark/run.py#L128) · [Spatial checks](tests/test_search.py)

## 3. Continue a pinned page

```sh
scene_cursor=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["next_cursor"] or "")' "$study_dir/page1.json")
test -n "$scene_cursor"
python3 -m sceneledger search --filter examples/tri-valley.json --limit 4 \
  --cursor "$scene_cursor" > "$study_dir/page2.json"
```

The cursor uses the last returned key to select a strict continuation. The sort key includes acquisition time, collection and item ID, so scenes from the same instant have a stable order. The indexed path adds this SQL condition on subsequent pages.

```python
sql += " AND (r.acquired, m.collection, m.item_id) > (?, ?, ?)"
args.extend(after)
```

The cursor signature binds the snapshot, normalized query and boundary. The search keeps that snapshot even when the active pointer changes, and rejects forced use against a different snapshot. The token is local to the catalog that signed it. The public walkthrough demonstrates a real interleaving of two recorded observations. **Publish June–July** changes the active snapshot. **Continue June · page 2** shows the earlier snapshot and a receipt that verifies before and after promotion. [Cursor encoding](sceneledger/search.py#L34) · [Keyset selection](sceneledger/search.py#L56) · [Recorded verification](demo/export.py#L34) · [Desktop screenshot](docs/screenshots/desktop.png)

## 4. Replay, compare and verify the evidence

```sh
python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["receipt"]))' \
  "$study_dir/page2.json" > "$study_dir/page2-receipt.json"
python3 -m sceneledger replay "$study_dir/page2-receipt.json"
```

A receipt has the snapshot ID, normalized filter, page boundaries, hash of the ordered items, and its own digest. Replay checks the canonical receipt digest, rebuilds that page and compares the full result receipt. It works wherever the same snapshot data are available. The receipt digest identifies content, while the cursor HMAC serves as the local authorization check for continuation. [Page creation](sceneledger/search.py#L102) · [Replay verification](sceneledger/search.py#L131)

To compare captures, take the two observations from `catalog.json`. The commands below select the last two captures, which are June and June–July after a fresh run of the README commands. If your local history has more captures, select the intended pair from the list. Both searches use the same query filter.

```sh
scene_before=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshots"][-2]["snapshot"])' "$study_dir/catalog.json")
scene_after=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshots"][-1]["snapshot"])' "$study_dir/catalog.json")
for scene_id in "$scene_before" "$scene_after"; do
  python3 -m sceneledger search --filter examples/tri-valley.json --limit 4 --snapshot "$scene_id" \
    | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["receipt"]))' \
    > "$study_dir/$scene_id.json"
done
python3 -m sceneledger diff "$study_dir/$scene_before.json" "$study_dir/$scene_after.json"
```

Diff validates both receipts, then compares all qualified scenes using collection and item ID, with revision hashes to detect changes. It works across pages and can compare receipts created with different page sizes. The original result was **14 → 30** with 16 additions, zero local absences and zero revision changes. The date window grew. Inspect a scene in the walkthrough for its original page hash and feature position. The item evidence code verifies raw page bytes and reconstructs the stored feature projection from that position. [Whole-result diff](sceneledger/search.py#L161) · [Source verification](sceneledger/search.py#L186) · [Browser evidence renderer](demo/app.js#L79)

## 5. Connect MCP and verify the benchmark

MCP, the Model Context Protocol, lets a local client discover tools, call them and read resource URIs. This adapter uses stdio and applies the same search logic as the CLI. In a retrieval-augmented application, a host can use the bounded receipt and footprint evidence as structured context. SceneLedger stops at retrieval and evidence assembly. [MCP adapter](sceneledger/mcp_server.py#L30) · [Host configuration](DEPLOYMENT.md#install-the-local-wheel)

```sh
python3 scripts/smoke_installed.py --db data/catalog.sqlite --filter examples/tri-valley.json
python3 -m unittest discover -s tests -v
python3 -m benchmark.run --db data/catalog.sqlite --output artifacts/walkthrough.json --mcp
```

The benchmark keeps the query predicates and ordering constant. It compares the exact indexed path, exact full scan and envelope-only search. A separate implementation checks rectangle/polygon membership without GEOS. The audit additionally replayed original provider features through CoreGraphics on macOS. The larger synthetic corpora isolate scaling behavior, while the original real cohort documents what the provider returned for one small region. [Python oracle](benchmark/oracle.py#L31) · [Benchmark comparator](benchmark/run.py#L94) · [Native oracle](benchmark/check_coregraphics.py) · [Audit](AUDIT.md)

- If a cursor fails, compare snapshot, area, interval, cloud limit and page size with the original call. Start without a cursor to query a fresh active snapshot.
- If the R-tree returns a surprising result, compare `--strategy scan` and `--strategy envelope` on the same filter. A difference between envelope and exact is expected for some geometries.
- If item evidence fails verification, retain the capture for inspection. Compare its manifest and source page hash; acquire a separate new snapshot for future work.
- For an extension, start with a hand-labeled geometry and one failing test. Validate both exact paths against an independent oracle before changing candidate selection.
