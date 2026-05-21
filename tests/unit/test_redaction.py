"""Redaction layer — credentials must never appear in responses."""

from __future__ import annotations

import pytest

from onerecord_mcp.onerecord.auth import AuthRegistry, BearerStrategy
from onerecord_mcp.onerecord.client import OneRecordClient, RedactionFailure


def _client_with(creds: list[str]) -> OneRecordClient:
    reg = AuthRegistry()
    reg.add(BearerStrategy(base_url="http://a.example", token_env="DUMMY"))
    return OneRecordClient(registry=reg, nodes_by_host={"a.example": None}, known_creds=creds)


def test_redaction_drops_response_when_cred_present():
    c = _client_with(["super-secret-token"])
    payload = {"body": {"description": "all good super-secret-token here"}}
    with pytest.raises(RedactionFailure):
        c._redact(payload)


def test_redaction_strips_sensitive_headers():
    c = _client_with([])
    payload = {"_headers": {"Authorization": "Bearer x", "ETag": "v1"}, "body": {}}
    out = c._redact(payload)
    assert "Authorization" not in out["_headers"]
    assert out["_headers"]["ETag"] == "v1"
