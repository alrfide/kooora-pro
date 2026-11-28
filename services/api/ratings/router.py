"""Route declarations for the ratings domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.ratings import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/ratings/methodology', 'ratings', c.handle_ratings_methodology_get, QF.empty, BF.empty, summary='Rating methodology', auth=None)
    router.add('GET', '/api/v1/ratings/match', 'ratings', c.handle_ratings_match_get, QF.match_ref, BF.empty, summary='Player ratings for a match', auth=None)
    router.add('GET', '/api/v1/ratings/season', 'ratings', c.handle_ratings_season_get, QF.league_ref, BF.empty, summary='Season ratings', auth=None)
    router.add('GET', '/api/v1/ratings/team-of-the-week', 'ratings', c.handle_ratings_team_of_the_week_get, QF.empty, BF.empty, summary='Team of the week', auth=None)
    router.add('GET', '/api/v1/analytics/match', 'ratings', c.handle_analytics_match_get, QF.match_ref, BF.empty, summary='Match analytics', auth=None)
    router.add('GET', '/api/v1/stats/rankings', 'ratings', c.handle_stats_rankings_get, QF.league_ref, BF.empty, summary='Team rankings', auth=None)
    router.add('GET', '/api/v1/predictions/match', 'ratings', c.handle_predictions_match_get, QF.match_ref, BF.empty, summary='Match prediction', auth=None)
    router.add('GET', '/api/v1/predictions/evaluate', 'ratings', c.handle_predictions_evaluate_get, QF.match_ref, BF.empty, summary='Prediction evaluation', auth=None)
    router.add('POST', '/api/v1/community/ratings', 'ratings', c.handle_community_ratings_post, QF.empty, BF.rating, summary='Rate a player', auth='user')
