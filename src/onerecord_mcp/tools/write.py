"""Write tools — create + update real, subscribe/access/verify stubbed.

Phase 1 implements create_logistics_object and update_logistics_object.
The other write tools return a structured `not_implemented_phase_1` error.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from onerecord_mcp.onerecord.client import OneRecordClient
from onerecord_mcp.onerecord.ontology import Ontology
from onerecord_mcp.onerecord.patch_builder import build_change


class CreateInput(BaseModel):
    node_base_url: str
    type: str = Field(description="ONE Record object type, e.g. Piece, Shipment.")
    fields: dict[str, Any]


class UpdateInput(BaseModel):
    object_uri: str
    field: str
    from_value: Any = Field(alias="from")
    to_value: Any = Field(alias="to")
    model_config = {"populate_by_name": True}


class SubscribeInput(BaseModel):
    pass


class AccessRequestInput(BaseModel):
    pass


class VerificationInput(BaseModel):
    pass


CARGO_NS = "https://onerecord.iata.org/ns/cargo#"


async def create_logistics_object(
    input: CreateInput, client: OneRecordClient, ontology: Ontology
) -> dict:
    payload = {
        "@context": {"cargo": CARGO_NS},
        "@type": f"cargo:{input.type}",
        **{f"cargo:{k}": v for k, v in input.fields.items()},
    }
    await ontology.validate(payload)
    base = input.node_base_url.rstrip("/")
    return await client.post(f"{base}/logistics-objects", body=payload)


async def update_logistics_object(
    input: UpdateInput, client: OneRecordClient, ontology: Ontology
) -> dict:
    current = await client.get(input.object_uri)
    revision = current.get("_headers", {}).get("etag") or current.get("_headers", {}).get(
        "last-modified"
    )
    change_body = build_change(
        object_uri=input.object_uri,
        field=input.field,
        old_value=input.from_value,
        new_value=input.to_value,
    )
    # Best-effort pre-flight: build projected state and validate.
    # In Phase 1 we validate the change body shape; full projected-state
    # validation requires applying the patch locally and is deferred.
    await ontology.validate(change_body)
    return await client.patch(input.object_uri, change_body, if_match=revision)


async def subscribe_to_changes(input: SubscribeInput) -> dict:
    return {"error": "not_implemented_phase_1", "tool": "subscribe_to_changes"}


async def request_access(input: AccessRequestInput) -> dict:
    return {"error": "not_implemented_phase_1", "tool": "request_access"}


async def signal_issue(input: VerificationInput) -> dict:
    return {"error": "not_implemented_phase_1", "tool": "signal_issue"}
