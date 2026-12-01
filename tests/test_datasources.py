"""Tests for data-source adapters (CSV and TMDB)."""

from __future__ import annotations

import httpx
import pytest

from drecon.datasources import CSVDataSource, TMDBDataSource


def _tmdb_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/3/genre/movie/list":
        return httpx.Response(
            200, json={"genres": [{"id": 28, "name": "Action"}, {"id": 878, "name": "Science Fiction"}]}
        )
    if path == "/3/search/movie":
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": 27205,
                        "title": "Inception",
                        "release_date": "2010-07-16",
                        "overview": "A thief who steals corporate secrets...",
                        "vote_average": 8.4,
                        "genre_ids": [28, 878],
                    }
                ]
            },
        )
    if path == "/3/movie/27205":
        return httpx.Response(
            200,
            json={
                "id": 27205,
                "title": "Inception",
                "release_date": "2010-07-16",
                "overview": "A thief who steals corporate secrets...",
                "vote_average": 8.4,
                "runtime": 148,
                "genres": [{"id": 28, "name": "Action"}],
            },
        )
    return httpx.Response(404, json={"error": "not found"})


async def test_csv_load_and_get(movies_csv):
    source = CSVDataSource(
        id="movies",
        name="movies",
        path=movies_csv,
        type_id="Movie",
        type_name="Movie",
        id_column="id",
        name_column="title",
        columns={"year": {"column": "year", "kind": "int"}},
    )
    await source.load()
    assert len(await source.all()) == 6
    entity = await source.get("tt1375666")
    assert entity.name == "Inception"
    assert entity.properties["year"] == [2010]
    assert entity.type[0].id == "Movie"
    await source.close()


async def test_csv_search_orders_by_similarity(movies_csv):
    source = CSVDataSource(
        id="movies", name="movies", path=movies_csv, type_id="M", type_name="M",
        id_column="id", name_column="title",
    )
    await source.load()
    results = await source.search("Inception", limit=3)
    assert results[0].name == "Inception"
    await source.close()


async def test_csv_suggest_prefix(movies_csv):
    source = CSVDataSource(
        id="movies", name="movies", path=movies_csv, type_id="M", type_name="M",
        id_column="id", name_column="title",
    )
    await source.load()
    results = await source.suggest("Star", limit=10)
    assert all("star" in e.name.lower() for e in results)
    await source.close()


async def test_csv_filters(movies_csv):
    source = CSVDataSource(
        id="movies", name="movies", path=movies_csv, type_id="M", type_name="M",
        id_column="id", name_column="title",
        columns={"year": {"column": "year", "kind": "int"}},
    )
    await source.load()
    results = await source.search("", limit=100, filters={"year": 2010})
    assert [e.id for e in results] == ["tt1375666"]
    await source.close()


async def test_csv_properties(movies_csv):
    source = CSVDataSource(
        id="movies", name="movies", path=movies_csv, type_id="M", type_name="M",
        id_column="id", name_column="title",
        columns={"year": {"column": "year", "kind": "int"}},
    )
    await source.load()
    assert [p.id for p in source.properties()] == ["year"]
    await source.close()


async def test_tmdb_search():
    source = TMDBDataSource(
        id="tmdb", name="tmdb", api_key="k", transport=httpx.MockTransport(_tmdb_handler)
    )
    await source.load()
    entities = await source.search("Inception", limit=5)
    assert entities[0].id == "27205"
    assert entities[0].name == "Inception"
    assert entities[0].properties["year"] == [2010]
    assert "Action" in entities[0].properties["genre"]
    await source.close()


async def test_tmdb_get():
    source = TMDBDataSource(
        id="tmdb", name="tmdb", api_key="k", transport=httpx.MockTransport(_tmdb_handler)
    )
    await source.load()
    entity = await source.get("27205")
    assert entity.name == "Inception"
    assert entity.properties["runtime"] == [148]
    await source.close()


async def test_tmdb_missing_api_key():
    source = TMDBDataSource(
        id="tmdb", name="tmdb", api_key=None, transport=httpx.MockTransport(_tmdb_handler)
    )
    await source.load()
    with pytest.raises(RuntimeError):
        await source.search("Inception")
    await source.close()
