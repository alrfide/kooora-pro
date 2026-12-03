"""Route declarations for the matches domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.matches import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/matches', 'matches', c.handle_matches_get, QF.match_list, BF.empty, summary='Fixture list with filters', auth=None)
    router.add('GET', '/api/v1/calendar', 'matches', c.handle_calendar_get, QF.calendar, BF.empty, summary='Date-range fixture calendar', auth=None)
    router.add('GET', '/api/v1/matches/{match_id}/center', 'matches', c.handle_matches_match_id_center_get, QF.empty, BF.empty, summary='Match centre', auth=None)
    router.add('GET', '/api/v1/matches/{match_id}/centre', 'matches', c.handle_matches_match_id_centre_get, QF.empty, BF.empty, summary='Match centre (British spelling)', auth=None)
    router.add('GET', '/api/v1/matches/{match_id}/h2h', 'matches', c.handle_matches_match_id_h2h_get, QF.empty, BF.empty, summary='Head-to-head summary', auth=None)
    router.add('GET', '/api/v1/matches/{match_id}', 'matches', c.handle_matches_match_id_get, QF.empty, BF.empty, summary='Match detail', auth=None)
    router.add('GET', '/api/v1/events', 'matches', c.handle_events_get, QF.match_ref, BF.empty, summary='Match events', auth=None)
