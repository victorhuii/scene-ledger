import argparse
import ctypes
import json
from datetime import datetime
from pathlib import Path

from benchmark.run import DATES, REAL, rectangles, run_query
from sceneledger.storage import connection, snapshot_manifest


def spatial_functions():
    library = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    pointer = ctypes.c_void_p
    number = ctypes.c_double
    for name, result, arguments in (
        ("CGPathCreateMutable", pointer, []),
        ("CGPathMoveToPoint", None, [pointer, pointer, number, number]),
        ("CGPathAddLineToPoint", None, [pointer, pointer, number, number]),
        ("CGPathCloseSubpath", None, [pointer]),
        ("CGPathIntersectsPath", ctypes.c_bool, [pointer, pointer, ctypes.c_bool]),
        ("CGPathRelease", None, [pointer]),
    ):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
    return library


def make_path(library, parts):
    path = library.CGPathCreateMutable()
    for rings in parts:
        for ring in rings:
            library.CGPathMoveToPoint(path, None, *ring[0])
            for point in ring[1:]:
                library.CGPathAddLineToPoint(path, None, *point)
            library.CGPathCloseSubpath(path)
    return path


def compare(path):
    library = spatial_functions()
    with connection(path) as db:
        manifest = snapshot_manifest(db)
        if manifest["kind"] != "earth-search-capture":
            raise ValueError("expected a real Earth Search capture")
        snapshot = manifest["snapshot"]
        source = {}
        start, end = (datetime.fromisoformat(value) for value in DATES.split("/"))
        for page in manifest["pages"]:
            raw = db.execute("SELECT content FROM pages WHERE hash=?", (page["sha256"],)).fetchone()[0]
            for item in json.loads(raw)["features"]:
                key = item["collection"], item["id"]
                if key in source:
                    continue
                properties = item["properties"]
                geometry = item["geometry"]
                parts = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
                source[key] = (datetime.fromisoformat(properties["datetime"]), properties.get("eo:cloud_cover"),
                               make_path(library, parts))
        disagreements = intersections = 0
        try:
            for index, bounds in enumerate(rectangles(REAL)):
                west, south, east, north = bounds
                ring = [(west, south), (east, south), (east, north), (west, north)]
                rectangle = make_path(library, [[ring]])
                cloud = 30 if index % 2 else None
                try:
                    expected = {key for key, (date, cover, shape) in source.items()
                                if start <= date < end and (cloud is None or cover is not None and cover <= cloud)
                                and library.CGPathIntersectsPath(shape, rectangle, True)}
                finally:
                    library.CGPathRelease(rectangle)
                keys, _ = run_query(db, snapshot, bounds, "indexed", cloud)
                intersections += len(expected)
                disagreements += len(expected ^ {(collection, name) for _, collection, name, _ in keys})
        finally:
            for _, _, shape in source.values():
                library.CGPathRelease(shape)
    return {"snapshot": snapshot, "real_scenes": len(source), "windows": 12,
            "matches": intersections, "membership_disagreements": disagreements}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cross-check the frozen real benchmark on macOS 13 or newer.")
    parser.add_argument("--db", type=Path, required=True)
    result = compare(parser.parse_args().db)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["membership_disagreements"]))
