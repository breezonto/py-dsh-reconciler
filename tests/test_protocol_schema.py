"""Protocol conformance tests against the official W3C v0.2 JSON schemas.

The schemas under ``tests/schemas/`` are the published W3C Reconciliation
Service API v0.2 schemas (from the ``reconciliation-api/specs`` repository).
These tests validate that the service's HTTP responses conform to them.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

SCHEMA_DIR = Path(__file__).parent / "schemas"


def _registry() -> Registry:
    resources = []
    for path in SCHEMA_DIR.glob("*.json"):
        contents = json.loads(path.read_text(encoding="utf-8"))
        resources.append(
            (contents["$id"], Resource.from_contents(contents, default_specification=DRAFT7))
        )
    return Registry().with_resources(resources)


def _validate(schema_name: str, instance) -> None:
    schema = json.loads((SCHEMA_DIR / schema_name).read_text(encoding="utf-8"))
    jsonschema.Draft7Validator(schema, registry=_registry()).validate(instance)


async def test_manifest_conforms(client):
    _validate("manifest.json", (await client.get("/reconcile/movies")).json())


async def test_federated_manifest_conforms(client):
    _validate("manifest.json", (await client.get("/reconcile/people")).json())


async def test_reconciliation_result_batch_conforms(client):
    r = await client.post("/reconcile/movies", json={"q1": {"query": "Inception", "limit": 3}})
    _validate("reconciliation-result-batch.json", r.json())


async def test_suggest_entities_conforms(client):
    r = await client.get("/reconcile/movies/suggest/entity", params={"prefix": "Incep"})
    _validate("suggest-entities-response.json", r.json())


async def test_suggest_properties_conforms(client):
    r = await client.get("/reconcile/movies/suggest/property", params={"prefix": "year"})
    _validate("suggest-properties-response.json", r.json())


async def test_suggest_types_conforms(client):
    r = await client.get("/reconcile/movies/suggest/type", params={"prefix": "Mov"})
    _validate("suggest-types-response.json", r.json())


async def test_data_extension_response_conforms(client):
    payload = json.dumps({"ids": ["tt1375666"], "properties": [{"id": "year"}, {"id": "genre"}]})
    r = await client.post("/reconcile/movies", data={"extend": payload})
    _validate("data-extension-response.json", r.json())
