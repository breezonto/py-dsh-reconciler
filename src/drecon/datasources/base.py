"""Data-source adapter abstraction.

A data source yields :class:`~drecon.models.Entity` records to a native
provider.  Adapters encapsulate where the data lives (a local CSV file, the
TMDB API, a database, a SPARQL endpoint, ...) and how to retrieve candidates
from it.  Adding a new source means implementing this interface — no core
code changes are required.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import Entity, Property, Type


class DataSource(ABC):
    """Base class for data-source adapters."""

    def __init__(
        self,
        id: str,
        name: str,
        type_id: str,
        type_name: str,
    ) -> None:
        self.id = id
        self.name = name
        self.entity_type = Type(id=type_id, name=type_name)

    @abstractmethod
    async def load(self) -> None:
        """Load/prepare the data source (e.g. read files, fetch metadata)."""

    @abstractmethod
    async def search(
        self,
        query: str,
        type_id: str | None = None,
        limit: int | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[Entity]:
        """Retrieve candidate entities for a reconciliation query.

        ``filters`` carries optional extra constraints derived from the query
        properties (e.g. ``{"year": 1994}``); adapters may use or ignore them.
        """

    @abstractmethod
    async def get(self, entity_id: str) -> Entity | None:
        """Return a single entity by id, or ``None``."""

    async def all(self) -> list[Entity]:
        """Return the full dataset (not supported by every source)."""
        return []

    def properties(self) -> list[Property]:
        """Return the properties this source can populate on entities."""
        return []

    async def suggest(
        self,
        prefix: str,
        type_id: str | None = None,
        limit: int | None = None,
    ) -> list[Entity]:
        """Return entities for auto-completion (defaults to ``search``)."""
        return await self.search(prefix, type_id=type_id, limit=limit)

    async def close(self) -> None:
        """Release resources held by the adapter."""
