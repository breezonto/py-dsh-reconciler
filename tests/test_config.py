"""Tests for configuration loading and secret handling."""

from __future__ import annotations

import json

from drecon.config import (
    CSVDataSourceConfig,
    NativeProviderConfig,
    TMDBDataSourceConfig,
    load_settings,
)


def test_load_settings_resolves_relative_paths(tmp_path):
    movies = tmp_path / "movies.csv"
    movies.write_text("id,title\ntt1,Foo\n", encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "providers": [
                    {
                        "type": "native",
                        "id": "movies",
                        "name": "Movies",
                        "identifier_space": "https://x/",
                        "schema_space": "https://schema.org/Movie",
                        "datasource": {
                            "type": "csv",
                            "path": "movies.csv",
                            "id_column": "id",
                            "name_column": "title",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    settings = load_settings(config)
    provider = settings.providers[0]
    assert isinstance(provider, NativeProviderConfig)
    assert isinstance(provider.datasource, CSVDataSourceConfig)
    assert provider.datasource.path == str(movies)


def test_tmdb_api_key_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("TMDB_API_KEY", "secret-key")
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "providers": [
                    {
                        "type": "native",
                        "id": "tmdb",
                        "name": "TMDB",
                        "identifier_space": "https://x/",
                        "schema_space": "https://schema.org/Movie",
                        "datasource": {"type": "tmdb"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    settings = load_settings(config)
    datasource = settings.providers[0].datasource
    assert isinstance(datasource, TMDBDataSourceConfig)
    assert datasource.api_key == "secret-key"


def test_explicit_key_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv("TMDB_API_KEY", "from-env")
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "providers": [
                    {
                        "type": "native",
                        "id": "tmdb",
                        "name": "TMDB",
                        "identifier_space": "https://x/",
                        "schema_space": "https://schema.org/Movie",
                        "datasource": {"type": "tmdb", "api_key": "from-config"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    settings = load_settings(config)
    assert settings.providers[0].datasource.api_key == "from-config"
