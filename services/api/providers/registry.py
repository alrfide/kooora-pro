"""Capability-aware selection over the provider registry.

``base.REGISTRY`` records what each provider *can* do. This module decides
which of those providers are usable in the current environment, without
performing any network call. The preferred live provider from ``DATA_PROVIDER``
is ranked first, but a key-requiring provider is never selected without its
key. The deterministic seed catalog is the offline fallback.
"""
from __future__ import annotations

import os
from typing import Mapping

from services.api.providers.base import REGISTRY, providers_for

SEED_SOURCE = "seed"


def configured(name: str, environ: Mapping[str, str] | None = None) -> bool:
    """True when provider credentials (if any) are present in the environment."""
    source = os.environ if environ is None else environ
    spec = REGISTRY.get(name)
    if spec is None:
        return False
    if not spec.requires_key:
        return True
    if name == "api-football":
        return bool(str(source.get("APIFOOTBALL_KEY", "")).strip())
    if name == "football-data":
        return bool(str(source.get("FOOTBALL_DATA_TOKEN", "")).strip())
    return False


def selection(domain: str, environ: Mapping[str, str] | None = None) -> list[str]:
    """Ordered, credential-filtered providers for a domain."""
    source = os.environ if environ is None else environ
    preferred = str(source.get("DATA_PROVIDER", "")).strip().lower()
    names = [name for name in providers_for(domain) if configured(name, source)]
    return sorted(names, key=lambda name: (0 if name == preferred else 1, name))


def describe(environ: Mapping[str, str] | None = None) -> list[dict]:
    """Secret-free provider inventory for diagnostics and docs."""
    source = os.environ if environ is None else environ
    return [{"name": name,
             "domains": list(spec.domains),
             "capabilities": sorted(spec.capabilities),
             "requires_key": spec.requires_key,
             "configured": configured(name, source),
             "notes": spec.notes}
            for name, spec in REGISTRY.items()]


def fallback(domain: str, environ: Mapping[str, str] | None = None) -> str:
    """Return the preferred usable provider, or the seed source offline."""
    selected = selection(domain, environ)
    return selected[0] if selected else SEED_SOURCE
