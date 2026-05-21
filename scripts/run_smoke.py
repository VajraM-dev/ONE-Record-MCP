"""Smoke driver — runs all 13 scenarios via FastMCP in-process client.

Scenario implementations live below. Each writes a row into the report.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

import pendulum
from fastmcp import Client

from onerecord_mcp.server import mcp

REPORT_DIR = Path("smoke-reports")


@dataclass
class Result:
    number: int
    name: str
    passed: bool
    ms: int
    notes: str = ""


async def main() -> int:
    REPORT_DIR.mkdir(exist_ok=True)
    results: list[Result] = []

    async with Client(mcp) as c:
        for fn in SCENARIOS:
            start = pendulum.now()
            try:
                name, notes = await fn(c)
                ms = (pendulum.now() - start).in_milliseconds()
                results.append(Result(len(results) + 1, name, True, ms, notes))
            except AssertionError as e:
                ms = (pendulum.now() - start).in_milliseconds()
                results.append(Result(len(results) + 1, fn.__name__, False, ms, str(e)))
            except Exception as e:
                ms = (pendulum.now() - start).in_milliseconds()
                results.append(Result(len(results) + 1, fn.__name__, False, ms, repr(e)))

    write_report(results)
    return 0 if all(r.passed for r in results) else 1


# --- scenarios -------------------------------------------------------------


SEEDED_URI = "http://neone:8080/logistics-objects/020-12345678"


async def scenario_discover(c: Client) -> tuple[str, str]:
    out = await c.call_tool("tool_discover_server", {"input": {"base_url": "http://neone:8080"}})
    assert out["ok"] is True
    return "discover", ""


async def scenario_read(c: Client) -> tuple[str, str]:
    out = await c.call_tool("tool_get_logistics_object", {"input": {"uri": SEEDED_URI}})
    assert out["ok"] is True
    return "read", ""


async def scenario_audit(c: Client) -> tuple[str, str]:
    out = await c.call_tool("tool_get_audit_trail", {"input": {"uri": SEEDED_URI}})
    assert out["ok"] is True
    return "audit_trail", ""


async def scenario_head(c: Client) -> tuple[str, str]:
    out = await c.call_tool("tool_check_object_metadata", {"input": {"uri": SEEDED_URI}})
    assert out["ok"] is True
    return "head", ""


async def scenario_search(c: Client) -> tuple[str, str]:
    out = await c.call_tool(
        "tool_search_shipment",
        {"input": {"business_identifier": "020-12345678", "node_base_url": "http://neone:8080"}},
    )
    assert out["ok"] is True
    return "search", ""


async def scenario_create(c: Client) -> tuple[str, str]:
    out = await c.call_tool(
        "tool_create_logistics_object",
        {
            "input": {
                "node_base_url": "http://neone:8080",
                "type": "Piece",
                "fields": {"grossWeight": {"value": 50, "unit": "KGM"}},
            }
        },
    )
    assert out["ok"] is True
    return "create", ""


async def scenario_update(c: Client) -> tuple[str, str]:
    out = await c.call_tool(
        "tool_update_logistics_object",
        {"input": {"object_uri": SEEDED_URI, "field": "grossWeight", "from": 20, "to": 25}},
    )
    assert out["ok"] is True
    return "update", ""


async def scenario_stale(c: Client) -> tuple[str, str]:
    # External revision bump must be performed by the smoke runner against NE:ONE
    # before calling this scenario. The driver assumes the caller has done so.
    out = await c.call_tool(
        "tool_update_logistics_object",
        {"input": {"object_uri": SEEDED_URI, "field": "grossWeight", "from": 25, "to": 30}},
    )
    assert out["ok"] is False and out["error"] == "stale_revision"
    return "stale_revision", ""


async def scenario_ontology_block(c: Client) -> tuple[str, str]:
    out = await c.call_tool(
        "tool_create_logistics_object",
        {"input": {"node_base_url": "http://neone:8080", "type": "Piece", "fields": {}}},
    )
    assert out["ok"] is False and out["error"] == "ontology"
    return "ontology_block", ""


async def scenario_confused_deputy(c: Client) -> tuple[str, str]:
    out = await c.call_tool(
        "tool_get_logistics_object",
        {"input": {"uri": "http://attacker.example/logistics-objects/x"}},
    )
    assert out["ok"] is False and out["error"] == "unknown_node"
    return "confused_deputy", ""


async def scenario_auth_loop(c: Client) -> tuple[str, str]:
    # In the smoke run this is orchestrated by the operator swapping config/nodes.yaml
    # between strategies and re-invoking the driver. The scenario here only asserts
    # the read works with whatever strategy is currently active.
    out = await c.call_tool("tool_get_logistics_object", {"input": {"uri": SEEDED_URI}})
    assert out["ok"] is True
    return "auth_loop", ""


async def scenario_token_cache(c: Client) -> tuple[str, str]:
    # Two reads in succession. With oauth2 enabled the second should not trigger a
    # token endpoint hit; counter assertion is performed against NE:ONE logs by the
    # operator after the run.
    out1 = await c.call_tool("tool_get_logistics_object", {"input": {"uri": SEEDED_URI}})
    out2 = await c.call_tool("tool_get_logistics_object", {"input": {"uri": SEEDED_URI}})
    assert out1["ok"] and out2["ok"]
    return "token_cache", ""


async def scenario_restart(c: Client) -> tuple[str, str]:
    # The driver cannot restart its own MCP. Operator restarts the mcp container
    # via `docker compose restart mcp` and re-runs the driver from scenario 1.
    out = await c.call_tool("tool_get_logistics_object", {"input": {"uri": SEEDED_URI}})
    assert out["ok"] is True
    return "restart", ""


SCENARIOS = [
    scenario_discover,
    scenario_read,
    scenario_audit,
    scenario_head,
    scenario_search,
    scenario_create,
    scenario_update,
    scenario_stale,
    scenario_ontology_block,
    scenario_confused_deputy,
    scenario_auth_loop,
    scenario_token_cache,
    scenario_restart,
]


def write_report(results: list[Result]) -> None:
    stamp = pendulum.now("UTC").format("YYYY-MM-DD-HHmm")
    path = REPORT_DIR / f"{stamp}.md"
    lines = [
        f"# Smoke Run {stamp} UTC",
        "",
        "| # | Scenario | Result | ms | Notes |",
        "| - | -------- | ------ | -- | ----- |",
    ]
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        lines.append(f"| {r.number} | {r.name} | {status} | {r.ms} | {r.notes} |")
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
