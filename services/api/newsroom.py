"""Phase 10 (surpass plan): the Arabic newsroom.

Match reports are generated DETERMINISTICALLY from the platform's own
stored records only — the persisted ESPN events (with assists), the
Phase 3 ratings and the Phase 4 team statistics. No external text, no
invented facts, no large-language model: the same facts always produce
the same Arabic report.

Every report carries a verification pass: each numeral that appears in
the headline/body must trace to the stored source facts (scores,
minutes, ratings, statistic values, kickoff date parts, or counts and
partial tallies derived from them). A report whose verification fails
can be saved as an edited draft but can NEVER be published — the
publish path re-verifies against the stored facts at publish time.

Editorial lifecycle: draft -> (human edit) -> published | archived.
Publishing is restricted server-side to the admin/editor roles.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from services.api import ratings as ratings_module

FINAL_STATUSES = {'FT', 'AET', 'PEN'}
GOAL_TYPES = {'goal', 'penalty_goal', 'own_goal'}
SOURCE_LABEL = 'kooora-pro'
REPORT_KIND = 'report'

MONTHS_AR = {1: 'يناير', 2: 'فبراير', 3: 'مارس', 4: 'أبريل', 5: 'مايو',
             6: 'يونيو', 7: 'يوليو', 8: 'أغسطس', 9: 'سبتمبر', 10: 'أكتوبر',
             11: 'نوفمبر', 12: 'ديسمبر'}


# ---------------------------------------------------------------------------
# Facts assembly — stored records only
# ---------------------------------------------------------------------------

def events_by_fixture(store) -> dict[str, list[dict]]:
    """All persisted ESPN events grouped by fixture id (one store pass)."""
    grouped: dict[str, list[dict]] = {}
    for row in store.source_records('espn', 'event'):
        payload = row['payload']
        fixture_id = str(payload.get('fixture_id') or payload.get('match_id') or '')
        if fixture_id:
            grouped.setdefault(fixture_id, []).append(payload)
    for events in grouped.values():
        events.sort(key=lambda e: (e.get('minute') is None,
                                   e.get('minute') if e.get('minute') is not None else 10 ** 6,
                                   str(e.get('id', ''))))
    return grouped


def assemble_facts(match: dict, events: list[dict], details: list[dict],
                   ratings: list[dict]) -> dict:
    """The single source of truth a report is generated AND verified
    against. ``events`` are canonical event payloads (they carry the
    assist on goal events); ``details`` are canonical match-detail
    records (lineups / statistics)."""
    statistics: dict[str, dict] = {}
    for item in details:
        if item.get('entity_type') != 'statistics':
            continue
        payload = item.get('payload') or {}
        team = str(payload.get('team') or '')
        if not team:
            continue
        statistics[team] = {str(s.get('name')): s.get('value')
                            for s in payload.get('statistics') or []
                            if isinstance(s, dict) and s.get('name')}
    venue = match.get('venue')
    venue_name = None
    if isinstance(venue, dict) and venue.get('name'):
        venue_name = str(venue['name'])
    elif isinstance(venue, str) and venue.strip():
        venue_name = venue.strip()
    return {
        'match': {
            'id': str(match.get('id')), 'league': str(match.get('league') or ''),
            'country': str(match.get('country') or ''),
            'home': str(match.get('home') or ''), 'away': str(match.get('away') or ''),
            'home_score': match.get('home_score'), 'away_score': match.get('away_score'),
            'status': str(match.get('status') or ''), 'kickoff': str(match.get('kickoff') or ''),
            'source': str(match.get('source') or ''),
        },
        'events': [{'id': str(e.get('id') or ''), 'minute': e.get('minute'),
                    'type': str(e.get('type') or ''), 'team': str(e.get('team') or ''),
                    'player': str(e.get('player') or ''),
                    'assist': str(e.get('assist') or ''),
                    'detail': str(e.get('detail') or '')} for e in events],
        'ratings': [{'player': str(r.get('player') or ''), 'team': str(r.get('team') or ''),
                     'rating': r.get('rating')} for r in ratings],
        'statistics': statistics,
        'venue': venue_name,
    }


def match_is_reportable(match: dict, events: list[dict]) -> tuple[bool, str]:
    """Eligibility: a finished, real (non-demo) match with stored events
    and a recorded scoreline."""
    if str(match.get('status') or '') not in FINAL_STATUSES:
        return False, 'not_finished'
    if match.get('demo') or str(match.get('source') or '') == 'demo':
        return False, 'demo_match'
    if match.get('home_score') is None or match.get('away_score') is None:
        return False, 'no_scoreline'
    if not events:
        return False, 'no_stored_events'
    return True, 'ok'


# ---------------------------------------------------------------------------
# Deterministic Arabic generation
# ---------------------------------------------------------------------------

def _date_ar(kickoff: str) -> str:
    """'2026-11-26T20:00:00Z' -> '26 نوفمبر 2026' ('' when unparseable)."""
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', str(kickoff or ''))
    if not m:
        return ''
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f'{day} {MONTHS_AR.get(month, "")} {year}'.strip()


def generate_report(facts: dict) -> tuple[str, str]:
    """(headline, body) — a pure function of ``facts``."""
    match = facts['match']
    home, away = match['home'], match['away']
    hs, as_ = int(match['home_score']), int(match['away_score'])
    league = match['league']
    events = facts['events']
    goals = [e for e in events if str(e.get('type')) in GOAL_TYPES]
    yellows = [e for e in events if str(e.get('type')) == 'yellow_card']
    reds = [e for e in events if str(e.get('type')) == 'red_card']
    missed = [e for e in events if str(e.get('type')) == 'penalty_missed']

    # Headline -------------------------------------------------------------
    scorer_goals: dict[str, int] = {}
    for e in goals:
        if e.get('player') and str(e.get('type')) != 'own_goal':
            scorer_goals[e['player']] = scorer_goals.get(e['player'], 0) + 1
    star = max(scorer_goals.items(), key=lambda kv: kv[1]) if scorer_goals else None
    suffix = ''
    if star and star[1] == 2:
        suffix = f' — ثنائية {star[0]}'
    elif star and star[1] == 3:
        suffix = f' — هاتريك {star[0]}'
    elif star and star[1] > 3:
        suffix = f' — {star[1]} أهداف من {star[0]}'
    if hs > as_:
        headline = f'فوز {home} على {away} {hs}-{as_} في {league}{suffix}'
    elif as_ > hs:
        # Score stays in home-away order even for away wins, matching
        # the body text and Arabic sports convention.
        headline = f'فوز {away} على {home} {hs}-{as_} في {league}{suffix}'
    else:
        headline = f'تعادل {home} و{away} {hs}-{as_} في {league}{suffix}'

    paragraphs: list[str] = []

    # Opening ---------------------------------------------------------------
    date_txt = _date_ar(match['kickoff'])
    when = f' يوم {date_txt}' if date_txt else ''
    if hs > as_:
        opening = (f'حقق {home} الفوز على {away} بنتيجة {hs} - {as_}، في المباراة '
                   f'التي جمعت الفريقين{when} ضمن منافسات {league}.')
    elif as_ > hs:
        opening = (f'حقق {away} الفوز على {home} بنتيجة {hs} - {as_}، في المباراة '
                   f'التي جمعت الفريقين{when} ضمن منافسات {league}.')
    else:
        opening = (f'انتهت مباراة {home} و{away} بالتعادل {hs} - {as_}، في اللقاء '
                   f'الذي جمع الفريقين{when} ضمن منافسات {league}.')
    if facts.get('venue'):
        opening += f' وأقيمت المباراة على ملعب {facts["venue"]}.'
    paragraphs.append(opening)

    # Goal progression -------------------------------------------------------
    if goals:
        lines = ['أهداف المباراة:']
        run_home = run_away = 0
        for e in goals:
            if e.get('team') == home:
                run_home += 1
            elif e.get('team') == away:
                run_away += 1
            kind = str(e.get('type'))
            note = ''
            if kind == 'penalty_goal':
                note = ' من ركلة جزاء'
            elif kind == 'own_goal':
                note = ' بالخطأ في مرمى فريقه'
            assist = f' بصناعة {e["assist"]}' if e.get('assist') else ''
            minute = e.get('minute')
            stamp = f'الدقيقة {minute}′: ' if minute is not None else ''
            lines.append(f'{stamp}سجل {e.get("player") or "لاعب"} هدفاً{note} '
                         f'لصالح {e.get("team") or ""}{assist} — النتيجة {run_home} - {run_away}.')
        paragraphs.append('\n'.join(lines))
    for e in missed:
        minute = e.get('minute')
        stamp = f' في الدقيقة {minute}′' if minute is not None else ''
        paragraphs.append(f'وأهدر {e.get("player") or "لاعب"} ركلة جزاء '
                          f'لصالح {e.get("team") or ""}{stamp}.')

    # Cards -------------------------------------------------------------------
    card_lines = []
    if len(yellows) == 1:
        card_lines.append('وشهدت المباراة بطاقة صفراء واحدة.')
    elif len(yellows) == 2:
        card_lines.append('وشهدت المباراة بطاقتين صفراوين.')
    elif yellows:
        card_lines.append(f'وشهدت المباراة {len(yellows)} بطاقات صفراء.')
    for e in reds:
        minute = e.get('minute')
        stamp = f' في الدقيقة {minute}′' if minute is not None else ''
        card_lines.append(f'وطُرد {e.get("player") or "لاعب"} من {e.get("team") or ""}{stamp}.')
    if card_lines:
        paragraphs.append(' '.join(card_lines))

    # Top-rated players (Phase 3 engine values, headline ratings only) -------
    rated = sorted((r for r in facts['ratings'] if r.get('rating') is not None),
                   key=lambda r: (-float(r['rating']), str(r['player'])))[:3]
    if rated:
        parts = [f'{r["player"]} ({r["team"]}) بتقييم {float(r["rating"]):.1f}' for r in rated]
        paragraphs.append('أعلى اللاعبين تقييماً في المباراة وفق محرك تقييمات '
                          'KOOORA PRO بمنهجيته المنشورة: ' + '، '.join(parts) + '.')

    # Team statistics highlights (Phase 4 stored statistics) -----------------
    stats = facts['statistics']
    home_stats, away_stats = stats.get(home) or {}, stats.get(away) or {}

    def stat(team_stats: dict, *names: str):
        for name in names:
            value = team_stats.get(name)
            if value is not None and str(value).strip() != '':
                return str(value)
        return None

    stat_lines = []
    hp, ap = stat(home_stats, 'possessionPct'), stat(away_stats, 'possessionPct')
    if hp is not None and ap is not None:
        stat_lines.append(f'الاستحواذ: {home} {hp}% مقابل {ap}% لـ{away}.')
    hsh, ash = stat(home_stats, 'totalShots'), stat(away_stats, 'totalShots')
    hot, aot = stat(home_stats, 'shotsOnTarget'), stat(away_stats, 'shotsOnTarget')
    if hsh is not None and ash is not None:
        on = (f' ({hot} منها على المرمى)' if hot is not None else '')
        on_a = (f' ({aot} منها على المرمى)' if aot is not None else '')
        stat_lines.append(f'التسديدات: {home} {hsh}{on} مقابل {ash}{on_a} لـ{away}.')
    hc, ac = stat(home_stats, 'wonCorners'), stat(away_stats, 'wonCorners')
    if hc is not None and ac is not None:
        stat_lines.append(f'الركنيات: {home} {hc} مقابل {ac} لـ{away}.')
    if stat_lines:
        paragraphs.append('من أرقام المباراة: ' + ' '.join(stat_lines))

    paragraphs.append('هذا التقرير مولّد آلياً من بيانات المباراة المخزّنة في منصة '
                      'KOOORA PRO — الأحداث والتشكيلات والإحصائيات كما سجّلها المصدر — '
                      'ويخضع للمراجعة والتحرير البشري قبل النشر.')
    return headline, '\n\n'.join(paragraphs)


# ---------------------------------------------------------------------------
# Verification — every numeral in the text must trace to the facts
# ---------------------------------------------------------------------------

_AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
_NUMBER_RE = re.compile(r'\d+(?:\.\d+)?')
_NUMERIC_STRING_RE = re.compile(r'^[+-]?\d+(?:\.\d+)?$')


def extract_numbers(text: str) -> list[float]:
    cleaned = str(text or '').translate(_AR_DIGITS).replace('٫', '.').replace('٬', '')
    return [float(x) for x in _NUMBER_RE.findall(cleaned)]


# Identity strings are not factual claims: machine ids (whose hex
# suffixes contain arbitrary digits) and entity names must never
# license a numeral in report text.
_IDENTITY_KEYS = {'id', 'home', 'away', 'league', 'country', 'player',
                  'assist', 'team', 'venue'}


def _collect_numbers(value: Any, out: set[float], key: str | None = None) -> None:
    if key in _IDENTITY_KEYS:
        return
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        out.add(float(value))
    elif isinstance(value, str):
        stripped = value.strip()
        if _NUMERIC_STRING_RE.match(stripped):
            out.add(float(stripped))
        for part in re.split(r'[^0-9]+', value):
            if part.isdigit():
                out.add(float(part))
    elif isinstance(value, dict):
        for item_key, item in value.items():
            _collect_numbers(item, out, item_key)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_numbers(item, out)


def allowed_numbers(facts: dict) -> set[float]:
    """Every numeral a report on these facts may legitimately contain:
    all numeric fact values (scores, minutes, ratings, statistic values,
    kickoff date/time parts), collection counts, per-player goal/assist
    counts, and every partial scoreline tally between 0 and the final
    score (the goal-progression lines report running scores)."""
    allowed: set[float] = set()
    _collect_numbers(facts, allowed)
    match = facts.get('match') or {}
    events = facts.get('events') or []
    allowed.add(float(len(events)))
    allowed.add(float(len(facts.get('ratings') or [])))
    for kind in GOAL_TYPES | {'yellow_card', 'red_card', 'penalty_missed', 'substitution'}:
        allowed.add(float(sum(1 for e in events if str(e.get('type')) == kind)))
    per_player: dict[str, dict[str, int]] = {}
    for e in events:
        player = str(e.get('player') or '')
        if player and str(e.get('type')) in GOAL_TYPES and str(e.get('type')) != 'own_goal':
            per_player.setdefault(player, {'goals': 0, 'assists': 0})['goals'] += 1
        assist = str(e.get('assist') or '')
        if assist:
            per_player.setdefault(assist, {'goals': 0, 'assists': 0})['assists'] += 1
    for counts in per_player.values():
        allowed.add(float(counts['goals']))
        allowed.add(float(counts['assists']))
    hs, as_ = match.get('home_score'), match.get('away_score')
    if isinstance(hs, int) and isinstance(as_, int):
        for value in range(0, max(hs, as_) + 1):
            allowed.add(float(value))
    return allowed


def verify_report(headline: str, body: str, facts: dict) -> dict:
    """Check every numeral in headline+body against the facts.

    Entity names (teams, league, players) are stripped before extraction
    because names themselves can contain digits (e.g. '1. FC Union
    Berlin'); a name is an identity, not a factual claim. Everything
    else numeric must trace to the facts."""
    text = f'{headline}\n{body}'
    names = set()
    match = facts.get('match') or {}
    for key in ('home', 'away', 'league'):
        if match.get(key):
            names.add(str(match[key]))
    for e in facts.get('events') or []:
        for key in ('player', 'assist', 'team'):
            if e.get(key):
                names.add(str(e[key]))
    for r in facts.get('ratings') or []:
        if r.get('player'):
            names.add(str(r['player']))
    for name in sorted(names, key=len, reverse=True):
        text = text.replace(name, ' ')
    allowed = allowed_numbers(facts)
    checked = extract_numbers(text)
    failures = sorted({value for value in checked
                       if not any(abs(value - ok) <= 0.051 for ok in allowed)})
    return {'ok': not failures, 'checked': len(checked),
            'failures': failures, 'verified_at': int(time.time())}


# ---------------------------------------------------------------------------
# Storage + editorial lifecycle (primary store)
# ---------------------------------------------------------------------------

def report_id_for(match_id: str) -> str:
    return 'report-' + str(match_id)


def _row_to_dict(row) -> dict:
    item = dict(row)
    try:
        item['facts'] = json.loads(item.pop('facts_json') or '{}')
    except (TypeError, ValueError):
        item['facts'] = {}
    try:
        item['verification'] = json.loads(item.pop('verification_json') or '{}')
    except (TypeError, ValueError):
        item['verification'] = {}
    return item


def get_report(conn, report_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM editorial_reports WHERE id=?', (report_id,)).fetchone()
    return _row_to_dict(row) if row else None


def get_report_by_match(conn, match_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM editorial_reports WHERE match_id=?', (match_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_reports(conn, status: str | None = None, limit: int = 200) -> list[dict]:
    if status and status != 'all':
        rows = conn.execute('SELECT * FROM editorial_reports WHERE status=? '
                            'ORDER BY updated_at DESC LIMIT ?', (status, limit))
    else:
        rows = conn.execute('SELECT * FROM editorial_reports ORDER BY updated_at DESC LIMIT ?', (limit,))
    return [_row_to_dict(r) for r in rows]


def create_draft(conn, facts: dict, headline: str, body: str, actor: str) -> tuple[dict, bool]:
    """Insert a draft for the match; UNIQUE(match_id) makes generation
    idempotent — an existing report (any status) is returned unchanged."""
    match_id = str(facts['match']['id'])
    existing = get_report_by_match(conn, match_id)
    if existing:
        return existing, False
    verification = verify_report(headline, body, facts)
    now = int(time.time())
    conn.execute(
        'INSERT INTO editorial_reports(id,match_id,league,headline,body,status,'
        'facts_json,verification_json,generated_by,created_at,updated_at) '
        'VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        (report_id_for(match_id), match_id, str(facts['match'].get('league') or ''),
         headline, body, 'draft', json.dumps(facts, ensure_ascii=False),
         json.dumps(verification, ensure_ascii=False), actor, now, now))
    return get_report_by_match(conn, match_id), True


def apply_edit(conn, report_id: str, headline: str, body: str, actor: str) -> dict | None:
    """Save a human edit and re-verify the edited text against the
    STORED facts. A failing edit stays a draft with the failure recorded;
    it cannot be published until the text verifies again."""
    report = get_report(conn, report_id)
    if not report:
        return None
    verification = verify_report(headline, body, report['facts'])
    conn.execute('UPDATE editorial_reports SET headline=?,body=?,verification_json=?,'
                 'edited_by=?,updated_at=? WHERE id=?',
                 (headline, body, json.dumps(verification, ensure_ascii=False),
                  actor, int(time.time()), report_id))
    return get_report(conn, report_id)


def reverify(conn, report_id: str) -> dict | None:
    report = get_report(conn, report_id)
    if not report:
        return None
    verification = verify_report(report['headline'], report['body'], report['facts'])
    conn.execute('UPDATE editorial_reports SET verification_json=?,updated_at=? WHERE id=?',
                 (json.dumps(verification, ensure_ascii=False), int(time.time()), report_id))
    return get_report(conn, report_id)


def publish_report(conn, report_id: str, actor: str) -> tuple[dict | None, str | None]:
    """Publish only when the CURRENT text verifies against the stored
    facts. Returns (report, error) — error is 'verification_failed' when
    the numbers do not trace, 'not_found' for an unknown id."""
    report = get_report(conn, report_id)
    if not report:
        return None, 'not_found'
    verification = verify_report(report['headline'], report['body'], report['facts'])
    if not verification['ok']:
        conn.execute('UPDATE editorial_reports SET verification_json=?,updated_at=? WHERE id=?',
                     (json.dumps(verification, ensure_ascii=False), int(time.time()), report_id))
        return get_report(conn, report_id), 'verification_failed'
    now = int(time.time())
    conn.execute("UPDATE editorial_reports SET status='published',verification_json=?,"
                 'published_at=?,published_by=?,updated_at=? WHERE id=?',
                 (json.dumps(verification, ensure_ascii=False), now, actor, now, report_id))
    return get_report(conn, report_id), None


def archive_report(conn, report_id: str, actor: str) -> dict | None:
    report = get_report(conn, report_id)
    if not report:
        return None
    conn.execute("UPDATE editorial_reports SET status='archived',updated_at=? WHERE id=?",
                 (int(time.time()), report_id))
    return get_report(conn, report_id)


# ---------------------------------------------------------------------------
# Generation pipeline
# ---------------------------------------------------------------------------

def generate_for_match(primary_conn, store, matches_by_id: dict, match_id: str,
                       actor: str, events_index: dict | None = None) -> dict:
    """Generate (or find) the draft report for one match.

    Returns {'match_id', 'outcome': created|exists|skipped, 'reason',
    'report_id', 'verification_ok'}."""
    match = matches_by_id.get(str(match_id))
    if not match:
        return {'match_id': str(match_id), 'outcome': 'skipped', 'reason': 'match_not_found'}
    existing = get_report_by_match(primary_conn, str(match_id))
    if existing:
        return {'match_id': str(match_id), 'outcome': 'exists',
                'report_id': existing['id'],
                'verification_ok': bool(existing['verification'].get('ok'))}
    if events_index is not None:
        events = events_index.get(str(match_id)) or []
    else:
        events = events_by_fixture(store).get(str(match_id)) or []
    if not events:
        rows = primary_conn.execute(
            'SELECT id,minute,type,detail,team,player,source FROM events '
            'WHERE match_id=? ORDER BY minute,id', (str(match_id),))
        events = [dict(r) for r in rows]
    ok, reason = match_is_reportable(match, events)
    if not ok:
        return {'match_id': str(match_id), 'outcome': 'skipped', 'reason': reason}
    details = store.list_match_details(str(match_id), 1000)
    ratings = []
    if str(match_id).startswith('espn-'):
        ratings = ratings_module.match_ratings(store, matches_by_id, str(match_id))
    facts = assemble_facts(match, events, details, ratings)
    headline, body = generate_report(facts)
    report, created = create_draft(primary_conn, facts, headline, body, actor)
    return {'match_id': str(match_id),
            'outcome': 'created' if created else 'exists',
            'report_id': report['id'],
            'verification_ok': bool(report['verification'].get('ok'))}


def generate_for_date(primary_conn, store, matches_by_id: dict, date_str: str,
                      actor: str, events_index: dict | None = None) -> dict:
    """All finished matches whose kickoff falls on ``date_str``
    (YYYY-MM-DD). Idempotent: re-runs create zero duplicates."""
    if events_index is None:
        events_index = events_by_fixture(store)
    selected = [m for m in matches_by_id.values()
                if str(m.get('kickoff') or '')[:10] == date_str
                and str(m.get('status') or '') in FINAL_STATUSES]
    selected.sort(key=lambda m: (str(m.get('kickoff') or ''), str(m.get('id'))))
    results = [generate_for_match(primary_conn, store, matches_by_id,
                                  str(m.get('id')), actor, events_index)
               for m in selected]
    return {'date': date_str, 'finished_matches': len(selected),
            'created': sum(1 for r in results if r['outcome'] == 'created'),
            'existing': sum(1 for r in results if r['outcome'] == 'exists'),
            'skipped': sum(1 for r in results if r['outcome'] == 'skipped'),
            'verified': sum(1 for r in results if r.get('verification_ok')),
            'results': results}


# ---------------------------------------------------------------------------
# Public surface
# ---------------------------------------------------------------------------

def public_item(report: dict) -> dict:
    """A published report as an /api/news item — clearly OURS, never
    confused with a provider headline."""
    body = str(report.get('body') or '')
    excerpt = body.split('\n\n')[0] if body else ''
    published = report.get('published_at')
    published_iso = (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(published))
                     if published else None)
    return {'kind': REPORT_KIND, 'source': SOURCE_LABEL, 'provider': SOURCE_LABEL,
            'label': 'تقرير كووورة برو',
            'id': report['id'], 'match_id': report['match_id'],
            'headline': report['headline'], 'description': excerpt,
            'link': '/report/' + report['id'], 'league': report.get('league') or None,
            'published': published_iso, 'image': None}
