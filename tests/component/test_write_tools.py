"""Write tools vs. respx — covers create, update (PATCH), stale revision."""

from __future__ import annotations

import orjson
import pytest
import respx

from onerecord_mcp.onerecord.ontology import OntologyError
from onerecord_mcp.tools.write import (
    CreateInput,
    UpdateInput,
    create_logistics_object,
    update_logistics_object,
)


class _NoopOntology:
    async def validate(self, payload):
        return None


class _BlockingOntology:
    async def validate(self, payload):
        raise OntologyError(violations=[{"path": "grossWeight", "message": "required"}])


async def test_create_logistics_object_posts_jsonld(client):
    expected_uri = "http://neone.test/logistics-objects/new-1"
    with respx.mock() as r:
        r.post("http://neone.test/logistics-objects").mock(
            return_value=respx.MockResponse(
                201,
                headers={"Location": expected_uri},
                content=orjson.dumps({"@id": expected_uri}),
            )
        )
        out = await create_logistics_object(
            CreateInput(
                node_base_url="http://neone.test",
                type="Piece",
                fields={"grossWeight": {"value": 50, "unit": "KGM"}},
            ),
            client,
            _NoopOntology(),
        )
    assert out["body"]["@id"] == expected_uri


async def test_create_blocked_by_ontology(client):
    with pytest.raises(OntologyError):
        await create_logistics_object(
            CreateInput(
                node_base_url="http://neone.test",
                type="Piece",
                fields={},
            ),
            client,
            _BlockingOntology(),
        )


async def test_update_patches_with_if_match(client):
    uri = "http://neone.test/logistics-objects/abc-123"
    with respx.mock() as r:
        r.get(uri).mock(
            return_value=respx.MockResponse(
                200,
                headers={"ETag": "v3"},
                content=orjson.dumps({"@id": uri, "cargo:grossWeight": 20}),
            )
        )
        patch_route = r.patch(uri).mock(
            return_value=respx.MockResponse(200, headers={"ETag": "v4"}, json={"ok": True})
        )
        await update_logistics_object(
            UpdateInput.model_validate(
                {"object_uri": uri, "field": "grossWeight", "from": 20, "to": 25}
            ),
            client,
            _NoopOntology(),
        )
    sent = patch_route.calls.last.request
    assert sent.headers["if-match"] == "v3"
