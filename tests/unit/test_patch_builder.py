"""Table-driven coverage of the PATCH builder (PRD §8.2 keystone).

Body shape: IATA ONE Record 2.2.0 api:Change with api:hasOperation array.
Each operation: api:op {@id: api:ADD|api:DELETE}, api:s, api:p, api:o (list).
"""

from __future__ import annotations

import pytest

from onerecord_mcp.onerecord.patch_builder import build_change


def test_scalar_int_update():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="grossWeight",
        old_value=20,
        new_value=25,
        revision=3,
    )
    ops = body["api:hasOperation"]
    assert len(ops) == 2
    assert ops[0]["api:op"]["@id"] == "api:DELETE"
    assert ops[1]["api:op"]["@id"] == "api:ADD"
    assert ops[1]["api:o"][0]["api:hasValue"] == "25"
    assert body["api:hasRevision"]["@value"] == "3"


def test_quantity_literal():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="grossWeight",
        old_value={"value": 20, "unit": "KGM"},
        new_value={"value": 25, "unit": "KGM"},
    )
    add_op = body["api:hasOperation"][1]
    obj = add_op["api:o"][0]
    assert obj["api:hasValue"] == "25"
    assert obj["api:hasUnit"] == "KGM"


def test_delete_only_clears_field():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="goodsDescription",
        old_value="ROSES",
        new_value=None,
    )
    ops = body["api:hasOperation"]
    assert len(ops) == 1
    assert ops[0]["api:op"]["@id"] == "api:DELETE"


def test_add_only_sets_new_field():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="goodsDescription",
        old_value=None,
        new_value="ROSES",
    )
    ops = body["api:hasOperation"]
    assert len(ops) == 1
    assert ops[0]["api:op"]["@id"] == "api:ADD"
    assert ops[0]["api:o"][0]["api:hasValue"] == "ROSES"


def test_uri_value_is_literal_string():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="linkedShipment",
        old_value=None,
        new_value="https://example.com/objects/b",
    )
    obj = body["api:hasOperation"][0]["api:o"][0]
    assert obj["api:hasValue"] == "https://example.com/objects/b"


def test_unsupported_type_raises():
    with pytest.raises(ValueError):
        build_change(
            object_uri="https://example.com/objects/a",
            field="bogus",
            old_value=None,
            new_value={1, 2},
        )


def test_change_envelope_has_logistics_object_and_description():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="goodsDescription",
        old_value=None,
        new_value="ROSES",
    )
    assert body["@type"] == "api:Change"
    assert body["api:hasLogisticsObject"]["@id"] == "https://example.com/objects/a"
    assert "goodsDescription" in body["api:hasDescription"]
