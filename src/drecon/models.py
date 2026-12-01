"""Core data model shared by all reconciliation mechanisms.

The data model mirrors the concepts of the W3C Reconciliation Service API
v0.2 (entities, types, properties, candidates, manifest) while adding a few
extra fields used by the richer, agent-facing REST API (provenance, matched
fields, canonical URIs).

Every provider — federated or native — translates its own source of truth
into these models, so the API layer is completely provider-agnostic.
"""

from __future__ import annotations

from typing import Any, Literal, Union

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Schema primitives
# ---------------------------------------------------------------------------
class Type(BaseModel):
    """A category of entities (W3C ``type``)."""

    id: str
    name: str
    broader: list["Type"] | None = None


class Property(BaseModel):
    """A type of attribute that entities can have (W3C ``property``)."""

    id: str
    name: str


class EntityRef(BaseModel):
    """A reference to another entity, used as a property value."""

    id: str
    name: str


# A property value is a scalar or a reference to another entity.
Scalar = Union[str, bool, int, float]
PropertyValue = Union[str, bool, int, float, EntityRef]


def serialize_property_value(value: Any) -> dict[str, Any]:
    """Serialize a property value into the W3C data-extension cell format.

    Strings become ``{"str": ...}``, booleans ``{"bool": ...}``, integers
    ``{"int": ...}``, floats ``{"float": ...}`` and entity references
    ``{"id": ..., "name": ...}``.
    """
    if isinstance(value, EntityRef):
        return {"id": value.id, "name": value.name}
    if isinstance(value, bool):
        return {"bool": value}
    if isinstance(value, int):
        return {"int": value}
    if isinstance(value, float):
        return {"float": value}
    return {"str": str(value)}


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------
class Entity(BaseModel):
    """A record exposed by a provider.

    ``properties`` maps a property id to a list of property values.
    ``source`` records the provider/data-source id and ``source_uri`` the
    canonical URI derived from the provider's identifier space.
    """

    id: str
    name: str
    description: str | None = None
    type: list[Type] = Field(default_factory=list)
    properties: dict[str, list[PropertyValue]] = Field(default_factory=dict)
    source: str | None = None
    source_uri: str | None = None


# ---------------------------------------------------------------------------
# Reconciliation results
# ---------------------------------------------------------------------------
class Feature(BaseModel):
    """A matching feature contributing to a candidate's score."""

    id: str
    value: Union[bool, int, float]


class Candidate(BaseModel):
    """A W3C reconciliation candidate (the protocol-facing result shape)."""

    id: str
    name: str
    description: str | None = None
    type: list[Type] = Field(default_factory=list)
    score: float
    features: list[Feature] = Field(default_factory=list)
    match: bool = False

    def to_w3c(self) -> dict[str, Any]:
        """Serialise to the exact W3C candidate JSON shape."""
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "score": self.score,
            "match": self.match,
        }
        if self.description is not None:
            data["description"] = self.description
        if self.type:
            data["type"] = [t.model_dump(exclude_none=True) for t in self.type]
        if self.features:
            data["features"] = [f.model_dump() for f in self.features]
        return data


class Match(BaseModel):
    """A rich internal match result.

    ``candidate`` holds the protocol-facing candidate; the remaining fields
    carry evidence and provenance surfaced by the extended REST API.
    """

    candidate: Candidate
    entity: Entity | None = None
    matched_fields: dict[str, Any] = Field(default_factory=dict)
    source: str | None = None
    source_uri: str | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------
class PropertyConstraint(BaseModel):
    """A constraint on a property within a reconciliation query."""

    pid: str
    v: Any = None


class Query(BaseModel):
    """A reconciliation query (normalised internal form).

    The W3C ``type`` field is accepted as a string, a type object, or a list
    of either. ``type_ids()`` normalises it to a list of type ids.
    """

    query: str | None = None
    type: str | Type | list[str | Type] | None = None
    limit: int | None = None
    properties: list[PropertyConstraint] = Field(default_factory=list)
    type_strict: Literal["should", "all", "any"] | None = None

    def type_ids(self) -> list[str]:
        """Return the requested type ids as a list of strings."""
        if self.type is None:
            return []
        if isinstance(self.type, Type):
            return [self.type.id]
        if isinstance(self.type, str):
            return [self.type]
        out: list[str] = []
        for item in self.type:
            out.append(item.id if isinstance(item, Type) else item)
        return out

    @property
    def query_text(self) -> str:
        return (self.query or "").strip()


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------
class Manifest(BaseModel):
    """W3C service manifest.

    Field names intentionally follow the W3C casing (``identifierSpace``,
    ``schemaSpace``, ``defaultTypes``, ``serviceVersion``, ``batchSize`` and
    the snake_cased ``feature_view``).
    """

    versions: list[str] = Field(default_factory=lambda: ["0.2"])
    name: str
    identifierSpace: str
    schemaSpace: str
    defaultTypes: list[Type] = Field(default_factory=list)
    documentation: str | None = None
    logo: str | None = None
    serviceVersion: str | None = None
    view: dict[str, str] | None = None
    feature_view: dict[str, str] | None = None
    preview: dict[str, Any] | None = None
    suggest: dict[str, Any] | None = None
    extend: dict[str, Any] | None = None
    batchSize: int | None = None
    authentication: dict[str, Any] | None = None

    def to_w3c(self) -> dict[str, Any]:
        """Serialise to the W3C manifest JSON shape, dropping empty fields."""
        data: dict[str, Any] = {
            "versions": self.versions,
            "name": self.name,
            "identifierSpace": self.identifierSpace,
            "schemaSpace": self.schemaSpace,
        }
        if self.defaultTypes:
            data["defaultTypes"] = [t.model_dump(exclude_none=True) for t in self.defaultTypes]
        for key in (
            "documentation",
            "logo",
            "serviceVersion",
            "view",
            "feature_view",
            "preview",
            "suggest",
            "extend",
            "batchSize",
            "authentication",
        ):
            value = getattr(self, key)
            if value is not None:
                data[key] = value
        return data
