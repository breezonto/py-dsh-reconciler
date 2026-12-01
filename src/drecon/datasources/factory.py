"""Data-source adapter construction from configuration."""

from __future__ import annotations

from ..config import CSVDataSourceConfig, DataSourceConfig, TMDBDataSourceConfig
from .base import DataSource
from .csv_source import CSVDataSource
from .tmdb_source import TMDBDataSource


def build_datasource(config: DataSourceConfig, source_id: str | None = None) -> DataSource:
    """Instantiate a data source from its configuration."""
    if isinstance(config, CSVDataSourceConfig):
        return CSVDataSource(
            id=source_id or "csv",
            name=config.type,
            path=config.path,
            type_id=config.type_id,
            type_name=config.type_name,
            id_column=config.id_column,
            name_column=config.name_column,
            description_column=config.description_column,
            delimiter=config.delimiter,
            encoding=config.encoding,
            columns=config.columns,
        )
    if isinstance(config, TMDBDataSourceConfig):
        return TMDBDataSource(
            id=source_id or "tmdb",
            name=config.type,
            api_key=config.api_key,
            base_url=config.base_url,
            language=config.language,
            timeout=config.timeout,
            type_id=config.type_id,
            type_name=config.type_name,
        )
    raise ValueError(f"Unsupported data source config: {config!r}")  # pragma: no cover
