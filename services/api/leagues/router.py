"""Route declarations for the leagues domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.leagues import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/catalog/leagues', 'leagues', c.handle_catalog_leagues_get, QF.pagination, BF.empty, summary='League catalog', auth=None)
    router.add('GET', '/api/v1/catalog/leagues/{entity_id}', 'leagues', c.handle_catalog_leagues_entity_id_get, QF.empty, BF.empty, summary='League catalog entry', auth=None)
    router.add('GET', '/api/v1/leagues', 'leagues', c.handle_leagues_get, QF.empty, BF.empty, summary='Leagues represented in fixtures', auth=None)
    router.add('GET', '/api/v1/stats/standings', 'leagues', c.handle_stats_standings_get, QF.league_ref, BF.empty, summary='League standings', auth=None)
    router.add('GET', '/api/v1/hub/leagues', 'leagues', c.handle_hub_leagues_get, QF.pagination, BF.empty, summary='Canonical league search', auth=None)
