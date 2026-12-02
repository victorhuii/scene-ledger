import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from shapely.geometry import box, mapping

from sceneledger.capture import COLLECTION, capture
from sceneledger.model import SceneError, timestamp
from sceneledger.storage import connection, publish, snapshots

INTERVAL = "2025-06-01T00:00:00Z/2025-07-01T00:00:00Z"
BBOX = (0, 0, 5, 5)


def scene(key, geometry=None, acquired="2025-06-05T00:00:00Z", cloud=5):
    return {"type": "Feature", "id": key, "collection": COLLECTION,
            "geometry": geometry or mapping(box(1, 1, 3, 3)),
            "properties": {"datetime": acquired, "eo:cloud_cover": cloud}}


def page(items, links=(), matched=None):
    return json.dumps({"type": "FeatureCollection", "features": items, "links": list(links),
                       "numberReturned": len(items), "numberMatched": matched}).encode()


def completed(items):
    return capture(BBOX, INTERVAL, fetch=lambda _: page(items, matched=len(items)))


class CaptureTests(unittest.TestCase):
    def test_follows_next_and_deduplicates_identical_items(self):
        def fetch(url):
            if "next" in parse_qs(urlsplit(url).query):
                return page([scene("a"), scene("b")], matched=2)
            return page([scene("a")], [{"rel": "next", "href": url + "&next=token"}], matched=2)

        manifest, pages, rows = capture(BBOX, INTERVAL, fetch=fetch)
        self.assertEqual([row["item_id"] for row in rows], ["a", "b"])
        self.assertEqual(rows[0]["page"], pages[0].digest)
        self.assertEqual(manifest["scenes"], 2)

    def test_detects_loop_and_off_origin_link(self):
        for link, message in ((lambda url: url, "loop"), (lambda _: "https://elsewhere.test/v1/search", "allowlist"),
                              (lambda url: url.replace("limit=20", "limit=2"), "parameters")):
            with self.assertRaisesRegex(SceneError, message):
                capture(BBOX, INTERVAL, fetch=lambda url: page([scene("a")], [{"rel": "next", "href": link(url)}]))

    def test_rejects_incomplete_counts_and_conflicting_duplicate(self):
        with self.assertRaisesRegex(SceneError, "reported total"):
            capture(BBOX, INTERVAL, fetch=lambda _: page([scene("a")], matched=2))
        with self.assertRaisesRegex(SceneError, "conflicting"):
            capture(BBOX, INTERVAL, fetch=lambda _: page([scene("a"), scene("a", cloud=8)]))

    def test_rejects_invalid_geometry_and_datetime(self):
        for bad in (scene("a", acquired="2025-06-05"), scene("a", cloud=101),
                    scene("a", geometry={"type": "Point", "coordinates": [1, 2]}),
                    scene("a", geometry=mapping(box(10, 10, 11, 11)))):
            with self.assertRaises(SceneError):
                completed([bad])

    def test_rejects_invalid_offset_minutes_and_converts_valid_offsets(self):
        with self.assertRaisesRegex(SceneError, "instant"):
            timestamp("2025-06-01T12:00:00+00:60")
        self.assertEqual(timestamp("2025-06-01T12:00:00+01:30"), "2025-06-01T10:30:00.000000Z")

    def test_reported_returned_count_rejects_json_boolean(self):
        payload = json.loads(page([scene("a")]))
        payload["numberReturned"] = True
        with self.assertRaisesRegex(SceneError, "returned scene count"):
            capture(BBOX, INTERVAL, fetch=lambda _: json.dumps(payload).encode())

    def test_new_catalog_with_cursor_key_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "catalog.sqlite"
            previous = os.umask(0o022)
            try:
                publish(path, *completed([scene("a")]))
            finally:
                os.umask(previous)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)

    def test_publish_is_idempotent_and_failed_write_preserves_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store.sqlite"
            manifest, pages, rows = completed([scene("a")])
            first = publish(path, manifest, pages, rows)
            self.assertEqual(publish(path, manifest, pages, rows), first)
            second_manifest, second_pages, second_rows = completed([scene("b")])
            second_rows[0]["page"] = "missing"
            with self.assertRaises(sqlite3.IntegrityError):
                publish(path, second_manifest, second_pages, second_rows)
            self.assertEqual(snapshots(path)["active"], first)
            with connection(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT count(*) FROM footprints").fetchone()[0], 1)

    def test_interrupted_crawl_leaves_previous_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store.sqlite"
            first = publish(path, *completed([scene("a")]))

            def fetch(url):
                if "next" in parse_qs(urlsplit(url).query):
                    raise OSError("interrupted")
                return page([scene("b")], [{"rel": "next", "href": url + "&next=token"}])

            with self.assertRaisesRegex(OSError, "interrupted"):
                capture(BBOX, INTERVAL, fetch=fetch)
            self.assertEqual(snapshots(path)["active"], first)


if __name__ == "__main__":
    unittest.main()
