"""Generic fuzzy name-matching strategy."""

from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz

from ..models import Entity, Feature, Query
from .base import MatchingStrategy


def _normalize(text: str) -> str:
    return re.sub(r"[^\w\s]", "", text).strip().lower()


class FuzzyNameStrategy(MatchingStrategy):
    """Scores by fuzzy name similarity plus optional type/property agreement.

    Parameters (config ``params``):
        * ``name_weight``, ``type_weight``, ``property_weight`` — relative
          weights of the three signals (defaults 0.75 / 0.1 / 0.15).
    """

    name = "fuzzy_name"

    def configure(self, params: dict[str, Any]) -> None:
        self.name_weight = float(params.get("name_weight", 0.75))
        self.type_weight = float(params.get("type_weight", 0.1))
        self.property_weight = float(params.get("property_weight", 0.15))

    def evaluate(self, query: Query, entity: Entity) -> tuple[float, list[Feature], dict[str, Any]]:
        components: list[tuple[float, float]] = []
        features: list[Feature] = []
        matched: dict[str, Any] = {}

        if query.query_text:
            name_score = self._name_similarity(query.query_text, entity.name)
            components.append((name_score, self.name_weight))
            features.append(Feature(id="name_similarity", value=round(name_score, 5)))
            matched["name"] = entity.name

        type_ids = query.type_ids()
        if type_ids:
            type_score = 1.0 if self._type_matches(type_ids, entity) else 0.0
            components.append((type_score, self.type_weight))
            features.append(Feature(id="type_match", value=bool(type_score)))

        if query.properties:
            prop_score = self._property_score(query, entity, features, matched)
            components.append((prop_score, self.property_weight))

        if not components:
            return 0.0, features, matched

        total_weight = sum(weight for _, weight in components)
        score = sum(value * weight for value, weight in components) / total_weight
        return score, features, matched

    def score(self, query: Query, entity: Entity) -> float:
        return self.evaluate(query, entity)[0]

    def _name_similarity(self, query_text: str, name: str) -> float:
        query_norm = _normalize(query_text)
        name_norm = _normalize(name)
        if not query_norm or not name_norm:
            return 0.0
        if query_norm == name_norm:
            return 1.0
        wr = fuzz.WRatio(query_norm, name_norm) / 100.0
        pr = fuzz.partial_ratio(query_norm, name_norm) / 100.0
        return max(wr, pr * 0.95)

    def _type_matches(self, type_ids: list[str], entity: Entity) -> bool:
        entity_type_ids = {t.id for t in entity.type}
        entity_type_names = {t.name.lower() for t in entity.type}
        return any(
            tid in entity_type_ids or tid.lower() in entity_type_names for tid in type_ids
        )

    def _property_score(
        self,
        query: Query,
        entity: Entity,
        features: list[Feature],
        matched: dict[str, Any],
    ) -> float:
        total = len(query.properties)
        hits = 0
        for constraint in query.properties:
            actual = entity.properties.get(constraint.pid, [])
            if _constraint_matches(constraint.v, actual):
                hits += 1
                matched[constraint.pid] = actual
        score = hits / total
        features.append(Feature(id="property_match", value=round(score, 5)))
        return score


def _constraint_matches(expected: Any, actual: list[Any]) -> bool:
    if not actual:
        return False
    expected_values = expected if isinstance(expected, list) else [expected]
    for exp in expected_values:
        if any(_value_matches(exp, act) for act in actual):
            return True
    return False


def _value_matches(expected: Any, actual: Any) -> bool:
    if isinstance(expected, str) and isinstance(actual, str):
        if expected == actual:
            return True
        if expected.endswith("*") and actual.startswith(expected[:-1]):
            return True
        return fuzz.ratio(_normalize(expected), _normalize(actual)) >= 80
    if type(expected) is type(actual):
        return expected == actual
    return str(expected) == str(actual)
