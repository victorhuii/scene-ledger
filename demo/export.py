import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from sceneledger.capture import Page, project
from sceneledger.model import SceneError
from sceneledger.search import diff_results, item_evidence, replay_page, search_scenes
from sceneledger.storage import connection, publish, snapshot_manifest


def publish_observation(source, target, snapshot):
    with connection(source) as catalog:
        manifest = snapshot_manifest(catalog, snapshot)
        manifest.pop("snapshot")
        pages = [
            Page(page["url"], catalog.execute("SELECT content FROM pages WHERE hash=?", (page["sha256"],)).fetchone()[0])
            for page in manifest["pages"]
        ]
        contents = {page.digest: json.loads(page.content)["features"] for page in pages}
        scenes = [
            project(contents[row["page"]][row["offset"]], row["page"], row["offset"])
            for row in catalog.execute("SELECT page, offset FROM members WHERE snapshot=? ORDER BY collection, item_id",
                                       (snapshot,))
        ]
    if publish(target, manifest, pages, scenes) != snapshot:
        raise ValueError("observation replay did not preserve the snapshot ID")
    return {key: manifest[key] for key in ("started_at", "finished_at", "scenes", "request")} | {
        "snapshot": snapshot, "pages": len(pages),
    }


def capture_demo(source, query, old, new):
    with TemporaryDirectory() as directory:
        db = Path(directory) / "catalog.sqlite"
        old_manifest = publish_observation(source, db, old)
        request = query | {"limit": 4}

        def capture_page(**fields):
            started = perf_counter()
            page = search_scenes(db, **request, **fields)
            elapsed = (perf_counter() - started) * 1000
            view = {key: page[key] for key in ("snapshot", "receipt", "candidates_examined")}
            view["ms"] = round(elapsed, 3)
            view["items"] = []
            for item in page["items"]:
                evidence = item_evidence(db, page["snapshot"], item["collection"], item["item_id"])
                view["items"].append({key: evidence[key] for key in (
                    "collection", "item_id", "revision", "acquired", "cloud", "evidence", "geometry",
                )})
            return page, view

        first, first_view = capture_page()
        prior_second = search_scenes(db, **request, cursor=first["next_cursor"])
        new_manifest = publish_observation(source, db, new)
        newest, newest_view = capture_page()
        second, second_view = capture_page(cursor=first["next_cursor"])
        replay = replay_page(db, second["receipt"])
        independent = search_scenes(db, **(query | {"limit": 100}), snapshot=old, strategy="scan")
        expected_ids = [item["item_id"] for item in independent["items"][4:8]]
        verified = (second["snapshot"] == old and newest["snapshot"] == new
                    and second["receipt"] == replay["receipt"] == prior_second["receipt"]
                    and [item["item_id"] for item in second["items"]] == expected_ids)
        if not verified:
            raise ValueError("snapshot continuity did not verify")
        try:
            search_scenes(db, **request, cursor=first["next_cursor"], snapshot=new)
        except SceneError as error:
            rejection = str(error)
        else:
            raise ValueError("cross-snapshot cursor was accepted")
        difference = diff_results(db, first["receipt"], newest["receipt"])
        return {"query": request, "before": old_manifest, "after": new_manifest, "page_one": first_view,
                "page_two": second_view, "latest": newest_view, "diff": difference,
                "verification": {"same_receipt_before_and_after": verified,
                                 "scan_window_matches": verified, "cross_snapshot_error": rejection}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("demo/recorded.json"))
    args = parser.parse_args()
    root = args.root
    before, after = (json.loads((root / "docs/captures" / name).read_text())["snapshot"]
                     for name in ("june.json", "june-july.json"))
    query = json.loads((root / "examples/tri-valley.json").read_text())
    output = capture_demo(root / "data/catalog.sqlite", query, before, after)
    args.output.write_text(json.dumps(output, sort_keys=True, separators=(",", ":")) + "\n")
