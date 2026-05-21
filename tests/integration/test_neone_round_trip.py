"""End-to-end round trip through a real NE:ONE container."""

from __future__ import annotations

import pytest

from onerecord_mcp.config import BearerAuth, NodeConfig
from onerecord_mcp.onerecord.auth import build_registry, host_of
from onerecord_mcp.onerecord.client import OneRecordClient
from onerecord_mcp.tools.read import DiscoverInput, discover_server

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_discover_against_neone(neone_container, monkeypatch):
    monkeypatch.setenv("NEONE_BEARER", "dev-token")
    node = NodeConfig(
        base_url=neone_container,
        auth=BearerAuth(token_env="NEONE_BEARER"),
    )
    reg = build_registry([node], cache=None)
    client = OneRecordClient(
        registry=reg,
        nodes_by_host={host_of(neone_container): node},
        known_creds=[],
    )
    out = await discover_server(DiscoverInput(base_url=neone_container), client)
    assert out["_status"] == 200
