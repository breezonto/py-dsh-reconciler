"""Federated reconciliation provider.

Routes reconciliation requests to an existing W3C-compatible reconciliation
service (e.g. Wikidata) over the standard protocol.  Because it speaks the
same protocol, a single generic implementation can front *any* conforming
service — no per-service code is required.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from .. import __version__
from ..config import FederatedProviderConfig
from ..models import Candidate, Entity, Feature, Manifest, Match, Query, Type
from .base import ExtensionMeta, ExtensionResult, ReconciliationProvider


class FederatedProvider(ReconciliationProvider):
    """A generic client for remote W3C reconciliation services."""

    mechanism = "federated"

    def __init__(
        self,
        id: str,
        name: str,
        endpoint: str,
        identifier_space: str | None = None,
        schema_space: str | None = None,
        timeout: float = 15.0,
        headers: dict[str, str] | None = None,
        cache: Any = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout
        self.headers = headers or {}
        self._transport = transport
        self._remote_manifest: dict[str, Any] = {}
        self._available = False
        self._client: httpx.AsyncClient | None = None
        super().__init__(
            id,
            name or self.endpoint,
            identifier_space or self.endpoint,
            schema_space or self.endpoint,
            cache=cache,
        )

    @classmethod
    async def from_config(cls, config: FederatedProviderConfig, cache: Any = None) -> "FederatedProvider":
        provider = cls(
            id=config.id,
            name=config.name,
            endpoint=config.endpoint,
            identifier_space=config.identifier_space,
            schema_space=config.schema_space,
            timeout=config.timeout,
            headers=config.headers,
            cache=cache,
        )
        await provider.load()
        return provider

    async def load(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=self.timeout, follow_redirects=True, transport=self._transport
        )
        try:
            self._remote_manifest = await self._request_json(self.endpoint)
            self._available = True
            self.name = self._remote_manifest.get("name") or self.name
            self.identifier_space = (
                self._remote_manifest.get("identifierSpace") or self.identifier_space
            )
            self.schema_space = self._remote_manifest.get("schemaSpace") or self.schema_space
            self.default_types = [
                Type(**t) for t in self._remote_manifest.get("defaultTypes", [])
            ]
        except Exception:
            # The service still boots even if the remote is unreachable; its
            # endpoints will report the outage clearly when queried.
            self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def _ensure_available(self) -> None:
        if not self._available:
            raise RuntimeError(f"Federated provider '{self.id}' is unavailable (remote: {self.endpoint})")

    async def _request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        if self._client is None:
            raise RuntimeError(f"Federated provider '{self.id}' is not loaded")
        response = await self._client.request(
            method, url, data=data, params=params, headers=self.headers
        )
        response.raise_for_status()
        return response.json()

    # -- metadata ----------------------------------------------------------
    @property
    def manifest(self) -> Manifest:
        remote = self._remote_manifest
        suggest = None
        preview = None
        extend = None
        if self._available:
            suggest = {
                "entity": {"service_path": "/suggest/entity"},
                "property": {"service_path": "/suggest/property"},
                "type": {"service_path": "/suggest/type"},
            }
            preview = {"url": "/preview?id={{id}}", "width": 430, "height": 300}
            extend = {"propose_properties": {"service_path": "/extend/propose"}}
        return Manifest(
            versions=["0.2"],
            name=self.name,
            identifierSpace=self.identifier_space,
            schemaSpace=self.schema_space,
            defaultTypes=self.default_types,
            documentation=remote.get("documentation"),
            logo=remote.get("logo"),
            serviceVersion=__version__,
            view=remote.get("view"),
            feature_view=remote.get("feature_view"),
            preview=preview,
            suggest=suggest,
            extend=extend,
            batchSize=remote.get("batchSize"),
        )

    def types(self) -> list[Type]:
        return list(self.default_types)

    def properties(self, type_id: str | None = None) -> list:
        # Property discovery is delegated to the remote suggest/property service.
        return []

    # -- core operation ----------------------------------------------------
    async def reconcile(self, query: Query) -> list[Match]:
        self._ensure_available()
        key = self.cache_key(query)
        cached = await self._cache_get(key)
        if cached is not None:
            return cached

        batch = {"q0": self._to_w3c_query(query)}
        result = await self._request_json(
            self.endpoint, method="POST", data={"queries": json.dumps(batch)}
        )
        candidates = result.get("q0", {}).get("result", [])
        matches = [self._to_match(c) for c in candidates]
        await self._cache_set(key, matches)
        return matches

    def _to_w3c_query(self, query: Query) -> dict[str, Any]:
        q: dict[str, Any] = {}
        if query.query_text:
            q["query"] = query.query_text
        type_ids = query.type_ids()
        if type_ids:
            q["type"] = type_ids[0] if len(type_ids) == 1 else type_ids
        if query.limit:
            q["limit"] = query.limit
        if query.properties:
            q["properties"] = [{"pid": c.pid, "v": c.v} for c in query.properties]
        if query.type_strict:
            q["type_strict"] = query.type_strict
        return q

    def _to_match(self, candidate: dict[str, Any]) -> Match:
        types = [Type(**t) for t in candidate.get("type", []) or []]
        score = float(candidate.get("score", 0.0))
        match = bool(candidate.get("match", False))
        candidate_obj = Candidate(
            id=candidate["id"],
            name=candidate["name"],
            description=candidate.get("description"),
            type=types,
            score=score,
            features=[Feature(**f) for f in candidate.get("features", []) or []],
            match=match,
        )
        entity = Entity(
            id=candidate["id"],
            name=candidate["name"],
            description=candidate.get("description"),
            type=types,
            source=self.id,
            source_uri=self.canonical_uri(candidate["id"]),
        )
        return Match(
            candidate=candidate_obj,
            entity=entity,
            source=self.id,
            source_uri=self.canonical_uri(candidate["id"]),
            provenance={"provider": self.id, "mechanism": "federated", "endpoint": self.endpoint},
        )

    # -- optional capabilities --------------------------------------------
    async def lookup(self, entity_id: str) -> Entity | None:
        self._ensure_available()
        batch = {"q0": {"query": entity_id, "limit": 5}}
        result = await self._request_json(
            self.endpoint, method="POST", data={"queries": json.dumps(batch)}
        )
        for candidate in result.get("q0", {}).get("result", []):
            if candidate.get("id") == entity_id:
                return self._to_match(candidate).entity
        return None

    async def search(
        self, prefix: str, type_id: str | None = None, limit: int | None = None
    ) -> list[Entity]:
        self._ensure_available()
        params: dict[str, Any] = {"prefix": prefix}
        if type_id:
            params["type"] = type_id
        if limit:
            params["limit"] = limit
        data = await self._request_json(f"{self.endpoint}/suggest/entity", params=params)
        entities: list[Entity] = []
        for item in data.get("result", []):
            entity = Entity(
                id=item["id"],
                name=item["name"],
                description=item.get("description"),
                type=[Type(**t) for t in item.get("type", []) or []],
                source=self.id,
                source_uri=self.canonical_uri(item["id"]),
            )
            entities.append(entity)
        return entities

    async def suggest_type(self, prefix: str, limit: int | None = None) -> list[Type]:
        self._ensure_available()
        params: dict[str, Any] = {"prefix": prefix or ""}
        if limit:
            params["limit"] = limit
        data = await self._request_json(f"{self.endpoint}/suggest/type", params=params)
        return [Type(**item) for item in data.get("result", [])]

    async def extend(self, ids: list[str], properties: list[str]) -> ExtensionResult:
        self._ensure_available()
        payload = {"ids": ids, "properties": [{"id": p} for p in properties]}
        data = await self._request_json(
            self.endpoint, method="POST", data={"extend": json.dumps(payload)}
        )
        meta = []
        for item in data.get("meta", []):
            type_obj = Type(**item["type"]) if item.get("type") else None
            meta.append(ExtensionMeta(id=item.get("id", ""), name=item.get("name", ""), type=type_obj))
        return ExtensionResult(meta=meta, rows=data.get("rows", {}))

    async def preview(self, entity_id: str) -> str | None:
        self._ensure_available()
        try:
            response = await self._client.get(
                f"{self.endpoint}/preview", params={"id": entity_id}, headers=self.headers
            )
            response.raise_for_status()
            return response.text
        except httpx.HTTPStatusError:
            return None

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
