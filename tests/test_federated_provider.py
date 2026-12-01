"""Tests for the federated reconciliation provider."""

from __future__ import annotations

import httpx
import pytest

from drecon.models import Query
from drecon.providers.federated import FederatedProvider


async def test_load_remote_manifest(federated_provider):
    assert federated_provider.available
    assert federated_provider.name == "People DB"
    assert federated_provider.identifier_space == "https://people.example/id/"
    assert [t.id for t in federated_provider.default_types] == ["Person"]


async def test_reconcile_forwards_and_maps(federated_provider):
    matches = await federated_provider.reconcile(Query(query="Albert Einstein"))
    assert matches[0].candidate.id == "P1"
    assert matches[0].candidate.match is True
    assert matches[0].provenance["mechanism"] == "federated"
    assert matches[0].source_uri == "https://people.example/id/P1"


async def test_reconcile_unknown_returns_empty(federated_provider):
    matches = await federated_provider.reconcile(Query(query="Nobody"))
    assert matches == []


async def test_search_relays_suggest(federated_provider):
    entities = await federated_provider.search("Albert")
    assert [e.id for e in entities] == ["P1"]


async def test_extend_relays(federated_provider):
    result = await federated_provider.extend(["P1"], ["occupation"])
    assert result.rows["P1"]["occupation"] == [{"str": "physicist"}]
    assert result.meta[0].id == "occupation"


async def test_preview_relays(federated_provider):
    html = await federated_provider.preview("P1")
    assert html and "preview" in html


async def test_unavailable_remote_raises_on_reconcile():
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    provider = FederatedProvider(
        id="broken", name="Broken", endpoint="https://broken.test/reconcile", transport=transport
    )
    await provider.load()
    assert not provider.available
    with pytest.raises(RuntimeError):
        await provider.reconcile(Query(query="x"))
    await provider.close()
