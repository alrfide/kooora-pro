"""Versioned controllers for the matches domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_matches_get = compat('/api/v1/matches', 'GET')
handle_calendar_get = compat('/api/v1/calendar', 'GET')
handle_matches_match_id_center_get = compat('/api/v1/matches/{match_id}/center', 'GET')
handle_matches_match_id_centre_get = compat('/api/v1/matches/{match_id}/centre', 'GET')
handle_matches_match_id_h2h_get = compat('/api/v1/matches/{match_id}/h2h', 'GET')
handle_matches_match_id_get = compat('/api/v1/matches/{match_id}', 'GET')
handle_events_get = compat('/api/v1/events', 'GET')
