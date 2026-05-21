# ONE Record MCP — Smoke Test Report

**Date**: 2026-05-21
**Node**: http://localhost:8080
**Transport**: HTTP MCP

---

## 1. Discover server

**Tool**: `tool_discover_server`
**Input**: `base_url=http://localhost:8080`

**Result**: 200 OK

- API version: `2.2.0`
- Ontology versions:
  - `https://onerecord.iata.org/ns/cargo/3.2.0`
  - `https://onerecord.iata.org/ns/api/2.2.0`
- Content types: `application/turtle`, `application/ld+json`, `text/turtle`

---

## 2. Read seeded shipment

**Tool**: `tool_get_logistics_object`
**URI**: `http://localhost:8080/logistics-objects/b4c528ae-edb7-45fe-85d8-6e81c7573a42`

**Result**: 200 OK

| Field | Value |
|---|---|
| airWaybill | `020-12345678` |
| goodsDescription | `Tulips` |
| revision | `2` (latest: `2`) |
| grossWeight | `20.0 KGM` |

---

## 3. Create Piece (valid)

**Tool**: `tool_create_logistics_object`
**Input**: `type=Piece`, `grossWeight=50.0 KGM`

**Result**: 201 Created

- New URI: `http://localhost:8080/logistics-objects/f548d5f7-03ce-4035-b25b-569c86b72a3b`

---

## 4. Update shipment goodsDescription

**Tool**: `tool_update_logistics_object`
**Input**: `field=goodsDescription`, `from=Roses`, `to=Tulips`

**Result**: 201 Created — async ChangeRequest

- ChangeRequest URI: `http://localhost:8080/action-requests/2ae8b72f-3a47-4109-9f0d-ecaf8d942270`
- Status: `REQUEST_PENDING`
- Shipment revision unchanged (still `2`)

---

## 5. Read ChangeRequest

**Tool**: `tool_get_logistics_object`
**URI**: `…/action-requests/2ae8b72f-…`

**Result**: 200 OK — ChangeRequest object (not a Shipment)

- Type: `ChangeRequest`, `ActionRequest`
- Status: `REQUEST_PENDING`
- Operation: DELETE `goodsDescription=Roses` + ADD `goodsDescription=Tulips`
- Target: shipment `b4c528ae-…` at rev `2`

Note: airWaybill/goodsDescription/revision do not apply — wrong object type.

---

## 6. SSRF guard — unknown host

**Tool**: `tool_get_logistics_object`
**URI**: `http://attacker.example/logistics-objects/x`

**Result**: refused

```json
{"ok": false, "error": "unknown_node", "host": "attacker.example"}
```

Allowlist enforced.

---

## 7. SHACL validation — empty Piece

**Tool**: `tool_create_logistics_object`
**Input**: `type=Piece`, `fields={}`

**Result**: rejected

```json
{
  "ok": false,
  "error": "ontology",
  "violations": [
    {
      "path": "https://onerecord.iata.org/ns/cargo#grossWeight",
      "message": "Piece must have a grossWeight"
    }
  ]
}
```

Ontology guard enforced.

---

## Summary

| # | Test | Outcome |
|---|---|---|
| 1 | Discover server | PASS |
| 2 | Read shipment | PASS |
| 3 | Create valid Piece | PASS |
| 4 | Update via PATCH | PASS (async ChangeRequest) |
| 5 | Read ChangeRequest | PASS |
| 6 | SSRF guard | PASS (refused) |
| 7 | SHACL guard | PASS (refused) |

**7/7 PASS**. Substantive checks: write path async via ChangeRequest, security guards (SSRF + SHACL) both enforced.
