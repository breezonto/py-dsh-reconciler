"""Unit tests for the core data model."""

from __future__ import annotations

from drecon.models import (
    Candidate,
    Entity,
    EntityRef,
    Feature,
    Manifest,
    Query,
    Type,
    serialize_property_value,
)


def test_candidate_to_w3c_drops_empty_fields():
    c = Candidate(id="x", name="X", score=0.9, match=True)
    data = c.to_w3c()
    assert data == {"id": "x", "name": "X", "score": 0.9, "match": True}
    assert "description" not in data
    assert "type" not in data
    assert "features" not in data


def test_candidate_to_w3c_full():
    c = Candidate(
        id="x",
        name="X",
        description="d",
        type=[Type(id="t", name="T")],
        score=0.9,
        features=[Feature(id="f", value=0.5)],
        match=True,
    )
    data = c.to_w3c()
    assert data["description"] == "d"
    assert data["type"] == [{"id": "t", "name": "T"}]
    assert data["features"] == [{"id": "f", "value": 0.5}]


def test_manifest_to_w3c_required_keys():
    m = Manifest(name="N", identifierSpace="http://ids/", schemaSpace="http://schema/")
    data = m.to_w3c()
    for key in ("versions", "name", "identifierSpace", "schemaSpace"):
        assert key in data
    assert data["versions"] == ["0.2"]
    assert "batchSize" not in data


def test_query_type_ids_normalization():
    assert Query(query="x").type_ids() == []
    assert Query(query="x", type="A").type_ids() == ["A"]
    assert Query(query="x", type=Type(id="A", name="a")).type_ids() == ["A"]
    assert Query(query="x", type=["A", Type(id="B", name="b")]).type_ids() == ["A", "B"]


def test_query_text_strips_whitespace():
    assert Query(query="  hi  ").query_text == "hi"
    assert Query().query_text == ""


def test_serialize_property_value():
    assert serialize_property_value("s") == {"str": "s"}
    assert serialize_property_value(True) == {"bool": True}
    assert serialize_property_value(5) == {"int": 5}
    assert serialize_property_value(1.5) == {"float": 1.5}
    assert serialize_property_value(EntityRef(id="e", name="E")) == {"id": "e", "name": "E"}


def test_entity_property_values():
    e = Entity(
        id="1",
        name="N",
        properties={"year": [2010], "tags": ["a", "b"], "ref": [EntityRef(id="r", name="R")]},
    )
    assert e.properties["year"] == [2010]
    assert e.properties["ref"][0].id == "r"
