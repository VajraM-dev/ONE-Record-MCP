"""FastMCP entry point. Registers all Phase 1 tools.

Lifespan:
  startup → configure logging, load nodes.yaml, build Redis cache + auth
            registry, load ontology, instantiate OneRecordClient.
  shutdown → close redis pool.

All tool handlers are async functions that wrap their body via
`errors.as_tool_response` so the LLM always sees structured responses.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastmcp import FastMCP

from onerecord_mcp.cache.redis import make_cache
from onerecord_mcp.config import CONFIG_DIR, load_nodes, settings
from onerecord_mcp.errors import as_tool_response
from onerecord_mcp.logging_setup import configure_logging, log
from onerecord_mcp.onerecord.auth import build_registry, host_of, known_secret_values
from onerecord_mcp.onerecord.client import OneRecordClient
from onerecord_mcp.onerecord.ontology import Ontology
from onerecord_mcp.tools.read import (
    AuditTrailInput,
    DiscoverInput,
    EventsInput,
    GetObjectInput,
    HeadInput,
    SearchInput,
    check_object_metadata,
    discover_server,
    get_audit_trail,
    get_logistics_events,
    get_logistics_object,
    search_shipment,
)
from onerecord_mcp.tools.write import (
    AccessRequestInput,
    CreateInput,
    SubscribeInput,
    UpdateInput,
    VerificationInput,
    create_logistics_object,
    request_access,
    signal_issue,
    subscribe_to_changes,
    update_logistics_object,
)

# Module-level singletons populated in lifespan.
state: dict = {}


def _parse_host_rewrites(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    out: dict[str, str] = {}
    for pair in raw.split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[k.strip()] = v.strip()
    return out


@asynccontextmanager
async def lifespan(server: FastMCP):
    import os

    load_dotenv(CONFIG_DIR / "local.env", override=False)
    configure_logging()
    log.info("server_starting", redis_url=settings.redis_url)

    cache = await make_cache()
    nodes = load_nodes()
    registry = build_registry(nodes, cache)
    nodes_by_host = {host_of(n.base_url): n for n in nodes}
    known_creds = known_secret_values(list(registry.by_host.values()))
    ontology = Ontology.load()
    rewrites = _parse_host_rewrites(os.environ.get("OUTBOUND_HOST_REWRITES"))
    client = OneRecordClient(
        registry=registry,
        nodes_by_host=nodes_by_host,
        known_creds=known_creds,
        outbound_host_rewrites=rewrites,
    )

    state["cache"] = cache
    state["client"] = client
    state["ontology"] = ontology

    log.info("server_ready", node_count=len(nodes))
    try:
        yield
    finally:
        await cache.close()
        log.info("server_stopped")


mcp = FastMCP("onerecord-mcp", lifespan=lifespan)


@mcp.tool(description="Get capabilities and version info of a ONE Record node.")
async def tool_discover_server(input: DiscoverInput) -> dict:
    return await as_tool_response(lambda: discover_server(input, state["client"]))


@mcp.tool(description="Fetch a logistics object by URI.")
async def tool_get_logistics_object(input: GetObjectInput) -> dict:
    return await as_tool_response(lambda: get_logistics_object(input, state["client"]))


@mcp.tool(description="Get the audit trail for a logistics object.")
async def tool_get_audit_trail(input: AuditTrailInput) -> dict:
    return await as_tool_response(lambda: get_audit_trail(input, state["client"]))


@mcp.tool(description="Get logistics events for a logistics object.")
async def tool_get_logistics_events(input: EventsInput) -> dict:
    return await as_tool_response(lambda: get_logistics_events(input, state["client"]))


@mcp.tool(description="Cheap existence/revision check via HEAD.")
async def tool_check_object_metadata(input: HeadInput) -> dict:
    return await as_tool_response(lambda: check_object_metadata(input, state["client"]))


@mcp.tool(description="Resolve a shipment URI by AWB or business identifier.")
async def tool_search_shipment(input: SearchInput) -> dict:
    return await as_tool_response(lambda: search_shipment(input, state["client"]))


@mcp.tool(description="Create a new logistics object after SHACL validation.")
async def tool_create_logistics_object(input: CreateInput) -> dict:
    return await as_tool_response(
        lambda: create_logistics_object(input, state["client"], state["ontology"])
    )


@mcp.tool(description="Update one field on a logistics object via JSON-LD PATCH.")
async def tool_update_logistics_object(input: UpdateInput) -> dict:
    return await as_tool_response(
        lambda: update_logistics_object(input, state["client"], state["ontology"])
    )


@mcp.tool(description="(Phase 2) Subscribe to changes — stubbed.")
async def tool_subscribe_to_changes(input: SubscribeInput) -> dict:
    return await as_tool_response(lambda: subscribe_to_changes(input))


@mcp.tool(description="(Phase 2) Request access — stubbed.")
async def tool_request_access(input: AccessRequestInput) -> dict:
    return await as_tool_response(lambda: request_access(input))


@mcp.tool(description="(Phase 2) File a verification — stubbed.")
async def tool_signal_issue(input: VerificationInput) -> dict:
    return await as_tool_response(lambda: signal_issue(input))


def main() -> None:
    import os

    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        mcp.run()
        return
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "8765"))
    path = os.environ.get("MCP_PATH", "/mcp")
    mcp.run(transport=transport, host=host, port=port, path=path)


if __name__ == "__main__":
    main()
