# ONE Record MCP — Quickstart

Run this MCP server, point Claude Code or a Python client at it, drive every Phase 1 tool with example payloads.

## What you get

11 MCP tools over a real ONE Record node (NE:ONE):

| Tool | Purpose |
|------|---------|
| `tool_discover_server` | server capabilities + API version |
| `tool_get_logistics_object` | fetch logistics object by URI |
| `tool_get_audit_trail` | object change history |
| `tool_get_logistics_events` | object lifecycle events |
| `tool_check_object_metadata` | HEAD probe (existence + revision) |
| `tool_search_shipment` | resolve URI from AWB/business id (deployment-specific) |
| `tool_create_logistics_object` | POST a new object after SHACL preflight |
| `tool_update_logistics_object` | single-field PATCH via api:Change |
| `tool_subscribe_to_changes` | Phase 2 stub |
| `tool_request_access` | Phase 2 stub |
| `tool_signal_issue` | Phase 2 stub |

## Prerequisites

- Docker Desktop running.
- Git Bash / WSL / Linux shell. Commands below use forward-slash paths.
- `uv` installed (for Python client path).

## Step 1 — bring up the NE:ONE stack

```bash
git clone https://github.com/IATA-Cargo/one-record-first-steps.git
cd one-record-first-steps/docker-compose
docker compose up -d
docker compose ps          # wait until ne-one-server, keycloak, graph-db all "healthy"
```

Endpoints exposed on host:

| Service | URL |
|---------|-----|
| NE:ONE | http://localhost:8080 |
| Keycloak | http://localhost:8989 |
| GraphDB | http://localhost:7200 |
| NE:ONE View | http://localhost:3000 |

## Step 2 — bring up the MCP stack

```bash
cd <this repo>
docker compose -f docker/compose.yml up -d --build
docker ps                  # confirm onerecord-mcp + redis listed
```

`onerecord-mcp` listens on **http://localhost:8765/mcp** (Streamable HTTP transport).

Tail logs while testing:

```bash
docker logs -f onerecord-mcp
```

## Step 3 — seed a fixture

NE:ONE starts empty. Seed one shipment so the read/update tools have something to point at:

```bash
uv sync                                   # only first time
uv run python scripts/seed_neone.py
cat smoke-reports/seeded-uri.txt          # remember this URI
```

Output looks like:

```
status=201
seeded_uri=http://localhost:8080/logistics-objects/<uuid>
```

Use `seeded_uri` in the tool calls below.

---

## Path A — wire into Claude Code

Claude Code can attach to an HTTP MCP server. Two options.

### Option 1 — `claude mcp add`

```bash
claude mcp add onerecord --transport http http://localhost:8765/mcp
```

Then start a session:

```bash
claude
```

In the session, list the new tools:

```
/mcp
```

You should see `onerecord` listed with 11 tools.

### Option 2 — edit `.mcp.json` manually

Drop this in `~/.claude.json` (or the project-scoped `.mcp.json` at the repo root):

```json
{
  "mcpServers": {
    "onerecord": {
      "type": "http",
      "url": "http://localhost:8765/mcp"
    }
  }
}
```

Reload Claude Code.

### Sample prompts to try in Claude Code

Once the MCP is attached and `/mcp` shows `onerecord` connected:

> **Prompt 1 — discover**
> Use the `tool_discover_server` tool with `base_url=http://localhost:8080`. Show me the supported ontology versions.

> **Prompt 2 — read the seeded shipment**
> Read the logistics object at `<seeded_uri>` using `tool_get_logistics_object`. Tell me its airWaybill, goodsDescription, and current revision.

> **Prompt 3 — create a Piece**
> Create a new Piece object on `http://localhost:8080` with grossWeight 50 KGM via `tool_create_logistics_object`. Report the new URI from the Location header.

> **Prompt 4 — update goodsDescription**
> Update the seeded shipment's `goodsDescription` from "Roses" to "Tulips" via `tool_update_logistics_object`.

> **Prompt 5 — confused-deputy guard**
> Try to read `http://attacker.example/logistics-objects/x` via `tool_get_logistics_object`. I expect it to be refused.

> **Prompt 6 — SHACL block**
> Create a Piece with empty fields via `tool_create_logistics_object`. I expect the preflight ontology check to reject it.

---

## Path B — drive it from Python

Two flavors: the FastMCP client (recommended; same the smoke driver uses) or raw HTTP.

### B1 — FastMCP client

```python
"""ad-hoc MCP exercise — saves as scripts/try_mcp.py if you want."""
import asyncio
from fastmcp import Client

MCP_URL = "http://localhost:8765/mcp"
SEEDED_URI = "http://localhost:8080/logistics-objects/<paste seeded uri>"


async def main():
    async with Client(MCP_URL) as c:
        tools = await c.list_tools()
        print("available:", [t.name for t in tools])

        # 1. Discover
        r = await c.call_tool("tool_discover_server", {"input": {"base_url": "http://localhost:8080"}})
        print("discover:", r.data["ok"], r.data["data"]["body"]["hasSupportedApiVersion"])

        # 2. Read
        r = await c.call_tool("tool_get_logistics_object", {"input": {"uri": SEEDED_URI}})
        print("read:", r.data["ok"], r.data["data"]["body"].get("airWaybill"))

        # 3. HEAD
        r = await c.call_tool("tool_check_object_metadata", {"input": {"uri": SEEDED_URI}})
        print("head revision:", r.data["data"]["_headers"].get("revision"))

        # 4. Audit trail
        r = await c.call_tool("tool_get_audit_trail", {"input": {"uri": SEEDED_URI}})
        print("audit ok:", r.data["ok"])

        # 5. Create new Piece
        r = await c.call_tool(
            "tool_create_logistics_object",
            {
                "input": {
                    "node_base_url": "http://localhost:8080",
                    "type": "Piece",
                    "fields": {"grossWeight": {"value": 50, "unit": "KGM"}},
                }
            },
        )
        print("created:", r.data["data"]["_headers"]["location"])

        # 6. Update goodsDescription
        r = await c.call_tool(
            "tool_update_logistics_object",
            {
                "input": {
                    "object_uri": SEEDED_URI,
                    "field": "goodsDescription",
                    "from": "Roses",
                    "to": "Tulips",
                }
            },
        )
        print("update ok:", r.data["ok"])

        # 7. Confused-deputy
        r = await c.call_tool(
            "tool_get_logistics_object",
            {"input": {"uri": "http://attacker.example/logistics-objects/x"}},
        )
        print("confused-deputy refused:", r.data["error"] == "unknown_node")

        # 8. SHACL block on empty Piece
        r = await c.call_tool(
            "tool_create_logistics_object",
            {"input": {"node_base_url": "http://localhost:8080", "type": "Piece", "fields": {}}},
        )
        print("ontology block:", r.data["error"] == "ontology", "violations:", r.data.get("violations"))


asyncio.run(main())
```

Run with `uv run python scripts/try_mcp.py`.

### B2 — raw HTTP via httpx

If you want to skip the FastMCP client and speak Streamable HTTP directly:

```python
import asyncio, orjson
import httpx

MCP_URL = "http://localhost:8765/mcp"


async def main():
    async with httpx.AsyncClient(timeout=30.0) as c:
        # Streamable HTTP requires a session init handshake — easiest to just
        # use the fastmcp.Client. If you must do raw, set up the MCP framed
        # protocol over POST with an Accept header.
        pass


asyncio.run(main())
```

(Raw HTTP is fiddlier than it looks because of session/init framing. Use the FastMCP client unless you're writing an alternative MCP transport.)

---

## End-to-end smoke

Want to verify all 11 tools + security guard + ontology + 3 auth strategies in one shot?

```bash
uv run python scripts/seed_neone.py
uv run python scripts/run_smoke.py
cat smoke-reports/$(ls -t smoke-reports/*.md | head -1 | xargs basename)
```

Expected: 13/13 PASS. Three scenarios carry "known-limitation" notes (search endpoint shape, basic/mtls auth not supported by this NE:ONE stack).

## Inputs cheat sheet

```jsonc
// tool_discover_server
{"input": {"base_url": "http://localhost:8080"}}

// tool_get_logistics_object
{"input": {"uri": "http://localhost:8080/logistics-objects/<uuid>", "embedded": false}}

// tool_get_audit_trail
{"input": {"uri": "http://localhost:8080/logistics-objects/<uuid>"}}

// tool_get_logistics_events
{"input": {"uri": "http://localhost:8080/logistics-objects/<uuid>"}}

// tool_check_object_metadata     (HEAD)
{"input": {"uri": "http://localhost:8080/logistics-objects/<uuid>"}}

// tool_search_shipment
{"input": {"business_identifier": "020-12345678", "node_base_url": "http://localhost:8080"}}

// tool_create_logistics_object
{"input": {
  "node_base_url": "http://localhost:8080",
  "type": "Piece",
  "fields": {"grossWeight": {"value": 50, "unit": "KGM"}}
}}

// tool_update_logistics_object   (single-field PATCH via api:Change)
{"input": {
  "object_uri": "http://localhost:8080/logistics-objects/<uuid>",
  "field": "goodsDescription",
  "from": "Roses",
  "to": "Tulips"
}}

// Phase 2 stubs — return {"error":"not_implemented_phase_1"}
{"input": {}}    // for tool_subscribe_to_changes / tool_request_access / tool_signal_issue
```

## Response envelope

Every tool call returns:

```jsonc
{
  "ok": true | false,
  "data": <upstream payload>,    // when ok=true
  "error": "<slug>",             // when ok=false
  // plus shape-specific fields:
  //   unknown_node     → {host: "<bad-host>"}
  //   ontology         → {violations: [{path, message}, ...]}
  //   stale_revision   → {hint: "re-read the object then retry"}
  //   upstream         → {status, body_excerpt, hint}
  //   bad_input        → {hint}
  //   network          → {reason}
  //   redacted         → {}
  //   internal         → {}
}
```

## Common gotchas

- **NE:ONE bakes `localhost:8080` into every URI it emits** (per its `LO_ID_CONFIG_HOST=localhost`). Keep URIs in tool inputs in that form. The MCP container rewrites outbound HTTP to `ne-one-server:8080` automatically via `OUTBOUND_HOST_REWRITES` in `config/local.env`.
- **OAuth2 token cached in Redis** for `expires_in - 30s`. Restarting NE:ONE without restarting MCP can leave you with a token issued by a dead Keycloak realm — `docker compose -f docker/compose.yml restart mcp` clears it.
- **Confused-deputy guard fires before any HTTP call.** A URI whose host isn't in `config/nodes.yaml` returns `{"error": "unknown_node"}` with no outbound request.
- **SHACL preflight** runs on `tool_create_logistics_object` payloads + on `tool_update_logistics_object` change bodies. Required fields per `ontology/iata-shapes.ttl`:
  - `cargo:Piece` needs `cargo:grossWeight`
  - `cargo:Shipment` needs `cargo:airWaybill`
  Extend the shapes file as you add real validation rules.
- **`tool_search_shipment` 400s** against this stack — NE:ONE has no `/logistics-objects/search` endpoint with that payload shape. Deployment-specific; treat the 400 as expected.

## Tear down

```bash
docker compose -f docker/compose.yml down
cd /path/to/one-record-first-steps/docker-compose
docker compose down
```
