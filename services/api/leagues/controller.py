"""Versioned controllers for the leagues domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_catalog_leagues_get = compat('/api/v1/catalog/leagues', 'GET')
handle_catalog_leagues_entity_id_get = compat('/api/v1/catalog/leagues/{entity_id}', 'GET')
handle_leagues_get = compat('/api/v1/leagues', 'GET')
handle_stats_standings_get = compat('/api/v1/stats/standings', 'GET')
handle_hub_leagues_get = compat('/api/v1/hub/leagues', 'GET')
