# ONE Record MCP

Security-first **Model Context Protocol** server that turns any LLM into a first-class client of an [IATA ONE Record](https://www.iata.org/en/programs/cargo/e/onerecord/) node. Phase 1 ships read + write tools, SHACL preflight, confused-deputy guard, and a 13-scenario smoke harness — green against the [IATA-Cargo/one-record-first-steps](https://github.com/IATA-Cargo/one-record-first-steps) NE:ONE stack.

## At a glance

- **Stateless protocol translator.** No shipment data persisted. Redis caches only OAuth tokens.
- **11 MCP tools**: 6 reads, 2 real writes (create + single-field PATCH via `api:Change`), 3 Phase 2 stubs.
- **5 auth strategies** bound at config load: `bearer`, `basic`, `oauth2_client_credentials`, `mtls`, `passthrough_header`. Confused-deputy refusal before any network I/O.
- **SHACL preflight** blocks invalid writes before the request leaves the box.
- **HTTP transport** via FastMCP — visible in `docker ps`, attachable from Claude Code or any MCP client.

## Stack

Python 3.12, uv, FastMCP, httpx async, anyio, asyncer, pyld, pyshacl, rdflib, pydantic v2, pydantic-settings, redis-py async, orjson, pendulum, structlog, uuid-utils, ruff, pytest, respx, testcontainers, Docker multi-stage.

## Quick start

Detailed walkthrough in [`docs/mcp-quickstart.md`](docs/mcp-quickstart.md). Short version:

```bash
# 1. Start NE:ONE (one-time clone)
git clone https://github.com/IATA-Cargo/one-record-first-steps.git ../one-record-first-steps
docker compose -f ../one-record-first-steps/docker-compose/docker-compose.yml up -d

# 2. Start MCP + Redis on the same network
docker compose -f docker/compose.yml up -d --build

# 3. Seed a fixture shipment
uv sync
uv run python scripts/seed_neone.py

# 4. Smoke
uv run python scripts/run_smoke.py
cat smoke-reports/$(ls -t smoke-reports/*.md | head -1 | xargs basename)
```

MCP listens at `http://localhost:8765/mcp` over Streamable HTTP.

### Attach from Claude Code

```bash
claude mcp add onerecord --transport http http://localhost:8765/mcp
```

Open Claude Code, run `/mcp`, confirm `onerecord` shows 11 tools. Sample prompts in [`docs/mcp-quickstart.md`](docs/mcp-quickstart.md).

### Drive from Python

```python
from fastmcp import Client
import asyncio

async def main():
    async with Client("http://localhost:8765/mcp") as c:
        r = await c.call_tool("tool_discover_server", {"input": {"base_url": "http://localhost:8080"}})
        print(r.data)

asyncio.run(main())
```

## Configuration

| File | Purpose |
|------|---------|
| `config/nodes.yaml` | Per-node base_url + auth strategy (bound to host at config load) |
| `config/local.env` | Secrets, `REDIS_URL`, `OUTBOUND_HOST_REWRITES` (gitignored) |
| `config/local.env.example` | Template for local.env |
| `ontology/iata-cargo-3.2.0.ttl` | IATA Cargo data model |
| `ontology/one-record-api-2.2.0.ttl` | ONE Record API ontology |
| `ontology/iata-shapes.ttl` | Minimal SHACL shapes for preflight |

## Layout

```
src/onerecord_mcp/
├── server.py              FastMCP entry + lifespan + 11 @mcp.tool handlers
├── config.py              Pydantic settings + per-node YAML loader
├── logging_setup.py       structlog JSON to stderr
├── errors.py              as_tool_response envelope
├── onerecord/
│   ├── auth.py            5 strategies + AuthRegistry + host_of helper
│   ├── client.py          httpx wrapper, retry, redaction, outbound rewrite
│   ├── ontology.py        SHACL preflight via asyncify(pyshacl.validate)
│   ├── patch_builder.py   build_change → api:Change body
│   └── secrets.py         from_env / from_file
├── tools/
│   ├── read.py            6 read tools
│   └── write.py           2 real writes + 3 Phase 2 stubs
└── cache/
    └── redis.py           OAuth token TTL cache
```

## Tests

```bash
uv run pytest -m "not integration"   # unit + component
uv run pytest -m integration         # testcontainers NE:ONE round trip
```

Latest run: **23/23 PASS**, 1 integration deselected (needs a real NE:ONE image tag).

## Smoke

13-scenario driver against a live NE:ONE node. Procedure: [`docs/smoke-test.md`](docs/smoke-test.md). Latest report: **13/13 PASS** (3 with documented known-limitation notes for this NE:ONE deployment).

## Documents

| Doc | Use it for |
|-----|------------|
| [`docs/mcp-quickstart.md`](docs/mcp-quickstart.md) | Bring up + attach + sample queries |
| [`docs/smoke-test.md`](docs/smoke-test.md) | Smoke procedure |
| [`docs/phase-1-implementation-log.md`](docs/phase-1-implementation-log.md) | Chronological build log + decisions |
| [`docs/phase-2-backlog.md`](docs/phase-2-backlog.md) | Deferred work |
| [`docs/superpowers/specs/2026-05-21-onerecord-mcp-phase1-design.md`](docs/superpowers/specs/2026-05-21-onerecord-mcp-phase1-design.md) | Phase 1 design spec |
| [`docs/superpowers/plans/2026-05-21-onerecord-mcp-phase1.md`](docs/superpowers/plans/2026-05-21-onerecord-mcp-phase1.md) | Step-by-step implementation plan |

## License

[MIT](LICENSE) © Prathamesh Kulkarni
