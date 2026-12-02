import json
import unittest
from pathlib import Path

from sceneledger.model import canonical, polygon, sha

ROOT = Path(__file__).resolve().parents[1]


class DemoTests(unittest.TestCase):
    def test_demo_assets_match_source_manifests_and_benchmark(self):
        records = json.loads((ROOT / "demo/recorded.json").read_text())
        for field, capture in (("before", "june"), ("after", "june-july")):
            manifest = json.loads((ROOT / "docs/captures" / f"{capture}.json").read_text())
            self.assertEqual(records[field]["snapshot"], manifest["snapshot"])
            self.assertEqual(records[field]["scenes"], manifest["scenes"])
        self.assertEqual((ROOT / "demo/benchmark.json").read_bytes(),
                         (ROOT / "docs/benchmark/results.json").read_bytes())

    def test_actual_pages_preserve_receipts_and_geometry(self):
        records = json.loads((ROOT / "demo/recorded.json").read_text())
        self.assertTrue(records["verification"]["same_receipt_before_and_after"])
        self.assertEqual(records["page_two"]["snapshot"], records["before"]["snapshot"])
        self.assertEqual(records["latest"]["snapshot"], records["after"]["snapshot"])
        self.assertEqual(records["page_one"]["receipt"]["following"], records["page_two"]["receipt"]["after"])
        self.assertEqual(len(records["diff"]["added"]), 16)
        for name in ("page_one", "page_two", "latest"):
            page = records[name]
            self.assertNotIn("next_cursor", page)
            receipt = page["receipt"]
            expected = sha(canonical({key: value for key, value in receipt.items() if key != "sha256"}))
            self.assertEqual(receipt["sha256"], expected)
            area = polygon(receipt["query"]["polygon"])
            items = []
            for scene in page["items"]:
                shape = polygon(scene["geometry"])
                self.assertTrue(area.intersects(shape))
                items.append({key: value for key, value in scene.items() if key != "geometry"} |
                             {"bbox": list(shape.bounds)})
            self.assertEqual(sha(canonical(items)), receipt["items_sha256"])
