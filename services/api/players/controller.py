"""Versioned controllers for the players domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_catalog_players_get = compat('/api/v1/catalog/players', 'GET')
handle_catalog_players_entity_id_get = compat('/api/v1/catalog/players/{entity_id}', 'GET')
handle_hub_players_compare_get = compat('/api/v1/hub/players/compare', 'GET')
handle_hub_players_get = compat('/api/v1/hub/players', 'GET')
handle_hub_players_player_id_intelligence_get = compat('/api/v1/hub/players/{player_id}/intelligence', 'GET')
handle_hub_players_player_id_get = compat('/api/v1/hub/players/{player_id}', 'GET')
handle_hub_talent_get = compat('/api/v1/hub/talent', 'GET')
handle_scouting_players_similar_get = compat('/api/v1/scouting/players/similar', 'GET')
handle_scouting_players_get = compat('/api/v1/scouting/players', 'GET')
handle_players_profile_get = compat('/api/v1/players/profile', 'GET')
handle_stats_top_scorers_get = compat('/api/v1/stats/top-scorers', 'GET')
handle_stats_top_assists_get = compat('/api/v1/stats/top-assists', 'GET')
handle_community_players_player_id_ratings_get = compat('/api/v1/community/players/{player_id}/ratings', 'GET')
