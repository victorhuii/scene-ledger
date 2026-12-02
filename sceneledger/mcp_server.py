from typing import Annotated
import sqlite3

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from .model import SceneError, canonical, digest_string
from .search import diff_results, item_evidence, replay_page, search_scenes
from .storage import connection, snapshot_manifest

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
Limit = Annotated[int, Field(strict=True, ge=1, le=100)]
Cloud = Annotated[float, Field(strict=True, ge=0, le=100, allow_inf_nan=False)]


def tool_result(operation, *args):
    try:
        payload = operation(*args)
        failed = False
    except SceneError as error:
        payload = {"error": str(error)}
        failed = True
    except (OSError, sqlite3.Error):
        payload = {"error": "local catalog could not be read"}
        failed = True
    return CallToolResult(content=[TextContent(type="text", text=canonical(payload).decode())],
                          structuredContent=payload, isError=failed)

def create_server(db):
    server = FastMCP("SceneLedger", instructions="Search a local Sentinel-2 metadata capture. Membership changes describe local observations.")

    @server.tool(name="search_scenes", annotations=READ_ONLY,
                 description="Search one local snapshot using exact footprint intersection, time bounds and optional cloud cap.")
    def search_tool(polygon: dict, interval: str, max_cloud: Cloud | None = None, limit: Limit = 10,
                    snapshot: str | None = None, cursor: str | None = None) -> CallToolResult:
        return tool_result(search_scenes, db, polygon, interval, max_cloud, limit, snapshot, cursor)

    @server.tool(name="replay_receipt", annotations=READ_ONLY, description="Rebuild a page and verify its exact receipt.")
    def replay_tool(receipt: dict) -> CallToolResult:
        return tool_result(replay_page, db, receipt)

    @server.tool(name="diff_results", annotations=READ_ONLY,
                 description="Compare complete results in two local captures using the same query filter.")
    def diff_tool(receipt_a: dict, receipt_b: dict) -> CallToolResult:
        return tool_result(diff_results, db, receipt_a, receipt_b)

    @server.resource("scene://catalog/active", mime_type="application/json")
    def active() -> str:
        with connection(db) as catalog:
            return canonical(snapshot_manifest(catalog)).decode()

    @server.resource("scene://snapshot/{snapshot}/manifest", mime_type="application/json")
    def manifest(snapshot: str) -> str:
        with connection(db) as catalog:
            return canonical(snapshot_manifest(catalog, digest_string(snapshot))).decode()

    @server.resource("scene://snapshot/{snapshot}/item/{collection}/{item_id}", mime_type="application/json")
    def item(snapshot: str, collection: str, item_id: str) -> str:
        return canonical(item_evidence(db, snapshot, collection, item_id)).decode()

    return server


def serve(db):
    create_server(db).run(transport="stdio")
