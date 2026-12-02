# Deployment

The [public SceneLedger replay](https://scene-ledger.pages.dev/) serves five static files on Cloudflare Pages. The hosted walkthrough includes selected metadata, receipts and aggregate benchmarks. Live search, replay and MCP use Python, SQLite and Shapely on the local machine. The catalog and its raw provider pages stay local.

| Component | Runtime |
| --- | --- |
| Recorded walkthrough | Cloudflare Pages free tier |
| Catalog acquisition | Local Python process reading bounded Earth Search pages |
| Index and evidence | Local SQLite catalog with R-tree and versioned scene membership |
| Queries, exact geometry and receipt replay | Local Python and Shapely |
| MCP | Local stdio subprocess using the official Python SDK |

Pages serves the walkthrough directly without a server runtime. A Workers version would need to replace or requalify the local SQLite and GEOS dependencies and add a hosted transport and access policy. The release provisions no paid service, embedding engine or remote query backend. It uses an existing Cloudflare account and a `pages.dev` hostname. [Pages direct upload](https://developers.cloudflare.com/pages/get-started/direct-upload/) · [Workers Python runtime](https://developers.cloudflare.com/workers/languages/python/) · [Pages limits](https://developers.cloudflare.com/pages/platform/limits/)

## Install the local wheel

```sh
python3 -m pip wheel --no-deps --wheel-dir dist .
python3 -m venv .venv-release
. .venv-release/bin/activate
python3 -m pip install 'dist/sceneledger-0.1.0-py3-none-any.whl[mcp]'
sceneledger --db data/catalog.sqlite list
sceneledger --db data/catalog.sqlite search --filter examples/tri-valley.json --limit 4
python3 scripts/smoke_installed.py --db data/catalog.sqlite --filter examples/tri-valley.json
```

Build the local catalog using the [capture commands](README.md#reproduce-the-capture) before searching or running the smoke test. Omit `[mcp]` from the installation for CLI-only use. The clean-wheel test on Apple Silicon ran outside the source checkout. It read the active manifest, called all three tools, resolved original footprint evidence and exercised the unknown-snapshot error. MCP negotiated protocol `2025-11-25`. Use `--before-snapshot` with an earlier snapshot ID to exercise the diff in the smoke script.

A host accepting an MCP server map can launch the following stdio configuration with absolute local paths.

```json
{
  "mcpServers": {
    "sceneledger": {
      "command": "/absolute/path/to/.venv-release/bin/python3",
      "args": ["-m", "sceneledger", "--db", "/absolute/path/to/data/catalog.sqlite", "serve"]
    }
  }
}
```

No environment secrets are needed by the local service. The OS account controls access to the read-only stdio process and catalog. Historical cursor tokens are local to the catalog that issued them. New catalogs use owner-only permissions on POSIX systems. Existing catalogs and backups retain their permissions. For a preexisting catalog on a shared machine, restrict its dedicated data directory to the owner with `chmod 700 data` and the database with `chmod 600 data/catalog.sqlite`. Keep the SQLite database and its signing key out of public exports.

## Publish and verify

```sh
python3 -m demo.bundle dist/pages
npx wrangler@4.169.1 pages deploy dist/pages --project-name scene-ledger --branch main
curl -fsS -I https://scene-ledger.pages.dev/
```

Use a fresh destination. The bundler stages only the HTML, CSS, JavaScript, a recorded evidence file, a recorded benchmark file and the `_headers` configuration. The public scripts and JSON are same-origin. A Content Security Policy restricts browser subresources to that origin. Framing, content sniffing and referrer leakage are also restricted. Non-asset paths return the public index fallback. There is no hosted search API. Keep Cloudflare credentials in Wrangler's authenticated environment. [Pages response headers](https://developers.cloudflare.com/pages/configuration/headers/)

The deployment was checked over HTTPS by comparing every asset byte for byte and verifying headers. Chrome opened both desktop and mobile layouts and verified loading, replay, scene selection, spatial evidence, the benchmark, and the unavailable-data state. [Offline CI workflow](.github/workflows/checks.yml) checks the installed CLI, Python tests, JavaScript syntax and static asset staging. Production deployment is a separate manual step.
