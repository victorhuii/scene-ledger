import argparse
import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke(db, query, earlier):
    parameters = StdioServerParameters(command=sys.executable, args=[
        "-m", "sceneledger", "--db", str(db.resolve()), "serve",
    ])
    async with asyncio.timeout(20), stdio_client(parameters) as streams:
        async with ClientSession(*streams, read_timeout_seconds=timedelta(seconds=5)) as client:
            server = await client.initialize()
            tools = {tool.name for tool in (await client.list_tools()).tools}
            if tools != {"search_scenes", "replay_receipt", "diff_results"}:
                raise RuntimeError("installed tool discovery failed")
            active = await client.read_resource("scene://catalog/active")
            snapshot = json.loads(active.contents[0].text)["snapshot"]
            result = await client.call_tool("search_scenes", query | {"limit": 4})
            page = result.structuredContent
            if result.isError or not page or page["snapshot"] != snapshot or not page["items"]:
                raise RuntimeError("installed search failed")
            replay = await client.call_tool("replay_receipt", {"receipt": page["receipt"]})
            if replay.isError or replay.structuredContent["receipt"] != page["receipt"]:
                raise RuntimeError("installed replay failed")
            scene = page["items"][0]
            resource = await client.read_resource(
                f"scene://snapshot/{snapshot}/item/{scene['collection']}/{scene['item_id']}"
            )
            evidence = json.loads(resource.contents[0].text)
            if evidence["revision"] != scene["revision"] or "geometry" not in evidence:
                raise RuntimeError("installed source evidence failed")
            if earlier:
                old = await client.call_tool("search_scenes", query | {"snapshot": earlier, "limit": 4})
                if old.isError or not old.structuredContent:
                    raise RuntimeError("installed pinned search failed")
                diff = await client.call_tool("diff_results", {
                    "receipt_a": old.structuredContent["receipt"], "receipt_b": page["receipt"],
                })
                change = diff.structuredContent
                if diff.isError or not change or change["before"] != earlier or change["after"] != snapshot:
                    raise RuntimeError("installed diff failed")
            invalid = await client.call_tool("search_scenes", query | {"snapshot": "f" * 64})
            if not invalid.isError or invalid.structuredContent != {"error": "snapshot unavailable"}:
                raise RuntimeError("installed missing-snapshot handling failed")
            return {"protocol": server.protocolVersion, "tools": sorted(tools), "snapshot": snapshot,
                    "scene": scene["item_id"], "receipt": page["receipt"]["sha256"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--filter", required=True, type=Path)
    parser.add_argument("--before-snapshot")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(smoke(args.db, json.loads(args.filter.read_text()), args.before_snapshot)), indent=2))
