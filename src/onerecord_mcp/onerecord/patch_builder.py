"""High-level intent → IATA ONE Record Change Request body.

Intent example:
    {"object_uri": "https://.../obj-1",
     "field": "goodsDescription",
     "from": "Roses",
     "to":   "Tulips",
     "revision": 1}

Produces an `api:Change` body with `api:hasOperation` entries: DELETE the
old triple, ADD the new one, plus `api:hasRevision` (required by NE:ONE).
Operation shape per IATA spec: `api:op {@id: api:ADD|api:DELETE}`,
`api:s` (plain URI string), `api:p` (plain predicate IRI string), `api:o`
(list of `api:OperationObject` with `api:hasValue` + `api:hasDatatype`).
"""

from __future__ import annotations

from typing import Any

import uuid_utils as uuid

CARGO_NS = "https://onerecord.iata.org/ns/cargo#"
API_NS = "https://onerecord.iata.org/ns/api#"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"


def build_change(
    *,
    object_uri: str,
    field: str,
    old_value: Any,
    new_value: Any,
    revision: int = 1,
    requestor_uri: str | None = None,
) -> dict:
    """Return an api:Change body for a single-field update."""
    change_id = f"change-{uuid.uuid7()}"
    operations: list[dict] = []
    if old_value is not None:
        operations.append(_operation("DELETE", object_uri, field, old_value))
    if new_value is not None:
        operations.append(_operation("ADD", object_uri, field, new_value))

    body = {
        "@context": {"api": API_NS, "cargo": CARGO_NS, "xsd": XSD_NS},
        "@type": "api:Change",
        "@id": f"{object_uri}#{change_id}",
        "api:hasLogisticsObject": {"@id": object_uri},
        "api:hasDescription": f"Change {field}",
        "api:hasOperation": operations,
        "api:hasRevision": {
            "@type": f"{XSD_NS}positiveInteger",
            "@value": str(revision),
        },
    }
    if requestor_uri:
        body["api:hasRequestor"] = {"@id": requestor_uri}
    return body


def _operation(op_type: str, subject_uri: str, field: str, value: Any) -> dict:
    return {
        "@type": "api:Operation",
        "api:op": {"@id": f"api:{op_type}"},
        "api:s": subject_uri,
        "api:p": f"{CARGO_NS}{field}",
        "api:o": [_operation_object(value)],
    }


def _operation_object(value: Any) -> dict:
    if isinstance(value, dict):
        if "value" in value and "unit" in value:
            return {
                "@type": "api:OperationObject",
                "api:hasValue": str(value["value"]),
                "api:hasDatatype": f"{XSD_NS}decimal",
                "api:hasUnit": value["unit"],
            }
        return {"@type": "api:OperationObject", **value}
    if isinstance(value, bool):
        return {
            "@type": "api:OperationObject",
            "api:hasValue": "true" if value else "false",
            "api:hasDatatype": f"{XSD_NS}boolean",
        }
    if isinstance(value, int):
        return {
            "@type": "api:OperationObject",
            "api:hasValue": str(value),
            "api:hasDatatype": f"{XSD_NS}integer",
        }
    if isinstance(value, float):
        return {
            "@type": "api:OperationObject",
            "api:hasValue": str(value),
            "api:hasDatatype": f"{XSD_NS}decimal",
        }
    if isinstance(value, str):
        return {
            "@type": "api:OperationObject",
            "api:hasValue": value,
            "api:hasDatatype": f"{XSD_NS}string",
        }
    raise ValueError(f"unsupported value type for PATCH operation: {type(value).__name__}")
