"""Phase 10 (surpass plan): social launch pack.

Per-league Arabic post templates that auto-fill ONLY from the
platform's stored records (fixtures, results, Phase 3 ratings, tables
computed from stored final results). The builders return ready-to-post
texts; nothing is posted anywhere — there are no platform accounts in
this phase, the pack is copy, ready for a human to publish.

The same templates are documented for editors in docs/LAUNCH.md
(section "Per-league Arabic social templates (Phase 10)").
"""
from __future__ import annotations

import re
from typing import Any

from services.api import seo_pages

FINAL_STATUSES = {'FT', 'AET', 'PEN'}

# Editorial hashtags per league (editorial copy, not data). Keyed by the
# platform's league-name slug; unknown leagues get the brand tags only.
LEAGUE_TAGS = {
    'premier-league': '#الدوري_الإنجليزي #PremierLeague',
    'la-liga': '#الدوري_الإسباني #LaLiga',
    'serie-a': '#الدوري_الإيطالي #SerieA',
    'bundesliga': '#الدوري_الألماني #Bundesliga',
    'ligue-1': '#الدوري_الفرنسي #Ligue1',
    'saudi-pro-league': '#الدوري_السعودي #دوري_روشن',
    'champions-league': '#دوري_أبطال_أوروبا #UCL',
    'uefa-champions-league': '#دوري_أبطال_أوروبا #UCL',
    'europa-league': '#الدوري_الأوروبي #UEL',
    'uefa-europa-league': '#الدوري_الأوروبي #UEL',
    'mls': '#الدوري_الأمريكي #MLS',
    'eredivisie': '#الدوري_الهولندي',
    'primeira-liga': '#الدوري_البرتغالي',
    'championship': '#التشامبيونشيب',
}
BRAND_TAGS = '#كووورة_برو #KOOORA_PRO'

TEMPLATES = {
    'matchday': ('🏟️ مباريات اليوم في {league}:\n{fixtures}\n'
                 'تابع النتائج والتشكيلات والإحصائيات لحظة بلحظة في مركز المباراة.\n{tags}'),
    'result': ('⏱️ نهاية المباراة في {league}:\n{home} {home_score} - {away_score} {away}\n'
               '{scorers}تقرير المباراة الكامل وتقييمات اللاعبين في كووورة برو.\n{tags}'),
    'top_player': ('⭐ الأعلى تقييماً: {player} ({team}) بتقييم {rating} '
                   'وفق منهجية كووورة برو المنشورة للتقييمات — {context}.\n'
                   'التفكيك الكامل للتقييم في ملف اللاعب.\n{tags}'),
    'standings': ('📊 ترتيب {league} الآن — محسوب من النتائج المخزّنة في المنصة:\n{rows}\n{tags}'),
    'standings_movement': ('📊 حركة ترتيب {league} بعد آخر جولة مخزّنة:\n{rows}\n{tags}'),
}


def league_tags(league_name: str) -> str:
    slug = seo_pages.slugify(league_name)
    return (LEAGUE_TAGS.get(slug, '') + ' ' + BRAND_TAGS).strip()


def _tags(league_name: str) -> str:
    return league_tags(league_name)


def matchday_post(matches: list[dict], league_name: str) -> str | None:
    """Fixtures post for one league from stored matches of a day."""
    rows = [m for m in matches if str(m.get('league') or '') == league_name]
    if not rows:
        return None
    lines = []
    for m in sorted(rows, key=lambda x: (str(x.get('kickoff') or ''), str(x.get('id')))):
        kickoff = str(m.get('kickoff') or '')
        clock = kickoff[11:16] if len(kickoff) >= 16 else ''
        lines.append(f"• {m.get('home')} × {m.get('away')}" + (f' — {clock}' if clock else ''))
    return TEMPLATES['matchday'].format(league=league_name,
                                        fixtures='\n'.join(lines),
                                        tags=_tags(league_name))


def result_post(match: dict, events: list[dict]) -> str | None:
    if str(match.get('status') or '') not in FINAL_STATUSES:
        return None
    if match.get('home_score') is None or match.get('away_score') is None:
        return None
    goals = [e for e in events
             if str(e.get('type')) in ('goal', 'penalty_goal')
             and e.get('player')]
    scorers = ''
    if goals:
        parts = []
        for e in sorted(goals, key=lambda x: (x.get('minute') is None, x.get('minute') or 0)):
            stamp = f" {e['minute']}′" if e.get('minute') is not None else ''
            parts.append(f"{e['player']}{stamp}")
        scorers = 'الأهداف: ' + '، '.join(parts) + '.\n'
    return TEMPLATES['result'].format(
        league=match.get('league') or '', home=match.get('home') or '',
        away=match.get('away') or '', home_score=match['home_score'],
        away_score=match['away_score'], scorers=scorers,
        tags=_tags(str(match.get('league') or '')))


def top_player_post(entry: dict, league_name: str, context: str) -> str:
    return TEMPLATES['top_player'].format(
        player=entry.get('player') or '', team=entry.get('team') or '',
        rating=f"{float(entry['rating']):.1f}", context=context,
        tags=_tags(league_name))


def _table_rows(table: list[dict], limit: int = 5) -> str:
    lines = []
    for i, row in enumerate(table[:limit], 1):
        lines.append(f"{i}. {row['team']} — {row['points']} نقطة "
                     f"(لعب {row['played']})")
    return '\n'.join(lines)


def standings_post(matches: list[dict], league_name: str) -> str | None:
    """Current table computed from stored final results of the league."""
    league_matches = [m for m in matches if str(m.get('league') or '') == league_name]
    table = seo_pages.compute_table(league_matches)
    if not table:
        return None
    return TEMPLATES['standings'].format(league=league_name,
                                          rows=_table_rows(table),
                                          tags=_tags(league_name))


def standings_movement_post(matches: list[dict], league_name: str) -> str | None:
    """Position movement between the stored table before the league's
    latest stored match day and after it — both snapshots computed from
    stored results only. Returns None when there is no earlier day to
    compare against (movement would be invented)."""
    league_matches = [m for m in matches
                      if str(m.get('league') or '') == league_name
                      and str(m.get('status') or '') in FINAL_STATUSES]
    days = sorted({str(m.get('kickoff') or '')[:10] for m in league_matches if m.get('kickoff')})
    if len(days) < 2:
        return None
    latest = days[-1]
    before = [m for m in league_matches if str(m.get('kickoff') or '')[:10] < latest]
    after = league_matches
    table_before = seo_pages.compute_table(before)
    table_after = seo_pages.compute_table(after)
    if not table_before or not table_after:
        return None
    pos_before = {row['team']: i + 1 for i, row in enumerate(table_before)}
    lines = []
    for i, row in enumerate(table_after[:5], 1):
        old = pos_before.get(row['team'])
        if old is None:
            move = 'جديد في الجدول المحسوب'
        elif old > i:
            move = f'▲ صعد من المركز {old}'
        elif old < i:
            move = f'▼ تراجع من المركز {old}'
        else:
            move = '— ثابت'
        lines.append(f"{i}. {row['team']} — {row['points']} نقطة ({move})")
    return TEMPLATES['standings_movement'].format(league=league_name,
                                                  rows='\n'.join(lines),
                                                  tags=_tags(league_name))


def biggest_recent_matches(matches: list[dict], events_by_match: dict[str, list],
                           limit: int = 5) -> list[dict]:
    """'Biggest' = most total goals, then most stored events, then most
    recent — a deterministic editorial ranking over stored data."""
    finished = [m for m in matches
                if str(m.get('status') or '') in FINAL_STATUSES
                and m.get('home_score') is not None and m.get('away_score') is not None
                and not m.get('demo')]

    def key(m):
        total_goals = int(m['home_score']) + int(m['away_score'])
        return (total_goals, len(events_by_match.get(str(m.get('id')), [])),
                str(m.get('kickoff') or ''))

    return sorted(finished, key=key, reverse=True)[:limit]


def build_pack(matches: list[dict], events_by_match: dict[str, list],
               season_ratings: list[dict], limit: int = 5) -> dict:
    """Assemble the ready-to-post pack from stored data.

    Returns {'result_posts': [...], 'top_player_posts': [...],
    'standings_posts': [...], 'movement_posts': [...],
    'matchday_posts': [...]} — every string ready to copy-paste."""
    pack: dict[str, list[str]] = {'result_posts': [], 'top_player_posts': [],
                                  'standings_posts': [], 'movement_posts': [],
                                  'matchday_posts': []}
    big = biggest_recent_matches(matches, events_by_match, limit)
    for match in big:
        post = result_post(match, events_by_match.get(str(match.get('id')), []))
        if post:
            pack['result_posts'].append(post)
    # Matchday posts for the most recent stored day with fixtures.
    days = sorted({str(m.get('kickoff') or '')[:10] for m in matches if m.get('kickoff')},
                  reverse=True)
    if days:
        day_matches = [m for m in matches if str(m.get('kickoff') or '')[:10] == days[0]]
        for league_name in sorted({str(m.get('league') or '') for m in day_matches}):
            post = matchday_post(day_matches, league_name)
            if post:
                pack['matchday_posts'].append(post)
    # Top-rated players (Phase 3 season ratings over stored data;
    # season entries carry 'average_rating', match entries 'rating').
    for entry in (season_ratings or [])[:3]:
        normalized = {'player': entry.get('player'), 'team': entry.get('team'),
                      'rating': entry.get('rating', entry.get('average_rating'))}
        if normalized['rating'] is None:
            continue
        context = 'في المباريات المخزّنة بالمنصة'
        pack['top_player_posts'].append(
            top_player_post(normalized, '', context))
    # Standings + movement for leagues with stored tables.
    for league_name in sorted({str(m.get('league') or '') for m in matches if m.get('league')}):
        post = standings_post(matches, league_name)
        if post:
            pack['standings_posts'].append(post)
        move = standings_movement_post(matches, league_name)
        if move:
            pack['movement_posts'].append(move)
    return pack
