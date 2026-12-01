"""Tests for the native reconciliation provider."""

from __future__ import annotations

from drecon.models import PropertyConstraint, Query


async def test_reconcile_ranks_correctly(native_provider):
    matches = await native_provider.reconcile(Query(query="Inception", limit=5))
    assert matches[0].candidate.id == "tt1375666"
    assert matches[0].candidate.match is True
    assert matches[0].source == "movies"
    assert matches[0].source_uri == "https://www.imdb.com/title/tt1375666"
    assert matches[0].provenance["mechanism"] == "native"


async def test_reconcile_with_year_property(native_provider):
    query = Query(query="Inception", properties=[PropertyConstraint(pid="year", v=2010)])
    matches = await native_provider.reconcile(query)
    assert matches[0].candidate.id == "tt1375666"
    assert matches[0].candidate.score == 1.0


async def test_reconcile_no_match_returns_candidates_below_threshold(native_provider):
    matches = await native_provider.reconcile(Query(query="zzzzzzzzz", limit=3))
    assert all(m.candidate.match is False for m in matches)


async def test_lookup(native_provider):
    entity = await native_provider.lookup("tt1375666")
    assert entity.name == "Inception"
    assert entity.source_uri == "https://www.imdb.com/title/tt1375666"
    assert await native_provider.lookup("does-not-exist") is None


async def test_search(native_provider):
    entities = await native_provider.search("Star")
    assert entities and all("star" in e.name.lower() for e in entities)


async def test_extend(native_provider):
    result = await native_provider.extend(["tt1375666"], ["year", "director", "genre"])
    assert result.rows["tt1375666"]["year"] == [{"int": 2010}]
    assert result.rows["tt1375666"]["director"] == [{"str": "Christopher Nolan"}]
    assert {"str": "Action"} in result.rows["tt1375666"]["genre"]
    assert [m.id for m in result.meta] == ["year", "director", "genre"]


async def test_preview(native_provider):
    html = await native_provider.preview("tt1375666")
    assert html and "Inception" in html


async def test_manifest(native_provider):
    manifest = native_provider.manifest
    assert manifest.versions == ["0.2"]
    assert manifest.identifierSpace == "https://www.imdb.com/title/"
    assert manifest.schemaSpace == "https://schema.org/Movie"
    assert manifest.suggest["entity"]["service_path"] == "/suggest/entity"


async def test_manifest_for_resolves_urls(native_provider):
    manifest = native_provider.manifest_for("https://host/reconcile/movies")
    assert manifest.suggest["entity"]["service_url"] == "https://host/reconcile/movies"
    assert manifest.preview["url"] == "https://host/reconcile/movies/preview?id={{id}}"
