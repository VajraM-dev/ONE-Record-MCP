"""High-level intent → W3C Linked Data PATCH Change/Operation body.

Intent example:
    {"object_uri": "https://.../obj-1",
     "field": "grossWeight",
     "from": {"value": 20, "unit": "KGM"},
     "to":   {"value": 25, "unit": "KGM"}}

Produces a Change object with two Operations: DELETE the old triple(s),
ADD the new one(s). Datatype IRIs, blank-node management, and revision
tracking are all the caller's responsibility on the upstream side; this
module only generates the body.
"""

from __future__ import annotations

from typing import Any

import pendulum

CARGO_NS = "https://onerecord.iata.org/ns/cargo#"
API_NS = "https://onerecord.iata.org/ns/api#"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"


def build_change(
    *,
    object_uri: str,
    field: str,
    old_value: Any,
    new_value: Any,
    requestor_uri: str | None = None,
) -> dict:
    """Return a Change object body for a single-field update."""
    change_id = f"change-{pendulum.now('UTC').int_timestamp}"
    operations: list[dict] = []
    if old_value is not None:
        operations.append(_operation("DELETE", object_uri, field, old_value))
    if new_value is not None:
        operations.append(_operation("ADD", object_uri, field, new_value))

    body = {
        "@context": {"@vocab": API_NS, "cargo": CARGO_NS, "xsd": XSD_NS},
        "@type": "Change",
        "@id": f"{object_uri}#{change_id}",
        "operations": operations,
    }
    if requestor_uri:
        body["requestor"] = {"@id": requestor_uri}
    return body


def _operation(op_type: str, subject_uri: str, field: str, value: Any) -> dict:
    return {
        "@type": "Operation",
        "operationType": op_type,
        "subject": {"@id": subject_uri},
        "predicate": {"@id": f"{CARGO_NS}{field}"},
        "object": _to_object(value),
    }


def _to_object(value: Any) -> dict:
    if isinstance(value, dict):
        # Quantity literal { "value": ..., "unit": ... } -> blank node.
        if "value" in value and "unit" in value:
            return {
                "@type": f"{CARGO_NS}Value",
                f"{CARGO_NS}numericalValue": {
                    "@value": str(value["value"]),
                    "@type": f"{XSD_NS}decimal",
                },
                f"{CARGO_NS}unit": {"@value": value["unit"]},
            }
        # Already-shaped JSON-LD literal.
        return value
    if isinstance(value, bool):
        return {"@value": "true" if value else "false", "@type": f"{XSD_NS}boolean"}
    if isinstance(value, int):
        return {"@value": str(value), "@type": f"{XSD_NS}integer"}
    if isinstance(value, float):
        return {"@value": str(value), "@type": f"{XSD_NS}decimal"}
    if isinstance(value, str):
        if value.startswith(("http://", "https://")):
            return {"@id": value}
        return {"@value": value, "@type": f"{XSD_NS}string"}
    raise ValueError(f"unsupported value type for PATCH operation: {type(value).__name__}")
