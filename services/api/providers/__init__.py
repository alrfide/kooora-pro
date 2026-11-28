"""Live data providers for KOOORA PRO (stdlib-only implementations).

Iteration 53: multi-provider layer — see base.REGISTRY for each
provider's domain of responsibility, identity.py for the canonical
de-duplication keys and merge rules, and docs/PROVIDERS.md.
Phase 2 adds the football.json historical backbone and the
token-gated football-data.org skeleton.
"""
from services.api.providers.base import FIELD_PRIORITY, REGISTRY, ProviderSpec, provider_rank, providers_for
from services.api.providers.registry import SEED_SOURCE, configured, describe, fallback, selection

# Note: provider submodules are intentionally NOT imported eagerly here.
# Workers put ``services/api`` on sys.path before importing ``server``; an
# eager ``football_data`` import would load ``urllib.request`` and Python
# would resolve stdlib ``http.client`` to this package's ``http/`` directory
# instead. ``from services.api.providers import football_json`` still works
# through Python's normal submodule import machinery.

__all__ = ['FIELD_PRIORITY', 'REGISTRY', 'SEED_SOURCE', 'ProviderSpec',
           'configured', 'describe', 'fallback', 'provider_rank',
           'providers_for', 'selection']
