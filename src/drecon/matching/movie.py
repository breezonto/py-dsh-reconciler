"""Domain-specific movie matching strategy.

Demonstrates a strategy tailored to a particular domain: it weights title
similarity against release-year agreement, normalising titles (stripping
leading articles and punctuation) before comparing them.
"""

from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz

from ..models import Entity, Feature, Query
from .base import MatchingStrategy


class MovieMatchingStrategy(MatchingStrategy):
    """Matches movies by title + release year.

    Parameters (config ``params``):
        * ``title_weight`` / ``year_weight`` — relative weights when both a
          title and a year are available (defaults 0.7 / 0.3).
    """

    name = "movie"

    def configure(self, params: dict[str, Any]) -> None:
        self.title_weight = float(params.get("title_weight", 0.7))
        self.year_weight = float(params.get("year_weight", 0.3))

    def evaluate(self, query: Query, entity: Entity) -> tuple[float, list[Feature], dict[str, Any]]:
        features: list[Feature] = []
        matched: dict[str, Any] = {}
        components: list[tuple[float, float]] = []

        if query.query_text:
            title_score = self._title_similarity(query.query_text, entity.name)
            components.append((title_score, self.title_weight))
            features.append(Feature(id="title_similarity", value=round(title_score, 5)))
            matched["title"] = entity.name

        year_score = self._year_score(query, entity)
        if year_score is not None:
            components.append((year_score, self.year_weight))
            features.append(Feature(id="year_match", value=bool(year_score)))

        if not components:
            return 0.0, features, matched

        total_weight = sum(weight for _, weight in components)
        score = sum(value * weight for value, weight in components) / total_weight
        return score, features, matched

    def score(self, query: Query, entity: Entity) -> float:
        return self.evaluate(query, entity)[0]

    def _title_similarity(self, query_text: str, name: str) -> float:
        q = _normalize_title(query_text)
        n = _normalize_title(name)
        if not q or not n:
            return 0.0
        if q == n:
            return 1.0
        wr = fuzz.WRatio(q, n) / 100.0
        pr = fuzz.partial_ratio(q, n) / 100.0
        return max(wr, pr * 0.95)

    def _year_score(self, query: Query, entity: Entity) -> float | None:
        query_year = _extract_year(query)
        entity_year = _extract_year(entity)
        if query_year is None or entity_year is None:
            return None
        return 1.0 if query_year == entity_year else 0.0


def _extract_year(obj: Any) -> int | None:
    if isinstance(obj, Query):
        for constraint in obj.properties:
            if constraint.pid in {"year", "release_year"}:
                values = constraint.v if isinstance(constraint.v, list) else [constraint.v]
                for value in values:
                    try:
                        return int(value)
                    except (TypeError, ValueError):
                        continue
        return None
    if isinstance(obj, Entity):
        for value in obj.properties.get("year", []) or []:
            try:
                return int(value)
            except (TypeError, ValueError):
                continue
        return None
    return None


def _normalize_title(text: str) -> str:
    text = re.sub(r"[^\w\s]", "", text).strip().lower()
    text = re.sub(r"\s+", " ", text)
    for prefix in ("the ", "a ", "an "):
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    return text
