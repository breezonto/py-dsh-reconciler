"""Tests for the provider registry and registry construction."""

from __future__ import annotations

import pytest

from drecon.config import CSVDataSourceConfig, NativeProviderConfig, Settings
from drecon.providers import ProviderRegistry, build_registry


class _Stub:
    def __init__(self, id: str) -> None:
        self.id = id

    async def close(self) -> None:
        pass


async def test_build_registry_from_settings(tmp_path):
    movies = tmp_path / "movies.csv"
    movies.write_text("id,title\ntt1,Foo\n", encoding="utf-8")
    settings = Settings(
        providers=[
            NativeProviderConfig(
                id="movies",
                name="Movies",
                identifier_space="https://x/",
                schema_space="https://schema.org/Movie",
                datasource=CSVDataSourceConfig(
                    path=str(movies), id_column="id", name_column="title",
                    type_id="https://schema.org/Movie", type_name="Movie",
                ),
            )
        ]
    )
    registry = await build_registry(settings)
    assert "movies" in registry
    assert registry.get("movies").mechanism == "native"
    await registry.close()


def test_register_duplicate_raises():
    registry = ProviderRegistry()
    registry.register(_Stub("a"))
    with pytest.raises(ValueError):
        registry.register(_Stub("a"))


def test_get_unknown_raises():
    registry = ProviderRegistry()
    with pytest.raises(KeyError):
        registry.get("nope")
