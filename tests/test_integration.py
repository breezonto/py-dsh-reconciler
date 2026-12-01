"""End-to-end integration tests simulating a representative agent workflow.

The workflow exercises both reconciliation mechanisms through the REST API:
discover providers → reconcile natively (movies) → lookup → extend, then
reconcile federated (people) and verify provenance.
"""

from __future__ import annotations


async def test_agent_workflow(client):
    # 1. Discover providers.
    providers = {p["id"]: p for p in (await client.get("/api/v1/providers")).json()}
    movie = providers["movies"]
    people = providers["people"]

    # 2. Reconcile a movie natively.
    reconciled = (
        await client.post(
            f"{movie['rest_base']}/reconcile",
            json={"query": "The Dark Knight", "limit": 3},
        )
    ).json()
    top = reconciled[0]
    assert top["candidate"]["id"] == "tt0468569"
    assert top["candidate"]["match"] is True
    assert top["provenance"]["mechanism"] == "native"

    # 3. Look up the matched entity and extend its data.
    entity = (await client.get(f"{movie['rest_base']}/lookup/tt0468569")).json()
    assert entity["name"] == "The Dark Knight"
    extended = (
        await client.post(
            f"{movie['rest_base']}/extend",
            json={"ids": ["tt0468569"], "properties": ["year", "director"]},
        )
    ).json()
    assert extended["rows"]["tt0468569"]["year"] == [{"int": 2008}]
    assert extended["rows"]["tt0468569"]["director"] == [{"str": "Christopher Nolan"}]

    # 4. Reconcile a person through the federated provider.
    federated = (
        await client.post(
            f"{people['rest_base']}/reconcile", json={"query": "Marie Curie"}
        )
    ).json()
    assert federated[0]["candidate"]["id"] == "P2"
    assert federated[0]["provenance"]["mechanism"] == "federated"


async def test_w3c_and_rest_agree(client):
    """The W3C candidate and the REST match must describe the same entity."""
    w3c = (await client.post("/reconcile/movies", data={"queries": '{"q1": {"query": "Inception"}}'})).json()
    rest = (await client.post("/api/v1/providers/movies/reconcile", json={"query": "Inception"})).json()
    assert w3c["q1"]["result"][0]["id"] == rest[0]["candidate"]["id"]
    assert w3c["q1"]["result"][0]["score"] == rest[0]["candidate"]["score"]
