import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from secrets import token_bytes

from .model import SceneError, canonical, sha

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id TEXT PRIMARY KEY,
    manifest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_state (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    active TEXT REFERENCES snapshots(id),
    cursor_key BLOB NOT NULL CHECK(length(cursor_key) = 32)
);
CREATE TABLE IF NOT EXISTS pages (
    hash TEXT PRIMARY KEY,
    content BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS revisions (
    id INTEGER PRIMARY KEY,
    digest TEXT NOT NULL UNIQUE,
    collection TEXT NOT NULL,
    item_id TEXT NOT NULL,
    acquired TEXT NOT NULL,
    cloud REAL,
    geometry TEXT NOT NULL,
    west REAL NOT NULL,
    south REAL NOT NULL,
    east REAL NOT NULL,
    north REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS revisions_acquisition ON revisions(acquired, collection, item_id);
CREATE VIRTUAL TABLE IF NOT EXISTS footprints USING rtree(id, west, east, south, north);
CREATE TABLE IF NOT EXISTS members (
    snapshot TEXT NOT NULL REFERENCES snapshots(id),
    collection TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision INTEGER NOT NULL REFERENCES revisions(id),
    page TEXT NOT NULL REFERENCES pages(hash),
    offset INTEGER NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY(snapshot, collection, item_id),
    UNIQUE(snapshot, revision)
);
PRAGMA user_version = 1;
"""


@contextmanager
def connection(path, writable=False):
    path = Path(path)
    if not writable and not path.is_file():
        raise SceneError("catalog does not exist")
    if writable:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
    with closing(sqlite3.connect(path.resolve().as_uri() + ("?mode=rwc" if writable else "?mode=ro"),
                                uri=True, timeout=4)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if writable and version == 0:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("BEGIN IMMEDIATE; " + SCHEMA + " COMMIT;")
        elif version != 1:
            raise SceneError("unsupported catalog version")
        yield db


def publish(path, manifest, pages, scenes):
    encoded = canonical(manifest)
    snapshot = sha(encoded)
    if manifest["scenes"] != len(scenes):
        raise SceneError("scene count differs from capture manifest")
    with connection(path, writable=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO catalog_state VALUES (1, NULL, ?)", (token_bytes(32),))
        inserted = db.execute("INSERT OR IGNORE INTO snapshots VALUES (?, ?)", (snapshot, encoded.decode()))
        if inserted.rowcount:
            for page in pages:
                db.execute("INSERT OR IGNORE INTO pages VALUES (?, ?)", (page.digest, page.content))
            for scene in scenes:
                west, south, east, north = scene["bounds"]
                db.execute("""INSERT OR IGNORE INTO revisions
                    (digest, collection, item_id, acquired, cloud, geometry, west, south, east, north)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                           (scene["revision"], scene["collection"], scene["item_id"], scene["acquired"], scene["cloud"],
                            canonical(scene["geometry"]).decode(), west, south, east, north))
                revision = db.execute("SELECT id FROM revisions WHERE digest=?", (scene["revision"],)).fetchone()[0]
                db.execute("INSERT OR IGNORE INTO footprints VALUES (?, ?, ?, ?, ?)", (revision, west, east, south, north))
                db.execute("INSERT INTO members VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (snapshot, scene["collection"], scene["item_id"], revision, scene["page"],
                            scene["offset"], scene["source"]))
        db.execute("UPDATE catalog_state SET active=? WHERE id=1", (snapshot,))
    return snapshot


def snapshot_manifest(db, snapshot=None):
    if snapshot is None:
        active = db.execute("SELECT active FROM catalog_state WHERE id=1").fetchone()
        snapshot = active[0] if active else None
    row = db.execute("SELECT manifest FROM snapshots WHERE id=?", (snapshot,)).fetchone()
    if row is None:
        raise SceneError("snapshot unavailable")
    if sha(row[0].encode()) != snapshot:
        raise SceneError("snapshot manifest hash does not verify")
    return {"snapshot": snapshot, **json.loads(row[0])}


def snapshots(path):
    with connection(path) as db:
        ids = db.execute("SELECT id FROM snapshots ORDER BY rowid").fetchall()
        active = snapshot_manifest(db)["snapshot"]
        return {"active": active, "snapshots": [snapshot_manifest(db, row[0]) for row in ids]}
