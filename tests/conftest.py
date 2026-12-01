"""Shared test fixtures.

Tests are hermetic: the native provider uses a tiny in-memory CSV fixture and
the federated provider uses ``httpx.MockTransport`` so no network access or
API keys are required.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs

import httpx
import pytest

SAMPLE_MOVIES = """id,title,year,directors,genres,rating
tt1375666,Inception,2010,Christopher Nolan,Action;Sci-Fi,8.8
tt0111161,The Shawshank Redemption,1994,Frank Darabont,Drama,9.3
tt0068646,The Godfather,1972,Francis Ford Coppola,Crime;Drama,9.2
tt0468569,The Dark Knight,2008,Christopher Nolan,Action;Crime;Drama,9.0
tt0080684,Star Wars: Episode V - The Empire Strikes Back,1980,Irvin Kershner,Action;Adventure;Fantasy,8.7
tt0167260,The Lord of the Rings: The Return of the King,2003,Peter Jackson,Adventure;Fantasy,9.0
"""

REMOTE_MANIFEST = {
    "versions": ["0.2"],
    "name": "People DB",
    "identifierSpace": "https://people.example/id/",
    "schemaSpace": "https://schema.org/Person",
    "defaultTypes": [{"id": "Person", "name": "Person"}],
    "batchSize": 10,
}

REMOTE_PEOPLE = [
    {"id": "P1", "name": "Albert Einstein", "score": 100, "match": True},
    {"id": "P2", "name": "Marie Curie", "score": 100, "match": True},
]


def federated_handler(request: httpx.Request) -> httpx.Response:
    """A minimal in-memory W3C reconciliation service."""
    path = request.url.path
    if request.method == "GET" and path == "/reconcile":
        return httpx.Response(200, json=REMOTE_MANIFEST)
    if request.method == "POST" and path == "/reconcile":
        form = parse_qs(request.content.decode())
        if "queries" in form:
            batch = json.loads(form["queries"][0])
            result = {}
            for qid, q in batch.items():
                name = (q.get("query") or "").lower()
                candidates = [p for p in REMOTE_PEOPLE if p["name"].lower() == name]
                result[qid] = {"result": candidates}
            return httpx.Response(200, json=result)
        if "extend" in form:
            payload = json.loads(form["extend"][0])
            rows = {eid: {"occupation": [{"str": "physicist"}]} for eid in payload.get("ids", [])}
            return httpx.Response(
                200, json={"meta": [{"id": "occupation", "name": "Occupation"}], "rows": rows}
            )
    if request.method == "GET" and path == "/reconcile/suggest/entity":
        prefix = request.url.params.get("prefix", "").lower()
        items = [{"id": p["id"], "name": p["name"]} for p in REMOTE_PEOPLE if prefix in p["name"].lower()]
        return httpx.Response(200, json={"result": items})
    if request.method == "GET" and path == "/reconcile/suggest/type":
        return httpx.Response(200, json={"result": [{"id": "Person", "name": "Person"}]})
    if request.method == "GET" and path == "/reconcile/preview":
        return httpx.Response(200, text="<html>preview</html>")
    return httpx.Response(404, json={"error": "not found"})


@pytest.fixture
def movies_csv(tmp_path) -> str:
    path = tmp_path / "movies.csv"
    path.write_text(SAMPLE_MOVIES, encoding="utf-8")
    return str(path)


async def _build_native_provider(movies_csv: str):
    from drecon.datasources import CSVDataSource
    from drecon.matching import MovieMatchingStrategy
    from drecon.providers.native import NativeProvider

    datasource = CSVDataSource(
        id="movies",
        name="movies",
        path=movies_csv,
        type_id="https://schema.org/Movie",
        type_name="Movie",
        id_column="id",
        name_column="title",
        columns={
            "year": {"column": "year", "kind": "int"},
            "director": {"column": "directors", "kind": "list", "separator": ";"},
            "genre": {"column": "genres", "kind": "list", "separator": ";"},
            "rating": {"column": "rating", "kind": "float"},
        },
    )
    await datasource.load()
    return NativeProvider(
        id="movies",
        name="Movies",
        identifier_space="https://www.imdb.com/title/",
        schema_space="https://schema.org/Movie",
        datasource=datasource,
        strategy=MovieMatchingStrategy(threshold=0.8),
        default_types=[{"id": "https://schema.org/Movie", "name": "Movie"}],
    )


async def _build_federated_provider():
    from drecon.providers.federated import FederatedProvider

    provider = FederatedProvider(
        id="people",
        name="People",
        endpoint="https://people.example/reconcile",
        transport=httpx.MockTransport(federated_handler),
    )
    await provider.load()
    return provider


@pytest.fixture
async def native_provider(movies_csv):
    provider = await _build_native_provider(movies_csv)
    yield provider
    await provider.close()


@pytest.fixture
async def federated_provider():
    provider = await _build_federated_provider()
    yield provider
    await provider.close()


@pytest.fixture
async def app(movies_csv):
    from drecon.app import create_app
    from drecon.providers import ProviderRegistry

    registry = ProviderRegistry()
    registry.register(await _build_native_provider(movies_csv))
    registry.register(await _build_federated_provider())
    return create_app(registry=registry)


@pytest.fixture
async def client(app):
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            yield c
