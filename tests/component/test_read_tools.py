"""Read tools vs. respx-mocked NE:ONE responses."""

from __future__ import annotations

import orjson
import respx

from onerecord_mcp.tools.read import (
    AuditTrailInput,
    DiscoverInput,
    GetObjectInput,
    HeadInput,
    check_object_metadata,
    discover_server,
    get_audit_trail,
    get_logistics_object,
)

SHIPMENT = {
    "@context": {"cargo": "https://onerecord.iata.org/ns/cargo#"},
    "@type": "cargo:Shipment",
    "cargo:airWaybill": "020-12345678",
    "cargo:grossWeight": 20,
}


async def test_discover_server(client):
    with respx.mock() as r:
        r.get("http://neone.test/").mock(
            return_value=respx.MockResponse(200, json={"version": "2.2.0"})
        )
        out = await discover_server(DiscoverInput(base_url="http://neone.test"), client)
    assert out["body"]["version"] == "2.2.0"


async def test_get_logistics_object(client):
    uri = "http://neone.test/logistics-objects/abc-123"
    with respx.mock() as r:
        r.get(uri).mock(return_value=respx.MockResponse(200, content=orjson.dumps(SHIPMENT)))
        out = await get_logistics_object(GetObjectInput(uri=uri), client)
    assert out["body"]["cargo:airWaybill"] == "020-12345678"


async def test_get_audit_trail(client):
    uri = "http://neone.test/logistics-objects/abc-123"
    with respx.mock() as r:
        r.get(f"{uri}/audit-trail").mock(return_value=respx.MockResponse(200, json={"entries": []}))
        out = await get_audit_trail(AuditTrailInput(uri=uri), client)
    assert "entries" in out["body"]


async def test_head_metadata(client):
    uri = "http://neone.test/logistics-objects/abc-123"
    with respx.mock() as r:
        r.head(uri).mock(return_value=respx.MockResponse(200, headers={"ETag": "v3"}))
        out = await check_object_metadata(HeadInput(uri=uri), client)
    assert out["_headers"]["etag"] == "v3"
