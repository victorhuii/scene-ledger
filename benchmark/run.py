import argparse
import asyncio
from importlib.metadata import version
import json
import math
import platform
import random
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import timedelta
from pathlib import Path
from time import perf_counter_ns
from urllib.parse import parse_qs, urlsplit

from shapely import geos_version_string
from shapely.geometry import Polygon, box, mapping

from sceneledger.capture import COLLECTION, capture
from sceneledger.model import canonical
from sceneledger.search import diff_results, ordered_matches, replay_page, search_query, search_scenes
from sceneledger.storage import connection, publish, snapshot_manifest
from benchmark.oracle import intersects_rectangle

DATES = "2025-06-01T00:00:00Z/2025-08-01T00:00:00Z"
REAL = (-121.8, 37.4, -121.6, 37.6)
SYNTHETIC = (-120, 34, -118, 36)
METHODS = ("indexed", "scan", "envelope")


def synthetic(count):
    generator = random.Random(191)
    rows = []
    for index in range(count):
        west = generator.uniform(-120, -118.03)
        south = generator.uniform(34, 35.97)
        item = {"type": "Feature", "id": f"synthetic-{index:05}", "collection": COLLECTION,
                "properties": {"datetime": f"2025-06-{1 + index % 28:02}T19:00:00Z",
                               "eo:cloud_cover": index % 101},
                "geometry": mapping(box(west, south, west + 0.02, south + 0.02))}
        rows.append(item)

    def fetch(url):
        page = int(parse_qs(urlsplit(url).query).get("next", ["0"])[0])
        if page * 100 + 100 < count:
            base = url.split("&next=")[0]
            links = [{"rel": "next", "href": f"{base}&next={page + 1}"}]
        else:
            links = []
        selected = rows[page * 100:page * 100 + 100]
        return canonical({"type": "FeatureCollection", "features": selected, "links": links,
                          "numberMatched": count, "numberReturned": len(selected)})

    manifest, pages, scenes = capture(SYNTHETIC, DATES, page_size=100, fetch=fetch)
    manifest.update(kind="synthetic-benchmark", started_at="2025-08-02T00:00:00.000000Z",
                    finished_at="2025-08-02T00:00:00.000000Z")
    return manifest, pages, scenes


def rectangles(bounds):
    west, south, east, north = bounds
    width, height = east - west, north - south
    for index in range(12):
        x, y = index % 4 / 4, index // 4 / 3
        size = (0.06, 0.23, 0.55)[index % 3]
        left, low = west + x * width * 0.7, south + y * height * 0.7
        yield (left, low, left + size * width, low + size * height)


def distribution(nanos):
    order = sorted(nanos)
    return {"p50_ms": round(statistics.median(order) / 1e6, 4),
            "p95_ms": round(order[math.ceil(0.95 * len(order)) - 1] / 1e6, 4)}


def run_query(db, snapshot, bounds, method, cloud=None):
    query, area = search_query(mapping(box(*bounds)), DATES, cloud, 10, method)
    stats = {"examined": 0}
    rows = ordered_matches(db, snapshot, query, area, stats=stats)
    keys = [(row["acquired"], row["collection"], row["item_id"], row["revision"]) for row in rows]
    return keys, stats["examined"]


def reference_rows(db, snapshot):
    sql = """SELECT r.acquired, m.collection, m.item_id, r.digest, r.geometry, r.cloud
             FROM members m JOIN revisions r ON r.id = m.revision WHERE m.snapshot = ?
             ORDER BY r.acquired, m.collection, m.item_id"""
    return [(tuple(row[:4]), json.loads(row["geometry"]), row["cloud"]) for row in db.execute(sql, (snapshot,))]


def compare(path, snapshot, bounds, repeats):
    totals = {method: Counter() for method in METHODS}
    warm = {method: [] for method in METHODS}
    fresh = {method: [] for method in METHODS}
    cases = list(rectangles(bounds))
    with connection(path) as db:
        rows = reference_rows(db, snapshot)
        for index, rectangle in enumerate(cases):
            cloud = 30 if index % 2 else None
            expected = [key for key, geom, cover in rows if "2025-06" <= key[0] < "2025-08"
                        and (cloud is None or cover is not None and cover <= cloud)
                        and intersects_rectangle(geom, rectangle)]
            for method in METHODS:
                keys, candidates = run_query(db, snapshot, rectangle, method, cloud)
                totals[method].update(examined=candidates, exact_results=len(expected),
                                      ordered_disagreements=int(keys != expected),
                                      false_positives=len(set(keys) - set(expected)),
                                      false_negatives=len(set(expected) - set(keys)))
            for repeat in range(repeats):
                for method in METHODS[repeat % len(METHODS):] + METHODS[:repeat % len(METHODS)]:
                    start = perf_counter_ns()
                    run_query(db, snapshot, rectangle, method, cloud)
                    warm[method].append(perf_counter_ns() - start)
    for index, rectangle in enumerate(cases):
        for method in METHODS[index % len(METHODS):] + METHODS[:index % len(METHODS)]:
            start = perf_counter_ns()
            with connection(path) as db:
                run_query(db, snapshot, rectangle, method, 30 if index % 2 else None)
            fresh[method].append(perf_counter_ns() - start)
    return {method: dict(totals[method], warm=distribution(warm[method]), fresh=distribution(fresh[method]))
            for method in METHODS}



def hole_case(path):
    region = mapping(Polygon([(0, 0), (0, 5), (5, 5), (5, 0), (0, 0)],
                             holes=[[(1, 1), (4, 1), (4, 4), (1, 4), (1, 1)]]))
    footprints = {"inside-hole": (2, 2, 3, 3), "touches-hole-boundary": (1, 2, 2, 3)}
    features = [{"type": "Feature", "id": name, "collection": COLLECTION,
                 "properties": {"datetime": "2025-06-01T00:00:00Z"}, "geometry": mapping(box(*bounds))}
                for name, bounds in footprints.items()]
    raw = canonical({"type": "FeatureCollection", "features": features, "links": []})
    manifest, pages, scenes = capture((0, 0, 5, 5), DATES, fetch=lambda _: raw)
    manifest["kind"] = "synthetic-hole-fixture"
    publish(path, manifest, pages, scenes)
    expected = [name for name, bounds in footprints.items() if intersects_rectangle(region, bounds)]
    output = {method: [item["item_id"] for item in search_scenes(path, region, DATES, strategy=method)["items"]]
              for method in METHODS}
    assert expected == output["indexed"] == output["scan"] == ["touches-hole-boundary"]
    assert output["envelope"] == ["inside-hole", "touches-hole-boundary"]
    return {"kind": "synthetic", "expected": expected, "results": output, "envelope_false_positives": 1}


def cpu():
    if sys.platform != "darwin":
        return platform.processor() or None
    result = subprocess.run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None

def publication_trial(path, before, after):
    filters = {"polygon": mapping(box(*SYNTHETIC)), "interval": DATES, "limit": 73}
    old = publish(path, *before)
    existing_bytes = path.stat().st_size
    first = search_scenes(path, **filters)
    invalid = [dict(row) for row in after[2]]
    invalid[-1]["page"] = "missing"
    recovered_at = perf_counter_ns()
    try:
        publish(path, after[0], after[1], invalid)
        raise AssertionError("invalid capture accepted")
    except sqlite3.IntegrityError:
        pass
    with connection(path) as db:
        assert snapshot_manifest(db)["snapshot"] == old
    recovery_ms = (perf_counter_ns() - recovered_at) / 1e6
    now = perf_counter_ns()
    new = publish(path, *after)
    publish_ms = (perf_counter_ns() - now) / 1e6
    assert new != old
    items = list(first["items"])
    page = first
    while page["next_cursor"]:
        page = search_scenes(path, **filters, cursor=page["next_cursor"])
        assert page["snapshot"] == old
        items.extend(page["items"])
    independent = sorted((item["acquired"], item["collection"], item["item_id"]) for item in before[2])
    actual = [(item["acquired"], item["collection"], item["item_id"]) for item in items]
    assert independent == actual and len(set(actual)) == len(actual)
    assert replay_page(path, first["receipt"]) == first
    current = search_scenes(path, **filters)
    delta = diff_results(path, first["receipt"], current["receipt"])
    assert len(delta["added"]) == len(after[2]) - len(before[2]) and not delta["removed"] and not delta["changed"]
    return {"before": len(before[2]), "after": len(after[2]), "verified_old_cursor_items": len(items),
            "added": len(delta["added"]), "duplicate_or_missing_items": 0,
            "rollback_and_active_read_ms": round(recovery_ms, 4), "publish_ms": round(publish_ms, 4),
            "main_database_growth_bytes": path.stat().st_size - existing_bytes}


async def check_mcp(db, snapshot):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    filters = {"snapshot": snapshot, "polygon": mapping(box(*REAL)), "interval": DATES, "limit": 4}
    expected = search_scenes(db, **filters)
    parameters = StdioServerParameters(command=sys.executable, args=["-m", "sceneledger", "--db", str(db), "serve"])
    async with asyncio.timeout(20), stdio_client(parameters) as streams:
        async with ClientSession(*streams, read_timeout_seconds=timedelta(seconds=5)) as client:
            ready = await client.initialize()
            actual = await client.call_tool("search_scenes", filters)
            assert not actual.isError and actual.structuredContent == expected
            replay = await client.call_tool("replay_receipt", {"receipt": expected["receipt"]})
            assert not replay.isError and replay.structuredContent == expected
            selected = expected["items"][0]
            uri = f"scene://snapshot/{snapshot}/item/{selected['collection']}/{selected['item_id']}"
            evidence = await client.read_resource(uri)
            assert json.loads(evidence.contents[0].text)["revision"] == selected["revision"]
    return {"protocol": ready.protocolVersion, "search_matches": True, "replay_matches": True, "evidence_verifies": True}


def benchmark(db, repeats, test_mcp):
    with connection(db) as catalog:
        real = snapshot_manifest(catalog)
    result = {"environment": {"platform": platform.platform(), "machine": platform.machine(), "cpu": cpu(),
                              "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                              "shapely": version("shapely"), "geos": geos_version_string},
              "workload": {"windows_per_corpus": 12, "warm_repeats_per_window": repeats, "seed": 191,
                           "fresh_connections_per_method": 12, "os_page_cache_flushed": False},
              "corpora": [{"kind": "real", "snapshot": real["snapshot"], "scenes": real["scenes"],
                           "database_bytes": db.stat().st_size,
                           "methods": compare(db, real["snapshot"], REAL, repeats)}]}
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "catalog.sqlite"
        first, second = synthetic(1000), synthetic(4000)
        for capture_data in (first, second):
            cold = Path(temp) / f"only-{capture_data[0]['scenes']}.sqlite"
            snapshot = publish(cold, *capture_data)
            result["corpora"].append({"kind": "synthetic", "scenes": capture_data[0]["scenes"],
                                      "database_bytes": cold.stat().st_size,
                                      "methods": compare(cold, snapshot, SYNTHETIC, repeats)})
        result["publication"] = publication_trial(path, first, second)
        result["envelope_counterexample"] = hole_case(Path(temp) / "hole.sqlite")
    if test_mcp:
        result["mcp"] = asyncio.run(check_mcp(db, real["snapshot"]))
    if any(corpus["methods"][method]["ordered_disagreements"] for method in ("indexed", "scan") for corpus in result["corpora"]):
        raise AssertionError("exact query disagreed with independent rectangle oracle")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path("data/catalog.sqlite"))
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mcp", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.repeats <= 30:
        parser.error("--repeats must be between 1 and 30")
    result = benchmark(args.db.resolve(), args.repeats, args.mcp)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
