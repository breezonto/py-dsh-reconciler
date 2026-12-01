"""Native reconciliation provider.

Matches queries against a pluggable :class:`~drecon.datasources.base.DataSource`
using a pluggable :class:`~drecon.matching.base.MatchingStrategy`.  This is
the mechanism used when no external reconciliation service is available (or
when domain-specific matching is preferable).
"""

from __future__ import annotations

from typing import Any

from .. import __version__
from ..config import NativeProviderConfig
from ..datasources import DataSource, build_datasource
from ..matching import MatchingStrategy, build_strategy
from ..models import Entity, Manifest, Match, Query, Type, serialize_property_value
from .base import ExtensionMeta, ExtensionResult, ReconciliationProvider


class NativeProvider(ReconciliationProvider):
    """Reconciles natively via a data source + matching strategy."""

    mechanism = "native"

    def __init__(
        self,
        id: str,
        name: str,
        identifier_space: str,
        schema_space: str,
        datasource: DataSource,
        strategy: MatchingStrategy,
        default_types: list[Type] | None = None,
        view_template: str | None = None,
        batch_size: int = 50,
        candidate_pool_size: int = 50,
        cache: Any = None,
    ) -> None:
        super().__init__(
            id, name, identifier_space, schema_space, default_types=default_types, cache=cache
        )
        self.datasource = datasource
        self.strategy = strategy
        self.view_template = view_template
        self.batch_size = batch_size
        self.candidate_pool_size = candidate_pool_size

    @classmethod
    async def from_config(cls, config: NativeProviderConfig, cache: Any = None) -> "NativeProvider":
        datasource = build_datasource(config.datasource, source_id=config.id)
        await datasource.load()
        strategy = build_strategy(config.matching)
        return cls(
            id=config.id,
            name=config.name,
            identifier_space=config.identifier_space,
            schema_space=config.schema_space,
            datasource=datasource,
            strategy=strategy,
            default_types=config.default_types,
            view_template=config.view_template,
            batch_size=config.batch_size,
            candidate_pool_size=config.candidate_pool_size,
            cache=cache,
        )

    # -- metadata ----------------------------------------------------------
    @property
    def manifest(self) -> Manifest:
        view = {"url": self.view_template} if self.view_template else None
        suggest = {
            "entity": {"service_path": "/suggest/entity"},
            "property": {"service_path": "/suggest/property"},
            "type": {"service_path": "/suggest/type"},
        }
        return Manifest(
            versions=["0.2"],
            name=self.name,
            identifierSpace=self.identifier_space,
            schemaSpace=self.schema_space,
            defaultTypes=self.default_types or [self.datasource.entity_type],
            serviceVersion=__version__,
            view=view,
            preview={"url": "/preview?id={{id}}", "width": 430, "height": 300},
            suggest=suggest,
            extend={"propose_properties": {"service_path": "/extend/propose"}},
            batchSize=self.batch_size,
        )

    def types(self) -> list[Type]:
        return list(self.default_types) if self.default_types else [self.datasource.entity_type]

    def properties(self, type_id: str | None = None) -> list:
        return self.datasource.properties()

    # -- core operation ----------------------------------------------------
    async def reconcile(self, query: Query) -> list[Match]:
        key = self.cache_key(query)
        cached = await self._cache_get(key)
        if cached is not None:
            return cached

        pool = self.candidate_pool_size
        if query.limit and query.limit > pool:
            pool = query.limit
        type_id = query.type_ids()[0] if query.type_ids() else None
        filters = self._filters_from(query)

        entities = await self.datasource.search(
            query.query_text, type_id=type_id, limit=pool, filters=filters
        )
        matches = [self._enrich(m) for m in self.strategy.match(query, entities)]
        if query.limit:
            matches = matches[: query.limit]
        await self._cache_set(key, matches)
        return matches

    def _enrich(self, match: Match) -> Match:
        match.source = self.id
        match.source_uri = self.canonical_uri(match.candidate.id)
        match.provenance = {
            "provider": self.id,
            "mechanism": "native",
            "datasource": self.datasource.id,
            "strategy": self.strategy.name,
        }
        if match.entity is not None:
            match.entity.source_uri = self.canonical_uri(match.entity.id)
        return match

    @staticmethod
    def _filters_from(query: Query) -> dict[str, Any]:
        filters: dict[str, Any] = {}
        for constraint in query.properties:
            value = constraint.v
            if isinstance(value, list):
                value = value[0] if value else None
            if value is None or isinstance(value, dict):
                continue
            filters[constraint.pid] = value
        return filters

    # -- optional capabilities --------------------------------------------
    async def lookup(self, entity_id: str) -> Entity | None:
        entity = await self.datasource.get(entity_id)
        if entity is not None:
            entity.source_uri = self.canonical_uri(entity.id)
        return entity

    async def search(
        self, prefix: str, type_id: str | None = None, limit: int | None = None
    ) -> list[Entity]:
        entities = await self.datasource.suggest(prefix, type_id=type_id, limit=limit)
        for entity in entities:
            entity.source_uri = self.canonical_uri(entity.id)
        return entities

    async def extend(self, ids: list[str], properties: list[str]) -> ExtensionResult:
        meta = []
        for pid in properties:
            match = next((p for p in self.properties() if p.id == pid), None)
            meta.append(ExtensionMeta(id=pid, name=match.name if match else pid))
        rows: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for entity_id in ids:
            entity = await self.datasource.get(entity_id)
            if entity is None:
                continue
            row: dict[str, list[dict[str, Any]]] = {}
            for pid in properties:
                row[pid] = [serialize_property_value(v) for v in entity.properties.get(pid, [])]
            rows[entity_id] = row
        return ExtensionResult(meta=meta, rows=rows)

    async def preview(self, entity_id: str) -> str | None:
        entity = await self.datasource.get(entity_id)
        if entity is None:
            return None
        props = "".join(
            f"<li><strong>{key}:</strong> {', '.join(str(v) for v in values)}</li>"
            for key, values in entity.properties.items()
        )
        description = f"<p>{entity.description}</p>" if entity.description else ""
        return (
            "<html><body style='font-family: sans-serif'>"
            f"<h2>{entity.name}</h2>{description}<ul>{props}</ul>"
            f"<p><code>{self.canonical_uri(entity.id)}</code></p></body></html>"
        )

    async def close(self) -> None:
        await self.datasource.close()
