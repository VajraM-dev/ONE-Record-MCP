# Phase 2 Backlog

Items deferred from Phase 1. Tagged at `phase-1-complete`.

## Async Change Request workflow

**Source:** Manual Claude Code MCP testing (`smoke-reports/manual_claude_mcp_conf_test.md`, scenario 4) confirmed NE:ONE handles `PATCH /logistics-objects/<id>` asynchronously. NE:ONE creates an `api:ChangeRequest` (an `ActionRequest` subclass) at `/action-requests/<uuid>` with `status=REQUEST_PENDING`. The target object's revision is **not** advanced until the change request is validated.

**Phase 1 behaviour:** `tool_update_logistics_object` returns `ok=true` on the 201 Created (ChangeRequest exists). Caller has no way to verify the change actually applied.

**Phase 2 work:**

1. **New tool — `tool_accept_change_request`** (or `tool_validate_change_request`).
   - Input: `change_request_uri: str` (the `/action-requests/<uuid>` URI from the previous PATCH response).
   - Action: `PATCH <uri>?status=REQUEST_ACCEPTED` (per IATA-Cargo Postman collection's "Validate Change Request" call).
   - Wraps through the same auth registry + redaction + error envelope.
   - Mirror tool: `tool_reject_change_request` (`?status=REQUEST_REJECTED`).

2. **Extend `tool_update_logistics_object`** with an optional `wait_for_apply: bool = false` flag.
   - When set, after creating the ChangeRequest, poll the target object's revision header until it advances past the pre-PATCH value (or timeout). Surface as `applied: true | false` in the response envelope.
   - Honour an `apply_timeout_seconds: float = 5.0` ceiling.

3. **Surface ChangeRequest URI in current response.**
   - `tool_update_logistics_object` already returns `_headers.location` on success — document this in `docs/mcp-quickstart.md` and the tool description so LLM callers know to chain `tool_accept_change_request` against it.

4. **Investigate `AUTO_ACCEPT_ACTION_REQUESTS=true`.**
   - NE:ONE's compose env claims auto-accept, but manual test still observed `REQUEST_PENDING`. Either (a) auto-accept fires on a delayed worker (needs polling), (b) the flag is misnamed, or (c) something else gates it (notification webhook?). Confirm before Phase 2 spec is locked.

5. **Update smoke driver** scenario 7 to chain create → accept → re-read and assert revision advanced. The plan-text version of scenario 7 (apply within one tool call) was an oversimplification.

## Other deferred items already noted in plan §13

- Full SHACL shapes covering Shipment/Piece/Booking/Waybill required-field constraints (current `ontology/iata-shapes.ttl` is minimal).
- Real `tool_subscribe_to_changes` against NE:ONE's webhook/notification mechanism.
- Real `tool_request_access` for cross-node logistic-object access requests.
- Real `tool_signal_issue` for the verification workflow.
- `basic` + `mtls` auth strategies validated against a real backend (NE:ONE first-steps stack only does OAuth2 Bearer).
- Audit chain sink (Phase 2 swaps the structlog stderr factory for a tamper-evident log per the spec §14).
- Deployment-specific `tool_search_shipment` — current implementation 400s against NE:ONE; design needs per-deployment query plug.
