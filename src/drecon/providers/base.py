"""Provider abstraction: the single interface behind both mechanisms.

A :class:`ReconciliationProvider` exposes the operations needed by both the
W3C v0.2 API and the extended REST API.  Federated and native providers both
implement this interface, so the API layer never knows which mechanism is in
use.

Optional capabilities (lookup, search/suggest, data extension, preview)
default to empty/``None`` so that a minimal provider only needs to implement
``manifest``, ``types``, ``properties`` and ``reconcile``.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from ..cache import TTLCache
from ..models import Entity, Manifest, Match, Property, Query, Type


class ExtensionMeta(BaseModel):
    """Metadata for one column of a data-extension response."""

    id: str
    name: str
    type: Type | None = None


class ExtensionResult(BaseModel):
    """A W3C data-extension response: metadata plus per-entity rows."""

    meta: list[ExtensionMeta] = Field(default_factory=list)
    rows: dict[str, dict[str, list[dict[str, Any]]]] = Field(default_factory=dict)


class ReconciliationProvider(ABC):
    """Base class for all reconciliation providers."""

    mechanism: str = "unknown"

    def __init__(
        self,
        id: str,
        name: str,
        identifier_space: str,
        schema_space: str,
        default_types: list[Type] | None = None,
        cache: TTLCache[Any] | None = None,
    ) -> None:
        self.id = id
        self.name = name
        self.identifier_space = identifier_space
        self.schema_space = schema_space
        self.default_types = [
            Type(**t) if isinstance(t, dict) else t for t in (default_types or [])
        ]
        self.cache = cache

    # -- metadata ----------------------------------------------------------
    @property
    @abstractmethod
    def manifest(self) -> Manifest:
        """Return the W3C service manifest for this provider.

        Request-relative URLs in ``suggest``/``preview``/``extend`` may be
        left as relative paths; :meth:`manifest_for` resolves them against the
        actual request base URL.
        """

    def manifest_for(self, base_url: str) -> Manifest:
        """Return the manifest with request-relative URLs resolved."""
        manifest = self.manifest.model_copy(deep=True)
        base_url = base_url.rstrip("/")
        if manifest.suggest:
            for entry in manifest.suggest.values():
                if isinstance(entry, dict):
                    entry["service_url"] = base_url
        if manifest.preview and isinstance(manifest.preview, dict):
            url = manifest.preview.get("url")
            if isinstance(url, str) and url.startswith("/"):
                manifest.preview["url"] = base_url + url
        if manifest.extend and isinstance(manifest.extend, dict):
            propose = manifest.extend.get("propose_properties")
            if isinstance(propose, dict):
                propose["service_url"] = base_url
        return manifest

    def canonical_uri(self, entity_id: str) -> str:
        """Build the canonical URI for an entity id from the identifier space."""
        return f"{self.identifier_space.rstrip('/')}/{entity_id}"

    @abstractmethod
    def types(self) -> list[Type]:
        """Return the full list of types exposed by the provider."""

    @abstractmethod
    def properties(self, type_id: str | None = None) -> list[Property]:
        """Return the properties exposed by the provider (optionally for a type)."""

    # -- core operation ----------------------------------------------------
    @abstractmethod
    async def reconcile(self, query: Query) -> list[Match]:
        """Return ranked matches for a single query."""

    # -- optional capabilities --------------------------------------------
    async def lookup(self, entity_id: str) -> Entity | None:
        """Return a single entity by id, or ``None``."""
        return None

    async def search(
        self,
        prefix: str,
        type_id: str | None = None,
        limit: int | None = None,
    ) -> list[Entity]:
        """Return entities whose name matches ``prefix`` (free-text search)."""
        return []

    async def suggest_type(self, prefix: str, limit: int | None = None) -> list[Type]:
        """Return types whose name matches ``prefix``."""
        prefix = (prefix or "").lower()
        out = [t for t in self.types() if prefix in t.name.lower()]
        return out[:limit] if limit else out

    async def extend(self, ids: list[str], properties: list[str]) -> ExtensionResult:
        """Return the requested property values for the given entity ids."""
        return ExtensionResult()

    async def preview(self, entity_id: str) -> str | None:
        """Return an HTML preview fragment for an entity, or ``None``."""
        return None

    # -- caching helpers ---------------------------------------------------
    def cache_key(self, query: Query) -> str:
        payload = query.model_dump(exclude_none=True)
        return f"{self.id}:{json.dumps(payload, sort_keys=True, default=str)}"

    async def _cache_get(self, key: str) -> list[Match] | None:
        if self.cache is None:
            return None
        raw = await self.cache.get(key)
        if raw is None:
            return None
        return [Match.model_validate(item) for item in raw]

    async def _cache_set(self, key: str, matches: list[Match]) -> None:
        if self.cache is not None:
            await self.cache.set(key, [m.model_dump() for m in matches])

    async def close(self) -> None:
        """Release any resources held by the provider (e.g. HTTP clients)."""
