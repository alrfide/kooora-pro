"""Route declarations for the players domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.players import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/catalog/players', 'players', c.handle_catalog_players_get, QF.pagination, BF.empty, summary='Player catalog', auth=None)
    router.add('GET', '/api/v1/catalog/players/{entity_id}', 'players', c.handle_catalog_players_entity_id_get, QF.empty, BF.empty, summary='Player catalog entry', auth=None)
    router.add('GET', '/api/v1/hub/players/compare', 'players', c.handle_hub_players_compare_get, QF.compare, BF.empty, summary='Compare players', auth=None)
    router.add('GET', '/api/v1/hub/players', 'players', c.handle_hub_players_get, QF.pagination, BF.empty, summary='Canonical player search', auth=None)
    router.add('GET', '/api/v1/hub/players/{player_id}/intelligence', 'players', c.handle_hub_players_player_id_intelligence_get, QF.empty, BF.empty, summary='Player intelligence', auth=None)
    router.add('GET', '/api/v1/hub/players/{player_id}', 'players', c.handle_hub_players_player_id_get, QF.empty, BF.empty, summary='Player profile', auth=None)
    router.add('GET', '/api/v1/hub/talent', 'players', c.handle_hub_talent_get, QF.pagination, BF.empty, summary='Talent search', auth=None)
    router.add('GET', '/api/v1/scouting/players/similar', 'players', c.handle_scouting_players_similar_get, QF.player_ref, BF.empty, summary='Similar players', auth=None)
    router.add('GET', '/api/v1/scouting/players', 'players', c.handle_scouting_players_get, QF.player_ref, BF.empty, summary='Player scouting list', auth=None)
    router.add('GET', '/api/v1/players/profile', 'players', c.handle_players_profile_get, QF.player_ref, BF.empty, summary='Player profile by query', auth=None)
    router.add('GET', '/api/v1/stats/top-scorers', 'players', c.handle_stats_top_scorers_get, QF.league_ref, BF.empty, summary='Top scorers', auth=None)
    router.add('GET', '/api/v1/stats/top-assists', 'players', c.handle_stats_top_assists_get, QF.league_ref, BF.empty, summary='Top assists', auth=None)
    router.add('GET', '/api/v1/community/players/{player_id}/ratings', 'players', c.handle_community_players_player_id_ratings_get, QF.empty, BF.empty, summary='Fan player ratings', auth=None)
