"""W3C Reconciliation Service API v0.2 protocol compatibility tests.

These tests exercise the exact request/response shapes that OpenRefine and
other conforming clients use (form-urlencoded ``queries``, manifest fields,
suggest/preview/extend endpoints, CORS, batch limits).
"""

from __future__ import annotations

import json


async def test_manifest_shape(client):
    r = await client.get("/reconcile/movies")
    assert r.status_code == 200
    data = r.json()
    for key in ("versions", "name", "identifierSpace", "schemaSpace"):
        assert key in data, f"manifest missing {key}"
    assert "0.2" in data["versions"]
    assert data["defaultTypes"]


async def test_manifest_resolves_relative_service_urls(client):
    data = (await client.get("/reconcile/movies")).json()
    assert data["suggest"]["entity"]["service_url"].endswith("/reconcile/movies")
    assert data["preview"]["url"].endswith("/reconcile/movies/preview?id={{id}}")
    assert data["extend"]["propose_properties"]["service_url"].endswith("/reconcile/movies")


async def test_reconcile_form_urlencoded(client):
    payload = json.dumps({"q1": {"query": "Inception", "limit": 3}})
    r = await client.post("/reconcile/movies", data={"queries": payload})
    assert r.status_code == 200
    data = r.json()
    assert data["q1"]["result"][0]["id"] == "tt1375666"
    candidate = data["q1"]["result"][0]
    for key in ("id", "name", "score", "match"):
        assert key in candidate, f"candidate missing {key}"


async def test_reconcile_json_body(client):
    r = await client.post("/reconcile/movies", json={"q1": {"query": "The Godfather", "limit": 2}})
    assert r.status_code == 200
    assert r.json()["q1"]["result"][0]["id"] == "tt0068646"


async def test_reconcile_json_queries_wrapper(client):
    r = await client.post("/reconcile/movies", json={"queries": {"q1": {"query": "Inception"}}})
    assert r.status_code == 200
    assert r.json()["q1"]["result"][0]["id"] == "tt1375666"


async def test_reconcile_with_type_and_properties(client):
    payload = json.dumps(
        {
            "q1": {
                "query": "Inception",
                "type": "https://schema.org/Movie",
                "properties": [{"pid": "year", "v": 2010}],
                "limit": 1,
            }
        }
    )
    r = await client.post("/reconcile/movies", data={"queries": payload})
    assert r.status_code == 200
    top = r.json()["q1"]["result"][0]
    assert top["id"] == "tt1375666"
    assert top["match"] is True


async def test_suggest_entity(client):
    r = await client.get("/reconcile/movies/suggest/entity", params={"prefix": "Incep"})
    assert r.status_code == 200
    assert r.json()["result"][0]["name"] == "Inception"


async def test_suggest_property(client):
    r = await client.get("/reconcile/movies/suggest/property", params={"prefix": "year"})
    assert r.status_code == 200
    assert "year" in [p["name"] for p in r.json()["result"]]


async def test_suggest_type(client):
    r = await client.get("/reconcile/movies/suggest/type", params={"prefix": "Mov"})
    assert r.status_code == 200
    assert r.json()["result"][0]["name"] == "Movie"


async def test_preview(client):
    r = await client.get("/reconcile/movies/preview", params={"id": "tt1375666"})
    assert r.status_code == 200
    assert "Inception" in r.text


async def test_extend_propose(client):
    r = await client.post("/reconcile/movies/extend/propose", json={"ids": ["tt1375666"]})
    assert r.status_code == 200
    data = r.json()
    assert "properties" in data and "type" in data and "limit" in data
    assert "year" in [p["id"] for p in data["properties"]]


async def test_extend_form(client):
    payload = json.dumps({"ids": ["tt1375666"], "properties": [{"id": "year"}]})
    r = await client.post("/reconcile/movies", data={"extend": payload})
    assert r.status_code == 200
    data = r.json()
    assert data["meta"][0]["id"] == "year"
    assert data["rows"]["tt1375666"]["year"] == [{"int": 2010}]


async def test_federated_reconcile_over_w3c(client):
    payload = json.dumps({"q1": {"query": "Albert Einstein"}})
    r = await client.post("/reconcile/people", data={"queries": payload})
    assert r.status_code == 200
    assert r.json()["q1"]["result"][0]["id"] == "P1"


async def test_unknown_provider_404(client):
    assert (await client.get("/reconcile/nope")).status_code == 404


async def test_batch_too_large_413(client):
    batch = {f"q{i}": {"query": "Inception"} for i in range(51)}
    assert (await client.post("/reconcile/movies", json=batch)).status_code == 413


async def test_invalid_query_400(client):
    r = await client.post("/reconcile/movies", json={"q1": {"limit": "not-an-int"}})
    assert r.status_code in (400, 422)


async def test_cors_enabled(client):
    r = await client.get("/reconcile/movies", headers={"Origin": "http://localhost:3333"})
    assert r.headers.get("access-control-allow-origin") == "*"
