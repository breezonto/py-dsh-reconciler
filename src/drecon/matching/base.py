"""Matching-strategy abstraction.

A matching strategy scores a query against candidate entities and produces
ranked :class:`~drecon.models.Match` results.  Strategies are
domain-specific (or generic); new ones are registered by name and selected
per provider via configuration, so no core code changes are needed.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import Candidate, Entity, Feature, Match, Query


class MatchingStrategy(ABC):
    """Base class for matching strategies.

    Subclasses implement :meth:`score` (a similarity in ``[0, 1]``) and may
    override :meth:`evaluate` to also expose matching features and the fields
    that contributed to the match.  :meth:`match` is final: it scores every
    entity, wraps the results and sorts them by decreasing score.
    """

    name: str = "base"

    def __init__(self, threshold: float = 0.6, **params: Any) -> None:
        self.threshold = threshold
        self.params = params
        self.configure(params)

    def configure(self, params: dict[str, Any]) -> None:
        """Hook for subclasses to read extra parameters."""

    @abstractmethod
    def score(self, query: Query, entity: Entity) -> float:
        """Return the similarity between ``query`` and ``entity`` in ``[0, 1]``."""

    def evaluate(self, query: Query, entity: Entity) -> tuple[float, list[Feature], dict[str, Any]]:
        """Return ``(score, features, matched_fields)`` for one entity."""
        score = self.score(query, entity)
        return score, [Feature(id=self.name, value=round(score, 5))], {}

    def match(self, query: Query, entities: list[Entity]) -> list[Match]:
        matches: list[Match] = []
        for entity in entities:
            score, features, matched = self.evaluate(query, entity)
            score = min(1.0, max(0.0, score))
            candidate = Candidate(
                id=entity.id,
                name=entity.name,
                description=entity.description,
                type=entity.type,
                score=round(score, 5),
                features=features,
                match=score >= self.threshold,
            )
            matches.append(
                Match(
                    candidate=candidate,
                    entity=entity,
                    matched_fields=matched,
                )
            )
        matches.sort(key=lambda m: m.candidate.score, reverse=True)
        return matches
