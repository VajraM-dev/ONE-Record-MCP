"""Read tools — 6 in total per PRD §8.1."""

from __future__ import annotations

from pydantic import BaseModel, Field

from onerecord_mcp.onerecord.client import OneRecordClient


class GetObjectInput(BaseModel):
    uri: str = Field(description="Full URI of the logistics object.")
    embedded: bool = Field(default=False, description="Include embedded sub-objects.")
    at: str | None = Field(default=None, description="ISO-8601 timestamp for historical view.")


class AuditTrailInput(BaseModel):
    uri: str
    status: str | None = None
    updated_from: str | None = None
    updated_to: str | None = None


class EventsInput(BaseModel):
    uri: str


class HeadInput(BaseModel):
    uri: str


class SearchInput(BaseModel):
    business_identifier: str = Field(description="AWB or business identifier.")
    node_base_url: str | None = Field(default=None, description="Optional node hint.")


class DiscoverInput(BaseModel):
    base_url: str


async def discover_server(input: DiscoverInput, client: OneRecordClient) -> dict:
    return await client.get(input.base_url.rstrip("/") + "/")


async def get_logistics_object(input: GetObjectInput, client: OneRecordClient) -> dict:
    uri = input.uri
    params = []
    if input.embedded:
        params.append("embedded=true")
    if input.at:
        params.append(f"at={input.at}")
    if params:
        uri = f"{uri}?{'&'.join(params)}"
    return await client.get(uri)


async def get_audit_trail(input: AuditTrailInput, client: OneRecordClient) -> dict:
    uri = input.uri.rstrip("/") + "/audit-trail"
    params = []
    if input.status:
        params.append(f"status={input.status}")
    if input.updated_from:
        params.append(f"updated-from={input.updated_from}")
    if input.updated_to:
        params.append(f"updated-to={input.updated_to}")
    if params:
        uri = f"{uri}?{'&'.join(params)}"
    return await client.get(uri)


async def get_logistics_events(input: EventsInput, client: OneRecordClient) -> dict:
    return await client.get(input.uri.rstrip("/") + "/logistics-events")


async def check_object_metadata(input: HeadInput, client: OneRecordClient) -> dict:
    return await client.head(input.uri)


async def search_shipment(input: SearchInput, client: OneRecordClient) -> dict:
    # NE:ONE-specific search path. Real composite queries are deployment-specific;
    # default convention: POST /logistics-objects/search with a business-id filter.
    if not input.node_base_url:
        raise ValueError("search_shipment requires node_base_url in Phase 1")
    base = input.node_base_url.rstrip("/")
    return await client.post(
        f"{base}/logistics-objects/search",
        body={"businessIdentifier": input.business_identifier},
    )
