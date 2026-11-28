"""Versioned controllers for the ratings domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_ratings_methodology_get = compat('/api/v1/ratings/methodology', 'GET')
handle_ratings_match_get = compat('/api/v1/ratings/match', 'GET')
handle_ratings_season_get = compat('/api/v1/ratings/season', 'GET')
handle_ratings_team_of_the_week_get = compat('/api/v1/ratings/team-of-the-week', 'GET')
handle_analytics_match_get = compat('/api/v1/analytics/match', 'GET')
handle_stats_rankings_get = compat('/api/v1/stats/rankings', 'GET')
handle_predictions_match_get = compat('/api/v1/predictions/match', 'GET')
handle_predictions_evaluate_get = compat('/api/v1/predictions/evaluate', 'GET')
handle_community_ratings_post = compat('/api/v1/community/ratings', 'POST')
