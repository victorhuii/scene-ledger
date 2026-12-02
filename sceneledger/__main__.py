import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .capture import capture
from .model import SceneError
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
    args = parser.parse_args()
    try:
        if args.command == "capture":
            bbox = [float(part) for part in args.bbox.split(",")]
            manifest, pages, scenes = capture(bbox, args.interval, args.page_size)
            output = {"snapshot": publish(args.db, manifest, pages, scenes), **manifest}
        else:
            output = snapshots(args.db)
        print(json.dumps(output, indent=2, sort_keys=True))
    except (SceneError, OSError, sqlite3.Error, ValueError) as error:
        print(f"{args.command}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
