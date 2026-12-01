"""Matching-strategy registry."""

from __future__ import annotations

from typing import Callable

from ..config import MatchingConfig
from .base import MatchingStrategy
from .fuzzy import FuzzyNameStrategy
from .movie import MovieMatchingStrategy

_REGISTRY: dict[str, type[MatchingStrategy]] = {
    FuzzyNameStrategy.name: FuzzyNameStrategy,
    MovieMatchingStrategy.name: MovieMatchingStrategy,
}


def register(name: str) -> Callable[[type[MatchingStrategy]], type[MatchingStrategy]]:
    """Decorator to register a new matching strategy by name."""

    def decorator(cls: type[MatchingStrategy]) -> type[MatchingStrategy]:
        _REGISTRY[name] = cls
        return cls

    return decorator


def get_strategy_class(name: str) -> type[MatchingStrategy]:
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(
            f"Unknown matching strategy '{name}'. Available: {sorted(_REGISTRY)}"
        ) from None


def build_strategy(config: MatchingConfig) -> MatchingStrategy:
    """Instantiate a matching strategy from its configuration."""
    cls = get_strategy_class(config.strategy)
    return cls(threshold=config.threshold, **config.params)


def available_strategies() -> list[str]:
    return sorted(_REGISTRY)
