"""Configuration loading and schema.

The service is configured with a single JSON document that registers one or
more providers.  A provider is either *federated* (it fronts an existing
W3C-compatible service) or *native* (it matches against a data source using
a pluggable matching strategy).

The configuration file location is taken from, in order of precedence:

1. the ``DRECON_CONFIG`` environment variable (path to a JSON file),
2. ``config.json`` next to the current working directory,
3. the bundled default (``drecon/data/default_config.json``).

Secrets (API keys) may be supplied via environment variables so they never
need to be committed: for example a TMDB adapter reads ``TMDB_API_KEY`` when
no ``api_key`` is present in the config.
"""

from __future__ import annotations

import json
import os
from importlib import resources
from pathlib import Path
from typing import Any, Literal, Union

from pydantic import BaseModel, Field

from .models import Type


class CacheConfig(BaseModel):
    """In-memory TTL cache settings."""

    enabled: bool = True
    ttl: float = 300.0  # seconds
    maxsize: int = 1000


class MatchingConfig(BaseModel):
    """Matching strategy selection and tuning for a native provider."""

    strategy: str = "fuzzy_name"
    threshold: float = 0.6  # minimum score for match=True (0..1)
    params: dict[str, Any] = Field(default_factory=dict)


class CSVDataSourceConfig(BaseModel):
    """A local CSV/TSV dataset exposed as a data source."""

    type: Literal["csv"] = "csv"
    path: str
    id_column: str = "id"
    name_column: str = "name"
    description_column: str | None = None
    delimiter: str = ","
    encoding: str = "utf-8"
    type_id: str = "Thing"
    type_name: str = "Thing"
    # property id -> {"column": "...", "kind": "str|int|float|list", "separator": ";"}
    columns: dict[str, dict[str, Any]] = Field(default_factory=dict)


class TMDBDataSourceConfig(BaseModel):
    """The TMDB API as a data source for movie reconciliation."""

    type: Literal["tmdb"] = "tmdb"
    api_key: str | None = None
    base_url: str = "https://api.themoviedb.org/3"
    language: str = "en-US"
    timeout: float = 15.0
    type_id: str = "https://schema.org/Movie"
    type_name: str = "Movie"


DataSourceConfig = Union[CSVDataSourceConfig, TMDBDataSourceConfig]


class FederatedProviderConfig(BaseModel):
    """A provider that fronts an existing W3C-compatible service."""

    type: Literal["federated"] = "federated"
    id: str
    name: str | None = None
    endpoint: str
    identifier_space: str | None = None
    schema_space: str | None = None
    timeout: float = 15.0
    headers: dict[str, str] | None = None  # optional auth headers for the remote service


class NativeProviderConfig(BaseModel):
    """A provider that reconciles natively against a data source."""

    type: Literal["native"] = "native"
    id: str
    name: str
    identifier_space: str
    schema_space: str
    view_template: str | None = None
    default_types: list[Type] = Field(default_factory=list)
    datasource: DataSourceConfig
    matching: MatchingConfig = Field(default_factory=MatchingConfig)
    batch_size: int = 50
    candidate_pool_size: int = 50


ProviderConfig = Union[FederatedProviderConfig, NativeProviderConfig]


class Settings(BaseModel):
    """Top-level service configuration."""

    name: str = "Reconciliation Service"
    version: str = "0.1.0"
    documentation: str | None = None
    providers: list[ProviderConfig] = Field(default_factory=list)
    cache: CacheConfig = Field(default_factory=CacheConfig)


def _bundled_default_config() -> Path:
    """Path of the packaged default configuration."""
    return Path(str(resources.files("drecon.data").joinpath("default_config.json")))


def resolve_config_path(explicit: str | Path | None = None) -> Path:
    """Resolve the configuration file to load."""
    env = os.environ.get("DRECON_CONFIG")
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(Path(explicit))
    if env:
        candidates.append(Path(env))
    candidates.append(Path.cwd() / "config.json")
    candidates.append(_bundled_default_config())
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "No configuration file found. Set DRECON_CONFIG or create config.json."
    )


def _resolve_relative(path: str, base: Path) -> str:
    """Resolve a possibly-relative data path against the config file dir."""
    p = Path(path)
    if p.is_absolute():
        return str(p)
    resolved = (base / p).resolve()
    if resolved.exists():
        return str(resolved)
    # Fall back to the packaged data directory (for bundled demo datasets).
    bundled = Path(str(resources.files("drecon.data").joinpath(p.name)))
    if bundled.exists():
        return str(bundled)
    return str(resolved)


def load_settings(path: str | Path | None = None) -> Settings:
    """Load and validate the service configuration."""
    config_path = resolve_config_path(path)
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    settings = Settings.model_validate(raw)

    # Resolve relative data-source paths against the config file location.
    base = config_path.parent
    for provider in settings.providers:
        if isinstance(provider, NativeProviderConfig):
            if isinstance(provider.datasource, CSVDataSourceConfig):
                provider.datasource.path = _resolve_relative(provider.datasource.path, base)

    # Apply environment-variable secrets.
    for provider in settings.providers:
        if isinstance(provider, NativeProviderConfig) and isinstance(
            provider.datasource, TMDBDataSourceConfig
        ):
            if not provider.datasource.api_key:
                provider.datasource.api_key = os.environ.get("TMDB_API_KEY")

    return settings
