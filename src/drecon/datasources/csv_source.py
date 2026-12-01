"""A local CSV/TSV dataset adapter.

Suitable for small-to-medium datasets loaded fully into memory.  For very
large local datasets, subclass :class:`~drecon.datasources.base.DataSource`
and add an index (e.g. SQLite/FTS); the provider layer is unaffected.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process

from ..models import Entity, EntityRef, Property
from .base import DataSource

_KIND_PARSERS: dict[str, Any] = {
    "str": str,
    "int": int,
    "float": float,
}


class CSVDataSource(DataSource):
    """Loads entities from a delimiter-separated file into memory."""

    def __init__(
        self,
        id: str,
        name: str,
        path: str,
        type_id: str,
        type_name: str,
        id_column: str = "id",
        name_column: str = "name",
        description_column: str | None = None,
        delimiter: str = ",",
        encoding: str = "utf-8",
        columns: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(id, name, type_id, type_name)
        self.path = Path(path)
        self.id_column = id_column
        self.name_column = name_column
        self.description_column = description_column
        self.delimiter = delimiter
        self.encoding = encoding
        # property id -> {"column": ..., "kind": str|int|float|list, "separator": ...}
        self.columns = columns or {}
        self._entities: list[Entity] = []
        self._by_id: dict[str, Entity] = {}

    async def load(self) -> None:
        if not self.path.exists():
            raise FileNotFoundError(f"Data file not found: {self.path}")
        entities: list[Entity] = []
        with self.path.open("r", encoding=self.encoding, newline="") as handle:
            reader = csv.DictReader(handle, delimiter=self.delimiter)
            for row in reader:
                entity = self._row_to_entity(row)
                if entity is not None:
                    entities.append(entity)
        self._entities = entities
        self._by_id = {e.id: e for e in entities}

    def _row_to_entity(self, row: dict[str, Any]) -> Entity | None:
        entity_id = (row.get(self.id_column) or "").strip()
        name = (row.get(self.name_column) or "").strip()
        if not entity_id or not name:
            return None
        description = None
        if self.description_column and row.get(self.description_column):
            description = str(row[self.description_column]).strip() or None
        properties: dict[str, list[Any]] = {}
        for prop_id, spec in self.columns.items():
            column = spec.get("column")
            if not column or column not in row:
                continue
            kind = spec.get("kind", "str")
            raw = (row.get(column) or "").strip()
            values = self._parse_values(kind, raw, spec.get("separator", ";"))
            if values:
                properties[prop_id] = values
        return Entity(
            id=entity_id,
            name=name,
            description=description,
            type=[self.entity_type],
            properties=properties,
            source=self.id,
        )

    @staticmethod
    def _parse_values(kind: str, raw: str, separator: str) -> list[Any]:
        if kind == "list":
            parts = [p.strip() for p in raw.split(separator) if p.strip()]
            return parts
        if kind == "bool":
            if raw.lower() in {"true", "1", "yes", "y"}:
                return [True]
            if raw.lower() in {"false", "0", "no", "n"}:
                return [False]
            return []
        parser = _KIND_PARSERS.get(kind, str)
        try:
            value = parser(raw)
        except (ValueError, TypeError):
            return []
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return []
        return [value]

    async def all(self) -> list[Entity]:
        return list(self._entities)

    def properties(self) -> list[Property]:
        return [Property(id=key, name=key) for key in self.columns]

    async def search(
        self,
        query: str,
        type_id: str | None = None,
        limit: int | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[Entity]:
        entities = self._apply_filters(self._entities, filters)
        query = (query or "").strip()
        if not query:
            return entities[:limit] if limit else list(entities)
        names = [e.name for e in entities]
        if not names:
            return []
        results = process.extract(
            query,
            names,
            scorer=fuzz.WRatio,
            limit=limit if limit else len(names),
        )
        ordered = [entities[index] for _, _, index in results]
        return ordered

    def _apply_filters(
        self, entities: list[Entity], filters: dict[str, Any] | None
    ) -> list[Entity]:
        if not filters:
            return list(entities)
        out: list[Entity] = []
        for entity in entities:
            if all(self._matches(entity, key, value) for key, value in filters.items()):
                out.append(entity)
        return out

    @staticmethod
    def _matches(entity: Entity, prop_id: str, value: Any) -> bool:
        values = entity.properties.get(prop_id, [])
        if not values:
            return False
        if isinstance(value, EntityRef):
            return any(
                isinstance(v, EntityRef) and v.id == value.id for v in values
            )
        return any(str(v) == str(value) for v in values)

    async def suggest(
        self,
        prefix: str,
        type_id: str | None = None,
        limit: int | None = None,
    ) -> list[Entity]:
        prefix = (prefix or "").lower()
        matches = [e for e in self._entities if prefix in e.name.lower()]
        matches.sort(key=lambda e: e.name.lower())
        return matches[:limit] if limit else matches

    async def get(self, entity_id: str) -> Entity | None:
        return self._by_id.get(entity_id)
