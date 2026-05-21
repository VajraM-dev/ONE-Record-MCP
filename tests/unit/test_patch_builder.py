"""Table-driven coverage of the PATCH builder (PRD §8.2 keystone)."""

from __future__ import annotations

import pytest

from onerecord_mcp.onerecord.patch_builder import build_change


def test_scalar_int_update():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="grossWeight",
        old_value=20,
        new_value=25,
    )
    ops = body["operations"]
    assert len(ops) == 2
    assert ops[0]["operationType"] == "DELETE"
    assert ops[1]["operationType"] == "ADD"
    assert ops[1]["object"]["@value"] == "25"


def test_quantity_literal():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="grossWeight",
        old_value={"value": 20, "unit": "KGM"},
        new_value={"value": 25, "unit": "KGM"},
    )
    add_op = body["operations"][1]
    assert add_op["object"]["@type"].endswith("Value")


def test_delete_only_clears_field():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="goodsDescription",
        old_value="ROSES",
        new_value=None,
    )
    assert len(body["operations"]) == 1
    assert body["operations"][0]["operationType"] == "DELETE"


def test_add_only_sets_new_field():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="goodsDescription",
        old_value=None,
        new_value="ROSES",
    )
    assert len(body["operations"]) == 1
    assert body["operations"][0]["operationType"] == "ADD"


def test_uri_value_emits_id_node():
    body = build_change(
        object_uri="https://example.com/objects/a",
        field="linkedShipment",
        old_value=None,
        new_value="https://example.com/objects/b",
    )
    assert body["operations"][0]["object"]["@id"] == "https://example.com/objects/b"


def test_unsupported_type_raises():
    with pytest.raises(ValueError):
        build_change(
            object_uri="https://example.com/objects/a",
            field="bogus",
            old_value=None,
            new_value={1, 2},
        )
