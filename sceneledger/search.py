import base64
import hmac
import json
from itertools import islice

from shapely.geometry import mapping

from .capture import project
from .model import SceneError, canonical, digest_string, identifier, interval as parse_interval, number, polygon, sha, timestamp
from .storage import connection, snapshot_manifest

STRATEGIES = ("indexed", "scan", "envelope")


def search_query(geometry, interval, max_cloud, limit, strategy):
    area = polygon(geometry).normalize()
    start, end = parse_interval(interval)
    if max_cloud is not None and not number(max_cloud, 0, 100):
        raise SceneError("cloud threshold must be between zero and 100")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise SceneError("limit must be an integer from 1 to 100")
    if strategy not in STRATEGIES:
        raise SceneError("unsupported search strategy")
    normalized = json.loads(canonical(mapping(area)))
    return {"polygon": normalized, "interval": f"{start}/{end}",
            "max_cloud": None if max_cloud is None else float(max_cloud),
            "limit": limit, "strategy": strategy}, area


def cursor_key(db):
    return db.execute("SELECT cursor_key FROM catalog_state WHERE id=1").fetchone()[0]


def encode_cursor(db, snapshot, query, after):
    content = canonical({"v": 1, "snapshot": snapshot, "filter": sha(canonical(query)), "after": after})
    return base64.urlsafe_b64encode(content).decode().rstrip("=") + "." + hmac.digest(cursor_key(db), content, "sha256").hex()


def decode_cursor(db, token):
    if not isinstance(token, str) or len(token) > 1024:
        raise SceneError("invalid cursor")
    try:
        body, signature = token.split(".")
        content = base64.b64decode(body + "=" * (-len(body) % 4), altchars=b"-_", validate=True)
        actual = hmac.digest(cursor_key(db), content, "sha256").hex()
        if not hmac.compare_digest(signature, actual):
            raise SceneError("invalid cursor signature")
        fields = json.loads(content)
        if fields["v"] != 1:
            raise SceneError("unsupported cursor version")
        return fields
    except (ValueError, TypeError, KeyError) as error:
        raise SceneError("invalid cursor") from error


def ordered_matches(db, snapshot, query, area, after=None, stats=None):
    start, end = parse_interval(query["interval"])
    use_index = query["strategy"] != "scan"
    tables = (
        "footprints f CROSS JOIN revisions r ON r.id = f.id CROSS JOIN members m ON m.revision = r.id"
        if use_index else "revisions r JOIN members m ON m.revision = r.id"
    )
    sql = f"""SELECT r.digest AS revision, m.collection, m.item_id, r.acquired, r.cloud, r.geometry,
              r.west, r.south, r.east, r.north, m.page, m.offset, m.source
              FROM {tables}
              WHERE m.snapshot = ? AND r.acquired >= ? AND r.acquired < ?"""
    args = [snapshot, start, end]
    if query["max_cloud"] is not None:
        sql += " AND r.cloud <= ?"
        args.append(query["max_cloud"])
    if use_index:
        west, south, east, north = area.bounds
        sql += " AND f.east >= ? AND f.west <= ? AND f.north >= ? AND f.south <= ?"
        args.extend((west, east, south, north))
    if after is not None:
        sql += " AND (r.acquired, m.collection, m.item_id) > (?, ?, ?)"
        args.extend(after)
    sql += " ORDER BY r.acquired, m.collection, m.item_id"
    for row in db.execute(sql, args):
        if stats is not None:
            stats["examined"] += 1
        if query["strategy"] == "envelope":
            west, south, east, north = area.bounds
            if row["east"] < west or row["west"] > east or row["north"] < south or row["south"] > north:
                continue
        elif not area.intersects(polygon(json.loads(row["geometry"]))):
            continue
        yield row


def public_row(row):
    return {"collection": row["collection"], "item_id": row["item_id"], "revision": row["revision"],
            "acquired": row["acquired"], "cloud": row["cloud"],
            "bbox": [row["west"], row["south"], row["east"], row["north"]],
            "evidence": {"page_sha256": row["page"], "feature_index": row["offset"], "source": row["source"]}}


def row_key(row):
    return [row["acquired"], row["collection"], row["item_id"]]


def make_page(db, snapshot, query, area, after):
    stats = {"examined": 0}
    rows = list(islice(ordered_matches(db, snapshot, query, area, after, stats), query["limit"] + 1))
    more = len(rows) > query["limit"]
    rows = rows[:query["limit"]]
    items = [public_row(row) for row in rows]
    following = row_key(rows[-1]) if more else None
    body = {"version": 1, "snapshot": snapshot, "query": query, "after": after, "following": following,
            "items_sha256": sha(canonical(items))}
    receipt = {**body, "sha256": sha(canonical(body))}
    return {"snapshot": snapshot, "items": items, "next_cursor": encode_cursor(db, snapshot, query, following) if more else None,
            "candidates_examined": stats["examined"], "receipt": receipt}


def search_scenes(db, polygon, interval, max_cloud=None, limit=10, snapshot=None, cursor=None, strategy="indexed"):
    query, area = search_query(polygon, interval, max_cloud, limit, strategy)
    with connection(db) as catalog:
        after = None
        if cursor is not None:
            fields = decode_cursor(catalog, cursor)
            if fields["filter"] != sha(canonical(query)) or (snapshot is not None and fields["snapshot"] != snapshot):
                raise SceneError("cursor does not match the requested snapshot and filter")
            snapshot, after = fields["snapshot"], fields["after"]
        if snapshot is not None:
            digest_string(snapshot)
        snapshot = snapshot_manifest(catalog, snapshot)["snapshot"]
        return make_page(catalog, snapshot, query, area, after)


def replay_page(db, receipt):
    if not isinstance(receipt, dict) or set(receipt) != {
        "version", "snapshot", "query", "after", "following", "items_sha256", "sha256",
    }:
        raise SceneError("invalid receipt shape")
    try:
        body = {key: value for key, value in receipt.items() if key != "sha256"}
        if sha(canonical(body)) != receipt["sha256"]:
            raise SceneError("receipt hash does not verify")
        query, area = search_query(**{
            "geometry": receipt["query"]["polygon"],
            **{key: receipt["query"][key] for key in ("interval", "max_cloud", "limit", "strategy")},
        })
        snapshot = digest_string(receipt["snapshot"])
        after = receipt["after"]
        if after is not None:
            if not isinstance(after, list) or len(after) != 3 or timestamp(after[0]) != after[0]:
                raise SceneError("invalid receipt boundary")
            identifier(after[1])
            identifier(after[2])
    except (KeyError, TypeError) as error:
        raise SceneError("invalid receipt") from error
    with connection(db) as catalog:
        snapshot_manifest(catalog, snapshot)
        result = make_page(catalog, snapshot, query, area, after)
    if result["receipt"] != receipt:
        raise SceneError("receipt content or result hash does not verify")
    return result


def diff_results(db, receipt_a, receipt_b):
    left = replay_page(db, receipt_a)["receipt"]
    right = replay_page(db, receipt_b)["receipt"]
    filter_keys = ("polygon", "interval", "max_cloud", "strategy")
    if any(left["query"][key] != right["query"][key] for key in filter_keys):
        raise SceneError("receipts must use the same spatial, temporal and cloud filter")
    if left["query"]["strategy"] != "indexed":
        raise SceneError("only exact indexed receipts support comparison")
    area = polygon(left["query"]["polygon"])
    with connection(db) as catalog:
        before, after = (
            {(row["collection"], row["item_id"]): row["revision"] for row in
             ordered_matches(catalog, receipt["snapshot"], receipt["query"], area)}
            for receipt in (left, right)
        )
    return {
        "before": left["snapshot"], "after": right["snapshot"], "before_count": len(before), "after_count": len(after),
        "added": [{"collection": key[0], "item_id": key[1], "revision": after[key]} for key in sorted(after.keys() - before)],
        "removed": [{"collection": key[0], "item_id": key[1], "revision": before[key]} for key in sorted(before.keys() - after)],
        "changed": [{"collection": key[0], "item_id": key[1], "before": before[key], "after": after[key]}
                    for key in sorted(before.keys() & after) if before[key] != after[key]],
        "scope": "local captured membership only",
    }


def item_evidence(db, snapshot, collection, item_id):
    digest_string(snapshot)
    identifier(collection)
    identifier(item_id)
    with connection(db) as catalog:
        manifest = snapshot_manifest(catalog, snapshot)
        row = catalog.execute("""SELECT r.digest AS revision, m.collection, m.item_id, r.acquired, r.cloud, r.geometry,
                                r.west, r.south, r.east, r.north, m.page, m.offset, m.source, p.content
                                FROM members m JOIN revisions r ON m.revision=r.id JOIN pages p ON p.hash=m.page
                                WHERE m.snapshot=? AND m.collection=? AND m.item_id=?""",
                              (snapshot, collection, item_id)).fetchone()
        if row is None:
            raise SceneError("item unavailable in snapshot")
        if sha(row["content"]) != row["page"]:
            raise SceneError("raw page hash does not verify")
        try:
            if row["offset"] < 0:
                raise SceneError("negative feature index")
            feature = json.loads(row["content"])["features"][row["offset"]]
            original = project(feature, row["page"], row["offset"])
            source_page = next(page["url"] for page in manifest["pages"] if page["sha256"] == row["page"])
        except (KeyError, IndexError, TypeError, StopIteration, ValueError) as error:
            raise SceneError("scene evidence locator is invalid") from error
        if original["revision"] != row["revision"]:
            raise SceneError("raw feature revision does not verify")
        if (any(original[key] != row[key] for key in ("collection", "item_id", "acquired", "cloud", "source"))
                or canonical(original["geometry"]).decode() != row["geometry"]
                or original["bounds"] != tuple(row[key] for key in ("west", "south", "east", "north"))):
            raise SceneError("stored projection differs from the raw feature")
        return {"snapshot": snapshot, **public_row(row), "geometry": original["geometry"], "page_url": source_page}
