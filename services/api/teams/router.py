"""Route declarations for the teams domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.teams import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/catalog/teams', 'teams', c.handle_catalog_teams_get, QF.pagination, BF.empty, summary='Team catalog', auth=None)
    router.add('GET', '/api/v1/catalog/teams/{entity_id}', 'teams', c.handle_catalog_teams_entity_id_get, QF.empty, BF.empty, summary='Team catalog entry', auth=None)
    router.add('GET', '/api/v1/teams', 'teams', c.handle_teams_get, QF.text, BF.empty, summary='Teams', auth=None)
    router.add('GET', '/api/v1/teams/{team_id}/hub', 'teams', c.handle_teams_team_id_hub_get, QF.empty, BF.empty, summary='Club hub', auth=None)
    router.add('GET', '/api/v1/hub/teams', 'teams', c.handle_hub_teams_get, QF.pagination, BF.empty, summary='Canonical team search', auth=None)
    router.add('GET', '/api/v1/hub/transfers', 'teams', c.handle_hub_transfers_get, QF.transfer, BF.empty, summary='Transfer market', auth=None)
    router.add('GET', '/api/v1/scouting/teams/{team_id}', 'teams', c.handle_scouting_teams_team_id_get, QF.empty, BF.empty, summary='Team scouting report', auth=None)
