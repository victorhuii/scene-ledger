import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .capture import capture
from .model import SceneError
from .search import STRATEGIES, diff_results, item_evidence, replay_page, search_scenes
from .storage import publish, snapshots


def main():
    parser = argparse.ArgumentParser(prog="sceneledger")
    parser.add_argument("--db", type=Path, default=Path("data/catalog.sqlite"))
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("capture")
    collect.add_argument("--bbox", required=True)
    collect.add_argument("--interval", required=True)
    collect.add_argument("--page-size", type=int, default=20)
    commands.add_parser("list")
    query = commands.add_parser("search")
    query.add_argument("--filter", type=Path, required=True)
    query.add_argument("--snapshot")
    query.add_argument("--cursor")
    query.add_argument("--limit", type=int, default=10)
    query.add_argument("--strategy", choices=STRATEGIES, default="indexed")
    replay = commands.add_parser("replay")
    replay.add_argument("receipt", type=Path)
    diff = commands.add_parser("diff")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    evidence = commands.add_parser("evidence")
    evidence.add_argument("snapshot")
    evidence.add_argument("collection")
    evidence.add_argument("item")
    commands.add_parser("serve")
    args = parser.parse_args()
    try:
        if args.command == "capture":
            bbox = [float(part) for part in args.bbox.split(",")]
            manifest, pages, scenes = capture(bbox, args.interval, args.page_size)
            output = {"snapshot": publish(args.db, manifest, pages, scenes), **manifest}
        elif args.command == "list":
            output = snapshots(args.db)
        elif args.command == "search":
            payload = json.loads(args.filter.read_text())
            if not isinstance(payload, dict) or not {"polygon", "interval"} <= payload.keys() or (
                payload.keys() - {"polygon", "interval", "max_cloud"}
            ):
                raise SceneError("filter requires polygon and interval, with optional max_cloud")
            output = search_scenes(args.db, **payload, snapshot=args.snapshot, limit=args.limit,
                                   cursor=args.cursor, strategy=args.strategy)
        elif args.command == "replay":
            output = replay_page(args.db, json.loads(args.receipt.read_text()))
        elif args.command == "diff":
            output = diff_results(args.db, json.loads(args.before.read_text()), json.loads(args.after.read_text()))
        elif args.command == "evidence":
            output = item_evidence(args.db, args.snapshot, args.collection, args.item)
        else:
            from .mcp_server import serve
            serve(args.db)
            return 0
        print(json.dumps(output, indent=2, sort_keys=True))
    except (OSError, sqlite3.Error, ValueError, ImportError) as error:
        print(f"{args.command}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
