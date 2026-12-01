"""Data-source adapters package."""

from .base import DataSource
from .csv_source import CSVDataSource
from .factory import build_datasource
from .tmdb_source import TMDBDataSource

__all__ = ["DataSource", "CSVDataSource", "TMDBDataSource", "build_datasource"]
