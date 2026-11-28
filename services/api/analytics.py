"""Phase 4 (surpass plan): visual analytics + estimated xG.

Built ONLY from facts persisted in Phase 2 — team statistics and named
events. Two red lines from the plan are enforced here:

1. No shot map: the ESPN summary payload carries no shot coordinates
   (verified live across competitions in Phase 4), so no map is drawn.
   A momentum curve is likewise NOT produced: the source has no
   per-minute attack data, and a curve built from goals/cards alone
   would mislead. What is visualised instead is the real event timeline
   and the real team-statistics comparison.
2. The xG figure is an ESTIMATE from shot counts, fitted on our own
   stored matches and published with its measured error in
   docs/XG_MODEL.md. It is labelled "estimated" everywhere and is not
   location-based xG like Opta's.

Model shots-xg-1.0, fitted by services/workers/backtest_xg.py on 164 stored
team-matches (2026-11-27): least squares goals ~ a*SOT + b*off + c*PK
gave a=0.2827, b=-0.001 (shipped clamped to 0.0 — off-target shots add
no estimated value in this sample), c=0.3185. Backtest: MAE 0.765,
RMSE 0.975, R^2 0.339, totals 223.7 estimated vs 231 actual goals.
"""
from __future__ import annotations

from typing import Any

XG_MODEL = 'shots-xg-1.0'
XG_COEF_SOT = 0.2827
XG_COEF_OFF = 0.0
XG_COEF_PK = 0.3185
XG_FIT = {'team_matches': 164, 'mae': 0.765, 'rmse': 0.975,
          'r_squared': 0.339, 'total_estimated': 223.7, 'total_actual': 231}

# (stat name in the ESPN boxscore, display label)
COMPARISON_STATS = [
    ('possessionPct', 'Possession %'),
    ('totalShots', 'Total shots'),
    ('shotsOnTarget', 'Shots on target'),
    ('wonCorners', 'Corners'),
    ('totalPasses', 'Passes'),
    ('accuratePasses', 'Accurate passes'),
    ('foulsCommitted', 'Fouls'),
    ('offsides', 'Offsides'),
    ('saves', 'Saves'),
]


def estimate_xg(shots: int, shots_on_target: int, penalty_shots: int = 0) -> float:
    """Estimated xG from shot counts only (model shots-xg-1.0)."""
    sot = max(0, int(shots_on_target))
    off = max(0, int(shots) - sot)
    pk = max(0, int(penalty_shots))
    return round(XG_COEF_SOT * sot + XG_COEF_OFF * off + XG_COEF_PK * pk, 2)


def _num(stats: dict, name: str) -> float | None:
    raw = stats.get(name)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _team_stats(store, match_id: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in store.source_records('espn', 'statistics'):
        payload = row['payload']
        if str(payload.get('fixture_id') or '') != match_id:
            continue
        stats = {s['name']: s['value'] for s in payload.get('statistics') or []
                 if isinstance(s, dict) and s.get('name')}
        if payload.get('team'):
            out[str(payload['team'])] = stats
    return out


def match_analytics(store, matches_by_id: dict, match_id: str) -> dict | None:
    """Assemble one match's visual analytics from persisted facts only.

    Returns None when the match has no persisted statistics (nothing
    honest to draw)."""
    fixture = matches_by_id.get(match_id)
    if fixture is None:
        return None
    stats_by_team = _team_stats(store, match_id)
    if not stats_by_team:
        return None
    home, away = fixture.get('home'), fixture.get('away')
    home_stats = stats_by_team.get(str(home)) or {}
    away_stats = stats_by_team.get(str(away)) or {}

    comparison = []
    for name, label in COMPARISON_STATS:
        hv, av = _num(home_stats, name), _num(away_stats, name)
        if hv is None and av is None:
            continue
        comparison.append({'stat': name, 'label': label,
                           'home': hv, 'away': av})

    def xg_side(team_stats: dict, goals) -> dict | None:
        shots = _num(team_stats, 'totalShots')
        sot = _num(team_stats, 'shotsOnTarget')
        if shots is None or sot is None:
            return None
        pk = _num(team_stats, 'penaltyKickShots') or 0
        estimate = estimate_xg(int(shots), int(sot), int(pk))
        return {'estimate': estimate, 'goals': goals,
                'difference': None if goals is None else round(goals - estimate, 2),
                'inputs': {'total_shots': int(shots), 'shots_on_target': int(sot),
                           'penalty_shots': int(pk)}}

    timeline = []
    for row in store.source_records('espn', 'event'):
        payload = row['payload']
        if str(payload.get('fixture_id') or payload.get('match_id') or '') != match_id:
            continue
        timeline.append({'minute': payload.get('minute'), 'type': payload.get('type'),
                         'team': payload.get('team'), 'player': payload.get('player'),
                         'assist': payload.get('assist'),
                         'detail': payload.get('detail')})
    timeline.sort(key=lambda e: (e['minute'] is None,
                                 e['minute'] if e['minute'] is not None else 10 ** 6))

    return {
        'match_id': match_id,
        'home': home, 'away': away,
        'comparison': comparison,
        'xg': {'model': XG_MODEL, 'fit': XG_FIT,
               'label': 'Estimated xG (shots model) — not location-based xG',
               'home': xg_side(home_stats, fixture.get('home_score')),
               'away': xg_side(away_stats, fixture.get('away_score'))},
        'timeline': timeline,
        'unavailable': {
            'shot_map': 'The data source supplies no shot coordinates; no map is drawn from invented data.',
            'momentum': 'The data source supplies no per-minute attack data; no momentum curve is fabricated.',
        },
        'source': 'espn-persisted',
    }
