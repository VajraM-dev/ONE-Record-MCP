"""Confused-deputy guard + per-strategy header generation."""

from __future__ import annotations

import pytest

from onerecord_mcp.config import BearerAuth, NodeConfig
from onerecord_mcp.onerecord.auth import (
    AuthError,
    BearerStrategy,
    PassthroughStrategy,
    UnknownNodeError,
    build_registry,
)


@pytest.mark.asyncio
async def test_bearer_header(monkeypatch):
    monkeypatch.setenv("TEST_BEARER", "secret-token")
    s = BearerStrategy(base_url="http://a.example", token_env="TEST_BEARER")
    headers = await s.headers_for({})
    assert headers == {"Authorization": "Bearer secret-token"}


@pytest.mark.asyncio
async def test_passthrough_requires_header():
    s = PassthroughStrategy(base_url="http://a.example", header_name="X-Upstream-Authorization")
    with pytest.raises(AuthError):
        await s.headers_for({})


@pytest.mark.asyncio
async def test_passthrough_forwards_header():
    s = PassthroughStrategy(base_url="http://a.example", header_name="X-Upstream-Authorization")
    headers = await s.headers_for({"X-Upstream-Authorization": "Bearer xyz"})
    assert headers["Authorization"] == "Bearer xyz"


@pytest.mark.asyncio
async def test_passthrough_case_insensitive():
    """Code review fix L5: lookup must be case-insensitive."""
    s = PassthroughStrategy(base_url="http://a.example", header_name="X-Upstream-Authorization")
    headers = await s.headers_for({"x-upstream-authorization": "Bearer abc"})
    assert headers["Authorization"] == "Bearer abc"


def test_registry_confused_deputy_refusal(monkeypatch):
    monkeypatch.setenv("TEST_BEARER", "secret-token")
    nodes = [
        NodeConfig(
            base_url="http://a.example",
            auth=BearerAuth(token_env="TEST_BEARER"),
        )
    ]
    reg = build_registry(nodes, cache=None)
    with pytest.raises(UnknownNodeError):
        reg.resolve_for_uri("http://b.example/logistics-objects/foo")


def test_registry_resolves_known_host(monkeypatch):
    monkeypatch.setenv("TEST_BEARER", "secret-token")
    nodes = [
        NodeConfig(
            base_url="http://a.example",
            auth=BearerAuth(token_env="TEST_BEARER"),
        )
    ]
    reg = build_registry(nodes, cache=None)
    strategy = reg.resolve_for_uri("http://a.example/logistics-objects/foo")
    assert strategy.base_url == "http://a.example"
