"""Tests for the agent-friendly extended REST API."""

from __future__ import annotations


async def test_discover_providers(client):
    r = await client.get("/api/v1/providers")
    assert r.status_code == 200
    providers = {p["id"]: p for p in r.json()}
    assert providers["movies"]["mechanism"] == "native"
    assert providers["people"]["mechanism"] == "federated"


async def test_provider_detail(client):
    data = (await client.get("/api/v1/providers/movies")).json()
    assert data["mechanism"] == "native"
    assert "manifest" in data
    assert "types" in data and "properties" in data


async def test_schema(client):
    data = (await client.get("/api/v1/providers/movies/schema")).json()
    assert [t["id"] for t in data["types"]] == ["https://schema.org/Movie"]
    assert "year" in [p["id"] for p in data["properties"]]


async def test_types_and_properties(client):
    types = (await client.get("/api/v1/providers/movies/types")).json()
    assert types[0]["name"] == "Movie"
    properties = (await client.get("/api/v1/providers/movies/properties")).json()
    assert "rating" in [p["id"] for p in properties]


async def test_search(client):
    data = (await client.get("/api/v1/providers/movies/search", params={"query": "Incep"})).json()
    assert data[0]["name"] == "Inception"


async def test_lookup(client):
    data = (await client.get("/api/v1/providers/movies/lookup/tt1375666")).json()
    assert data["name"] == "Inception"
    assert data["source_uri"] == "https://www.imdb.com/title/tt1375666"
    assert (await client.get("/api/v1/providers/movies/lookup/nope")).status_code == 404


async def test_reconcile_single_returns_rich_matches(client):
    data = (await client.post(
        "/api/v1/providers/movies/reconcile", json={"query": "Inception", "limit": 3}
    )).json()
    top = data[0]
    assert top["candidate"]["id"] == "tt1375666"
    assert top["candidate"]["match"] is True
    assert top["provenance"]["mechanism"] == "native"
    assert top["source_uri"] == "https://www.imdb.com/title/tt1375666"
    assert top["entity"]["name"] == "Inception"


async def test_reconcile_batch(client):
    data = (await client.post(
        "/api/v1/providers/movies/reconcile/batch",
        json={"queries": {"a": {"query": "Inception"}, "b": {"query": "The Godfather"}}},
    )).json()
    assert data["a"]["result"][0]["candidate"]["id"] == "tt1375666"
    assert data["b"]["result"][0]["candidate"]["id"] == "tt0068646"


async def test_extend(client):
    data = (await client.post(
        "/api/v1/providers/movies/extend",
        json={"ids": ["tt1375666"], "properties": ["year", "genre"]},
    )).json()
    assert data["rows"]["tt1375666"]["year"] == [{"int": 2010}]
    assert {"str": "Action"} in data["rows"]["tt1375666"]["genre"]


async def test_openapi_documentation(client):
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    paths = r.json()["paths"]
    assert "/api/v1/providers/{provider_id}/reconcile" in paths
    assert "/api/v1/providers/{provider_id}/reconcile/batch" in paths
    assert "/api/v1/providers/{provider_id}/lookup/{entity_id}" in paths


async def test_root_index(client):
    data = (await client.get("/")).json()
    assert data["service"] == "Reconciliation Service"
    assert {p["id"] for p in data["providers"]} == {"movies", "people"}
