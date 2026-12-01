"""Provider registry and construction from configuration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..config import Settings
from .base import ReconciliationProvider

if TYPE_CHECKING:  # pragma: no cover - import-time type checking only
    pass


class ProviderRegistry:
    """An ordered registry of providers, keyed by provider id."""

    def __init__(self) -> None:
        self._providers: dict[str, ReconciliationProvider] = {}

    def register(self, provider: ReconciliationProvider) -> None:
        if provider.id in self._providers:
            raise ValueError(f"Provider '{provider.id}' is already registered")
        self._providers[provider.id] = provider

    def get(self, provider_id: str) -> ReconciliationProvider:
        try:
            return self._providers[provider_id]
        except KeyError:
            raise KeyError(f"Unknown provider '{provider_id}'") from None

    def list(self) -> list[ReconciliationProvider]:
        return list(self._providers.values())

    def ids(self) -> list[str]:
        return list(self._providers.keys())

    def __contains__(self, provider_id: str) -> bool:
        return provider_id in self._providers

    def __len__(self) -> int:
        return len(self._providers)

    def __iter__(self):
        return iter(self._providers.values())

    async def close(self) -> None:
        for provider in self._providers.values():
            await provider.close()


async def build_registry(settings: Settings) -> ProviderRegistry:
    """Construct and populate a provider registry from settings.

    Imports the concrete provider classes lazily so that optional mechanisms
    (e.g. TMDB) are only imported when they are actually configured.
    """
    from ..cache import TTLCache
    from ..config import FederatedProviderConfig, NativeProviderConfig
    from .federated import FederatedProvider
    from .native import NativeProvider

    cache = None
    if settings.cache.enabled:
        cache = TTLCache(ttl=settings.cache.ttl, maxsize=settings.cache.maxsize)

    registry = ProviderRegistry()
    for provider_config in settings.providers:
        if isinstance(provider_config, FederatedProviderConfig):
            registry.register(await FederatedProvider.from_config(provider_config, cache=cache))
        elif isinstance(provider_config, NativeProviderConfig):
            registry.register(await NativeProvider.from_config(provider_config, cache=cache))
        else:  # pragma: no cover - defensive
            raise ValueError(f"Unsupported provider config: {provider_config!r}")
    return registry
