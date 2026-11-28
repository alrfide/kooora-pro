"""Register every domain's versioned routes in one deterministic order.

Importing this module is the only side effect needed to build the v1 router.
Order matters for path templates: concrete routes are registered before their
parameterised siblings (e.g. ``/hub/players/compare`` before
``/hub/players/{player_id}``).
"""
from services.api.http.router import ROUTER

from services.api.system import router as system_router
from services.api.matches import router as matches_router
from services.api.leagues import router as leagues_router
from services.api.teams import router as teams_router
from services.api.players import router as players_router
from services.api.news import router as news_router
from services.api.community import router as community_router
from services.api.ratings import router as ratings_router
from services.api.auth import router as auth_router
from services.api.admin import router as admin_router

for _router in (system_router, matches_router, leagues_router, teams_router,
                players_router, news_router, community_router, ratings_router,
                auth_router, admin_router):
    _router.register(ROUTER)

__all__ = ["ROUTER"]
