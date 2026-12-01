"""Unit tests for matching strategies."""

from __future__ import annotations

from drecon.matching import FuzzyNameStrategy, MovieMatchingStrategy
from drecon.models import Entity, PropertyConstraint, Query


def _entity(name: str, year: int | None = None, type_id: str = "https://schema.org/Movie") -> Entity:
    properties = {"year": [year]} if year is not None else {}
    return Entity(
        id=name,
        name=name,
        type=[{"id": type_id, "name": "Movie"}],
        properties=properties,
    )


def test_fuzzy_exact_match():
    strategy = FuzzyNameStrategy(threshold=0.8)
    assert strategy.score(Query(query="Inception"), _entity("Inception")) == 1.0


def test_fuzzy_typo_is_lower_but_positive():
    strategy = FuzzyNameStrategy(threshold=0.8)
    score = strategy.score(Query(query="Incepton"), _entity("Inception"))
    assert 0.0 < score < 1.0


def test_fuzzy_type_mismatch_penalised():
    strategy = FuzzyNameStrategy(threshold=0.8)
    exact = strategy.score(Query(query="Inception"), _entity("Inception"))
    mismatched = strategy.score(
        Query(query="Inception", type="Person"), _entity("Inception", type_id="https://schema.org/Movie")
    )
    assert mismatched < exact


def test_fuzzy_property_constraint():
    strategy = FuzzyNameStrategy(threshold=0.8)
    query = Query(query="Inception", properties=[PropertyConstraint(pid="year", v=2010)])
    good = strategy.score(query, _entity("Inception", year=2010))
    bad = strategy.score(query, _entity("Inception", year=2009))
    assert good > bad


def test_movie_year_match_and_mismatch():
    strategy = MovieMatchingStrategy(threshold=0.8)
    query = Query(query="Inception", properties=[PropertyConstraint(pid="year", v=2010)])
    assert strategy.score(query, _entity("Inception", year=2010)) == 1.0
    assert strategy.score(query, _entity("Inception", year=2009)) < 1.0


def test_movie_ignores_leading_article():
    strategy = MovieMatchingStrategy(threshold=0.8)
    assert strategy.score(Query(query="The Dark Knight"), _entity("Dark Knight")) == 1.0


def test_match_sorts_and_sets_flag():
    strategy = FuzzyNameStrategy(threshold=0.8)
    query = Query(query="Inception")
    matches = strategy.match(query, [_entity("Pulp Fiction"), _entity("Inception")])
    assert matches[0].candidate.id == "Inception"
    assert matches[0].candidate.match is True
    assert matches[0].matched_fields["name"] == "Inception"
