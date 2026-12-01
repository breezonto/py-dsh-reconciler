"""Matching strategies package."""

from .base import MatchingStrategy
from .fuzzy import FuzzyNameStrategy
from .movie import MovieMatchingStrategy
from .registry import available_strategies, build_strategy, get_strategy_class, register

__all__ = [
    "MatchingStrategy",
    "FuzzyNameStrategy",
    "MovieMatchingStrategy",
    "available_strategies",
    "build_strategy",
    "get_strategy_class",
    "register",
]
