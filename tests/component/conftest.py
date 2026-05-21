"""Component-level fixtures: client wired to mocked httpx + minimal registry."""

from __future__ import annotations

import pytest

from onerecord_mcp.config import BearerAuth, NodeConfig
from onerecord_mcp.onerecord.auth import build_registry
from onerecord_mcp.onerecord.client import OneRecordClient


@pytest.fixture
def node(monkeypatch) -> NodeConfig:
    monkeypatch.setenv("NEONE_BEARER", "dev-token")
    return NodeConfig(
        base_url="http://neone.test",
        auth=BearerAuth(token_env="NEONE_BEARER"),
    )


@pytest.fixture
def client(node: NodeConfig) -> OneRecordClient:
    reg = build_registry([node], cache=None)
    return OneRecordClient(
        registry=reg,
        nodes_by_host={"neone.test": node},
        known_creds=[],
    )
