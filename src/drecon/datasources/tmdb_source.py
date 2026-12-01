"""The Movie Database (TMDB) API adapter.

Uses the public TMDB REST API as a data source for movie reconciliation.  An
API key is required (``api_key`` in config or the ``TMDB_API_KEY`` env var).
The adapter respects TMDB's rate limits with a small inter-request throttle
and honours the ``year`` filter from reconciliation query properties.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from ..models import Entity, Property
from .base import DataSource


class TMDBDataSource(DataSource):
    """Movie data source backed by the TMDB API."""

    def __init__(
        self,
        id: str,
        name: str,
        api_key: str | None = None,
        base_url: str = "https://api.themoviedb.org/3",
        language: str = "en-US",
        timeout: float = 15.0,
        type_id: str = "https://schema.org/Movie",
        type_name: str = "Movie",
        min_interval: float = 0.1,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(id, name, type_id, type_name)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.language = language
        self.timeout = timeout
        self.min_interval = min_interval
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._genres: dict[int, str] = {}
        self._last_request = 0.0
        self._lock = asyncio.Lock()

    async def load(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=self.timeout, follow_redirects=True, transport=self._transport
        )
        # Best-effort genre name resolution (not required for search).
        try:
            data = await self._get("/genre/movie/list")
            self._genres = {g["id"]: g["name"] for g in data.get("genres", [])}
        except Exception:
            self._genres = {}

    async def _throttle(self) -> None:
        async with self._lock:
            elapsed = time.monotonic() - self._last_request
            wait = self.min_interval - elapsed
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._client is None:
            raise RuntimeError("TMDB data source is not loaded")
        if not self.api_key:
            raise RuntimeError("TMDB api_key is not configured")
        query = dict(params or {})
        query["api_key"] = self.api_key
        query["language"] = self.language
        await self._throttle()
        response = await self._client.get(f"{self.base_url}{path}", params=query)
        response.raise_for_status()
        return response.json()

    async def search(
        self,
        query: str,
        type_id: str | None = None,
        limit: int | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[Entity]:
        if not (query or "").strip():
            return []
        params: dict[str, Any] = {"query": query.strip()}
        filters = filters or {}
        year = filters.get("year") or filters.get("release_year")
        if year is not None:
            params["year"] = int(year)
        data = await self._get("/search/movie", params=params)
        movies = data.get("results", [])
        entities = [self._map(m) for m in movies]
        if limit:
            entities = entities[:limit]
        return entities

    async def get(self, entity_id: str) -> Entity | None:
        try:
            data = await self._get(f"/movie/{entity_id}")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise
        return self._map(data)

    def _map(self, movie: dict[str, Any]) -> Entity:
        movie_id = str(movie["id"])
        properties: dict[str, list[Any]] = {}
        release_date = movie.get("release_date")
        if release_date:
            properties["release_date"] = [release_date]
            try:
                properties["year"] = [int(release_date[:4])]
            except ValueError:
                pass
        if movie.get("overview"):
            properties["overview"] = [movie["overview"]]
        if movie.get("vote_average") is not None:
            properties["vote_average"] = [float(movie["vote_average"])]
        if movie.get("runtime"):
            properties["runtime"] = [int(movie["runtime"])]
        genres: list[str] = []
        for gid in movie.get("genres", []) or []:
            genres.append(gid["name"] if isinstance(gid, dict) else self._genres.get(gid))
        if not genres:
            for gid in movie.get("genre_ids", []) or []:
                genres.append(self._genres.get(gid, str(gid)))
        if genres:
            properties["genre"] = genres
        return Entity(
            id=movie_id,
            name=movie.get("title") or movie.get("name") or movie_id,
            description=movie.get("overview"),
            type=[self.entity_type],
            properties=properties,
            source=self.id,
        )

    async def suggest(
        self,
        prefix: str,
        type_id: str | None = None,
        limit: int | None = None,
    ) -> list[Entity]:
        return await self.search(prefix, type_id=type_id, limit=limit)

    def properties(self) -> list[Property]:
        return [
            Property(id="year", name="Release year"),
            Property(id="release_date", name="Release date"),
            Property(id="genre", name="Genres"),
            Property(id="vote_average", name="Vote average"),
            Property(id="runtime", name="Runtime (minutes)"),
            Property(id="overview", name="Overview"),
        ]

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
