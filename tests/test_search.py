import asyncio
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import Polygon, box, mapping

from sceneledger.capture import COLLECTION
from sceneledger.model import SceneError
from sceneledger.search import diff_results, item_evidence, replay_page, search_scenes
from sceneledger.storage import connection, publish

from test_capture import INTERVAL, completed, scene

REGION = mapping(box(0, 0, 5, 5))


class SearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "catalog.sqlite"

    def test_exact_refines_rtree_candidates_and_boundaries(self):
        top = Polygon([(0, 0), (0, 5), (5, 5), (5, 0), (0, 0)],
                      holes=[[(1, 1), (4, 1), (4, 4), (1, 4), (1, 1)]])
        publish(self.db, *completed([
            scene("in-hole", mapping(box(2, 2, 3, 3))),
            scene("touches-hole", mapping(box(1, 2, 2, 3))),
            scene("unknown-cloud", mapping(box(0, 2, 1, 3)), cloud=None),
            scene("interval-end", mapping(box(0, 2, 1, 3)), acquired="2025-07-01T00:00:00Z"),
        ]))
        exact = search_scenes(self.db, mapping(top), INTERVAL, max_cloud=5)
        baseline = search_scenes(self.db, mapping(top), INTERVAL, max_cloud=5, strategy="scan")
        envelope = search_scenes(self.db, mapping(top), INTERVAL, max_cloud=5, strategy="envelope")
        self.assertEqual([item["item_id"] for item in exact["items"]], ["touches-hole"])
        self.assertEqual(exact["items"], baseline["items"])
        self.assertEqual([item["item_id"] for item in envelope["items"]], ["in-hole", "touches-hole"])
        self.assertIn("unknown-cloud", [item["item_id"] for item in search_scenes(self.db, mapping(top), INTERVAL)["items"]])
        self.assertNotIn("interval-end", [item["item_id"] for item in search_scenes(self.db, mapping(top), INTERVAL)["items"]])

    def test_publication_does_not_move_cursor_and_replay(self):
        old = publish(self.db, *completed([scene("c"), scene("b"), scene("a")]))
        first = search_scenes(self.db, REGION, INTERVAL, limit=2)
        self.assertEqual([item["item_id"] for item in first["items"]], ["a", "b"])
        new = publish(self.db, *completed([scene("d"), scene("b", cloud=19), scene("a")]))
        second = search_scenes(self.db, REGION, INTERVAL, limit=2, cursor=first["next_cursor"])
        self.assertEqual(second["snapshot"], old)
        self.assertEqual([item["item_id"] for item in second["items"]], ["c"])
        self.assertEqual(replay_page(self.db, first["receipt"]), first)
        with self.assertRaisesRegex(SceneError, "match"):
            search_scenes(self.db, REGION, INTERVAL, limit=2, snapshot=new, cursor=first["next_cursor"])
        with self.assertRaisesRegex(SceneError, "match"):
            search_scenes(self.db, REGION, INTERVAL, limit=1, cursor=first["next_cursor"])
        with self.assertRaisesRegex(SceneError, "cursor"):
            search_scenes(self.db, REGION, INTERVAL, limit=2, cursor=first["next_cursor"] + "0")
        with self.assertRaisesRegex(SceneError, "verify"):
            replay_page(self.db, {**first["receipt"], "items_sha256": "0" * 64})

        current = search_scenes(self.db, REGION, INTERVAL, limit=1)
        diff = diff_results(self.db, first["receipt"], current["receipt"])
        self.assertEqual([item["item_id"] for item in diff["added"]], ["d"])
        self.assertEqual([item["item_id"] for item in diff["removed"]], ["c"])
        self.assertEqual([item["item_id"] for item in diff["changed"]], ["b"])
        self.assertIn("local", diff["scope"])
        self.assertEqual(item_evidence(self.db, old, COLLECTION, "c")["revision"], second["items"][0]["revision"])

    def test_receipt_verifies_canonical_json_types(self):
        publish(self.db, *completed([scene("a")]))
        receipt = search_scenes(self.db, REGION, INTERVAL)["receipt"]
        with self.assertRaisesRegex(SceneError, "verify"):
            replay_page(self.db, receipt | {"version": True})

    def test_evidence_detects_projected_metadata_drift(self):
        snapshot = publish(self.db, *completed([scene("a")]))
        with connection(self.db, writable=True) as db, db:
            db.execute("UPDATE revisions SET cloud = 75")
        with self.assertRaisesRegex(SceneError, "projection"):
            item_evidence(self.db, snapshot, COLLECTION, "a")

    def test_read_rejects_manifest_changed_under_original_snapshot_id(self):
        snapshot = publish(self.db, *completed([scene("a")]))
        with connection(self.db, writable=True) as db, db:
            db.execute("UPDATE snapshots SET manifest = '{}'")
        with self.assertRaisesRegex(SceneError, "manifest"):
            search_scenes(self.db, REGION, INTERVAL, snapshot=snapshot)

    def test_bad_request_and_missing_evidence(self):
        snapshot = publish(self.db, *completed([scene("a")]))
        for values in ({"max_cloud": float("nan")}, {"limit": 0}, {"limit": True}, {"snapshot": "0" * 64}):
            with self.assertRaises(SceneError):
                search_scenes(self.db, REGION, INTERVAL, **values)
        with self.assertRaises(SceneError):
            search_scenes(self.db, mapping(box(-179, 0, 179, 1)), INTERVAL)
        with self.assertRaisesRegex(SceneError, "unavailable"):
            item_evidence(self.db, snapshot, COLLECTION, "missing")
        with connection(self.db, writable=True) as db, db:
            db.execute("UPDATE pages SET content = ?", (b"wrong",))
        with self.assertRaisesRegex(SceneError, "hash"):
            item_evidence(self.db, snapshot, COLLECTION, "a")


@unittest.skipUnless(importlib.util.find_spec("mcp"), "install the mcp extra")
class MCPTests(unittest.TestCase):
    def test_tools_and_resources_over_real_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def check(path):
            options = StdioServerParameters(command=sys.executable,
                                            args=["-m", "sceneledger", "--db", str(path), "serve"])
            async with asyncio.timeout(20), stdio_client(options) as streams, ClientSession(*streams) as client:
                ready = await client.initialize()
                self.assertEqual(ready.serverInfo.name, "SceneLedger")
                self.assertEqual({t.name for t in (await client.list_tools()).tools},
                                 {"search_scenes", "replay_receipt", "diff_results"})
                page = await client.call_tool("search_scenes", {"polygon": REGION, "interval": INTERVAL, "limit": 1})
                self.assertFalse(page.isError)
                result = page.structuredContent
                self.assertEqual(result["items"][0]["item_id"], "a")
                replay = await client.call_tool("replay_receipt", {"receipt": result["receipt"]})
                self.assertEqual(replay.structuredContent, result)
                evidence = await client.read_resource(f"scene://snapshot/{result['snapshot']}/item/{COLLECTION}/a")
                self.assertEqual(json.loads(evidence.contents[0].text)["item_id"], "a")
                bad = await client.call_tool("search_scenes", {"polygon": REGION, "interval": INTERVAL, "limit": 0})
                self.assertTrue(bad.isError)

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "catalog.sqlite"
            publish(path, *completed([scene("a"), scene("b")]))
            asyncio.run(check(path))


if __name__ == "__main__":
    unittest.main()
