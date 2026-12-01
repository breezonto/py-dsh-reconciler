"""Shared API-layer dependencies."""

from __future__ import annotations

from fastapi import HTTPException, Request

from ..providers import ReconciliationProvider


def get_provider(request: Request, provider_id: str) -> ReconciliationProvider:
    """Look up a provider by id from the application registry."""
    registry = request.app.state.registry
    try:
        return registry.get(provider_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown provider '{provider_id}'") from None
