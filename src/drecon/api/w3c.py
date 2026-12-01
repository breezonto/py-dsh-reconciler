"""W3C Reconciliation Service API v0.2 endpoints.

Each provider is exposed at ``/reconcile/{provider_id}``, which is a fully
conformant reconciliation service endpoint (OpenRefine "Standard Service").
The same endpoints relay to the provider regardless of whether it is
federated or native.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import ValidationError

from ..models import Query
from .deps import get_provider

router = APIRouter(prefix="/reconcile", tags=["w3c-reconciliation"])


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def _parse_body(request: Request) -> tuple[str, Any]:
    """Parse a reconcile/extend POST body.

    Returns ``("reconcile", batch)`` or ``("extend", payload)``.  Accepts the
    OpenRefine ``application/x-www-form-urlencoded`` form (``queries`` /
    ``extend`` fields) as well as a raw JSON body or a JSON object carrying a
    ``queries`` / ``extend`` key.
    """
    content_type = request.headers.get("content-type", "")
    if "application/x-www-form-urlencoded" in content_type:
        raw = (await request.body()).decode("utf-8")
        form = parse_qs(raw)
        if "extend" in form:
            return "extend", json.loads(form["extend"][0])
        if "queries" in form:
            return "reconcile", json.loads(form["queries"][0])
        raise HTTPException(status_code=400, detail="Missing 'queries' or 'extend' form field")
    body = await request.json()
    if isinstance(body, dict) and "queries" in body:
        return "reconcile", body["queries"]
    if isinstance(body, dict) and "extend" in body:
        return "extend", body["extend"]
    return "reconcile", body


@router.get("/{provider_id}")
async def manifest(provider_id: str, request: Request) -> JSONResponse:
    provider = get_provider(request, provider_id)
    base_url = str(request.url).rstrip("/")
    return JSONResponse(provider.manifest_for(base_url).to_w3c())


@router.post("/{provider_id}")
async def reconcile_or_extend(provider_id: str, request: Request) -> JSONResponse:
    provider = get_provider(request, provider_id)
    kind, payload = await _parse_body(request)

    if kind == "extend":
        ids = payload.get("ids", [])
        properties = [p["id"] for p in payload.get("properties", [])]
        result = await provider.extend(ids, properties)
        return JSONResponse(result.model_dump(exclude_none=True))

    # Reconciliation query batch.
    batch = payload
    if not isinstance(batch, dict):
        raise HTTPException(status_code=400, detail="Query batch must be a JSON object")
    batch_size = provider.manifest.batchSize
    if batch_size and len(batch) > batch_size:
        raise HTTPException(status_code=413, detail=f"Batch exceeds maximum size {batch_size}")

    queries: dict[str, Query] = {}
    for qid, raw_query in batch.items():
        try:
            queries[qid] = Query.model_validate(raw_query)
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid query '{qid}': {exc.errors()}") from exc

    results: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for qid, query in queries.items():
        matches = await provider.reconcile(query)
        results[qid] = {"result": [m.candidate.to_w3c() for m in matches]}
    return JSONResponse(results)


async def _suggest_params(request: Request) -> dict[str, Any]:
    if request.method == "GET":
        params = dict(request.query_params)
    else:
        content_type = request.headers.get("content-type", "")
        if "json" in content_type:
            params = await request.json()
        else:
            raw = (await request.body()).decode("utf-8")
            params = {k: v[0] for k, v in parse_qs(raw).items()}
    return {
        "prefix": params.get("prefix", ""),
        "limit": _int(params.get("limit")),
        "cursor": params.get("cursor"),
        "type": params.get("type"),
    }


@router.get("/{provider_id}/suggest/entity")
@router.post("/{provider_id}/suggest/entity")
async def suggest_entity(provider_id: str, request: Request) -> JSONResponse:
    provider = get_provider(request, provider_id)
    params = await _suggest_params(request)
    entities = await provider.search(
        params["prefix"], type_id=params["type"], limit=params["limit"]
    )
    result = []
    for entity in entities:
        item: dict[str, Any] = {"id": entity.id, "name": entity.name}
        if entity.description:
            item["description"] = entity.description
        if entity.type:
            item["notable"] = [t.model_dump(exclude_none=True) for t in entity.type]
        result.append(item)
    return JSONResponse({"result": result})


@router.get("/{provider_id}/suggest/property")
@router.post("/{provider_id}/suggest/property")
async def suggest_property(provider_id: str, request: Request) -> JSONResponse:
    provider = get_provider(request, provider_id)
    params = await _suggest_params(request)
    prefix = (params["prefix"] or "").lower()
    matches = [p for p in provider.properties(params["type"]) if prefix in p.name.lower()]
    if params["limit"]:
        matches = matches[: params["limit"]]
    return JSONResponse({"result": [{"id": p.id, "name": p.name} for p in matches]})


@router.get("/{provider_id}/suggest/type")
@router.post("/{provider_id}/suggest/type")
async def suggest_type(provider_id: str, request: Request) -> JSONResponse:
    provider = get_provider(request, provider_id)
    params = await _suggest_params(request)
    types = await provider.suggest_type(params["prefix"], params["limit"])
    return JSONResponse({"result": [t.model_dump(exclude_none=True) for t in types]})


@router.get("/{provider_id}/preview")
async def preview(provider_id: str, request: Request, id: str) -> HTMLResponse:
    provider = get_provider(request, provider_id)
    html = await provider.preview(id)
    if html is None:
        raise HTTPException(status_code=404, detail=f"Unknown entity '{id}'")
    return HTMLResponse(html)


@router.post("/{provider_id}/extend/propose")
async def propose_properties(provider_id: str, request: Request) -> JSONResponse:
    provider = get_provider(request, provider_id)
    body = await request.json()
    type_id = body.get("type")
    properties = provider.properties(type_id)
    proposal = [{"id": p.id, "name": p.name} for p in properties]
    limit = body.get("limit") or len(proposal)
    return JSONResponse(
        {"limit": limit, "type": type_id or provider.schema_space, "properties": proposal}
    )
