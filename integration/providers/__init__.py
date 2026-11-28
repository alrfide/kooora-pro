"""Live data providers for KOOORA PRO (stdlib-only implementations).

Iteration 53: multi-provider layer — see base.REGISTRY for each
provider's domain of responsibility, identity.py for the canonical
de-duplication keys and merge rules, and docs/PROVIDERS.md.
"""
from integration.providers.base import FIELD_PRIORITY, REGISTRY, ProviderSpec, provider_rank, providers_for

__all__ = ['FIELD_PRIORITY', 'REGISTRY', 'ProviderSpec', 'provider_rank', 'providers_for']
