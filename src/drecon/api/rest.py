"""Agent-friendly extended REST API.

These endpoints are JSON-first, fully documented via OpenAPI, and expose the
rich match results (evidence, provenance, canonical URIs) that agents
typically need — in addition to the protocol-facing W3C candidates.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..models import Entity, Match, Property, Query, Type
from ..providers import ExtensionResult
from .deps import get_provider

router = APIRouter(prefix="/api/v1", tags=["rest-api"])


class BatchRequest(BaseModel):
    queries: dict[str, Query]


class ExtendRequest(BaseModel):
    ids: list[str]
    properties: list[str]


def _provider_info(provider) -> dict:
    return {
        "id": provider.id,
        "name": provider.name,
        "mechanism": provider.mechanism,
        "identifier_space": provider.identifier_space,
        "schema_space": provider.schema_space,
        "w3c_endpoint": f"/reconcile/{provider.id}",
        "rest_base": f"/api/v1/providers/{provider.id}",
    }


@router.get("/providers")
async def list_providers(request: Request):
    """Discover the registered reconciliation providers."""
    return [_provider_info(p) for p in request.app.state.registry.list()]


@router.get("/providers/{provider_id}")
async def provider_detail(provider_id: str, request: Request):
    """Provider metadata: manifest plus schema summary."""
    provider = get_provider(request, provider_id)
    return {
        **_provider_info(provider),
        "manifest": provider.manifest.to_w3c(),
        "types": [t.model_dump(exclude_none=True) for t in provider.types()],
        "properties": [p.model_dump() for p in provider.properties()],
    }


@router.get("/providers/{provider_id}/schema")
async def provider_schema(provider_id: str, request: Request):
    """Schema inspection: types and properties for a provider."""
    provider = get_provider(request, provider_id)
    return {
        "provider": provider.id,
        "identifier_space": provider.identifier_space,
        "schema_space": provider.schema_space,
        "types": [t.model_dump(exclude_none=True) for t in provider.types()],
        "properties": [p.model_dump() for p in provider.properties()],
    }


@router.get("/providers/{provider_id}/types", response_model=list[Type])
async def provider_types(provider_id: str, request: Request):
    return get_provider(request, provider_id).types()


@router.get("/providers/{provider_id}/properties", response_model=list[Property])
async def provider_properties(
    provider_id: str, request: Request, type: str | None = None
):
    return get_provider(request, provider_id).properties(type)


@router.get("/providers/{provider_id}/search", response_model=list[Entity])
async def entity_search(
    provider_id: str,
    request: Request,
    query: str = "",
    type: str | None = None,
    limit: int | None = None,
):
    """Free-text entity search (auto-complete style)."""
    return await get_provider(request, provider_id).search(query, type_id=type, limit=limit)


@router.get("/providers/{provider_id}/lookup/{entity_id}", response_model=Entity)
async def entity_lookup(provider_id: str, entity_id: str, request: Request):
    """Look up a single entity by its canonical id."""
    entity = await get_provider(request, provider_id).lookup(entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"Unknown entity '{entity_id}'")
    return entity


@router.post("/providers/{provider_id}/reconcile", response_model=list[Match])
async def reconcile_one(provider_id: str, request: Request, query: Query):
    """Reconcile a single query, returning rich match results."""
    return await get_provider(request, provider_id).reconcile(query)


@router.post("/providers/{provider_id}/reconcile/batch")
async def reconcile_batch(provider_id: str, request: Request, body: BatchRequest):
    """Reconcile a batch of queries, returning results keyed by query id."""
    provider = get_provider(request, provider_id)
    out: dict[str, dict[str, list[Match]]] = {}
    for qid, query in body.queries.items():
        out[qid] = {"result": await provider.reconcile(query)}
    return out


@router.post("/providers/{provider_id}/extend", response_model=ExtensionResult)
async def data_extension(provider_id: str, request: Request, body: ExtendRequest):
    """Fetch property values for previously reconciled entity ids."""
    return await get_provider(request, provider_id).extend(body.ids, body.properties)
