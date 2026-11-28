"""Versioned controllers for the teams domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_catalog_teams_get = compat('/api/v1/catalog/teams', 'GET')
handle_catalog_teams_entity_id_get = compat('/api/v1/catalog/teams/{entity_id}', 'GET')
handle_teams_get = compat('/api/v1/teams', 'GET')
handle_teams_team_id_hub_get = compat('/api/v1/teams/{team_id}/hub', 'GET')
handle_hub_teams_get = compat('/api/v1/hub/teams', 'GET')
handle_hub_transfers_get = compat('/api/v1/hub/transfers', 'GET')
handle_scouting_teams_team_id_get = compat('/api/v1/scouting/teams/{team_id}', 'GET')
