"""KOOORA PRO ratings domain (Phase 3).

Phase 10 fix: this package used to shadow the published ratings engine
(``services/api/ratings.py``), so every ``from services.api import ratings``
consumer — the gateway's deep-link SEO pages, newsroom reports and the
versioned ratings controllers — resolved to an empty package and crashed at
runtime. The implementation now lives in ``ratings_engine`` and is re-exported
here: legacy callers keep working while the domain submodules (router,
controller, service, repository) stay where Phase 3 placed them.

Verification guard: ``tests/unit/test_phase10_seo.py`` asserts that every
symbol the gateway/newsroom/workers import is present on this package.
"""
from __future__ import annotations

from services.api.ratings_engine import (
    MAX_RATING,
    MIN_RATING,
    SOURCE,
    VERSION,
    WEIGHTS,
    match_ratings,
    methodology,
    position_group,
    season_ratings,
    team_of_the_week,
)

__all__ = [
    "MAX_RATING", "MIN_RATING", "SOURCE", "VERSION", "WEIGHTS",
    "match_ratings", "methodology", "position_group", "season_ratings",
    "team_of_the_week",
]
