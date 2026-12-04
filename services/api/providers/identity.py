"""Canonical identity and cross-provider de-duplication (Iteration 53).

The multi-provider mandate: no single source, and ZERO duplicates when
several providers describe the same real-world match, team or player.

Identity rules (deterministic, no fuzzy guessing beyond the documented
normalisation below):

* Team key: name lower-cased, accents stripped (München -> munchen),
  punctuation removed, generic club tokens dropped (fc, cf, sc, afc,
  sv, vfl, vfb, tsg, fk, sk, 1, pure-numeric tokens like 04/05), and a
  small token-alias table applied (munchen -> munich, koln -> cologne,
  nurnberg -> nuremberg). "FC Bayern München" and "Bayern Munich"
  therefore share one key, as do "1. FC Köln" and "FC Cologne".
* Match key: ``home_key | away_key | UTC date (YYYY-MM-DD) | league_key``
  where league_key is the normalised competition name. Two providers
  reporting the same fixture on the same UTC day in the same
  competition produce the same key and are merged into ONE record.
* Player key: normalised player name + team key.

Merging is field-level with per-field provider priority (see
``base.FIELD_PRIORITY``): a higher-priority provider's non-null value
wins, a null NEVER overwrites a known value, and every merged record
carries ``sources`` (provider -> that provider's own record id) and
``field_sources`` (field -> provider that supplied the winning value)
so provenance is never lost.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from services.api.providers.base import FIELD_PRIORITY, provider_rank

_GENERIC_TOKENS = {
    'fc', 'cf', 'sc', 'afc', 'sv', 'vfl', 'vfb', 'tsg', 'fk', 'sk',
    'ac', 'as', 'us', 'ss', 'cd', 'sd', 'ca', 'club', 'the', 'fsv', 'bsc',
}
_TOKEN_ALIASES = {
    'munchen': 'munich', 'koln': 'cologne', 'nurnberg': 'nuremberg',
    'mgladbach': 'monchengladbach', 'gladbach': 'monchengladbach',
}
# Whole-name aliases applied AFTER token normalisation, for names whose
# token sets still differ across providers (verified against the real
# ESPN and OpenLigaDB Bundesliga vocabularies, 2026-11-28).
_NAME_ALIASES = {
    'bayern munich': 'bayern munich',
    'munich bayern': 'bayern munich',
    'mainz': 'mainz',
    'schalke': 'schalke',
    'st pauli': 'st pauli',
    'pauli st': 'st pauli',
    # ESPN's domestic vocabulary ('Inter', Serie A) vs its European
    # vocabulary ('Internazionale', UEFA competitions) for one club —
    # without this entry the two spellings key differently and the
    # club fragments into two identities (verified live 2026-11-28:
    # 'Inter' hub held 151 matches and no squad, 'Internazionale'
    # held 1 match and the whole squad).
    'internazionale': 'inter',
    'inter milan': 'inter',
    'internazionale milano': 'inter',
    # Hamburger SV: ESPN files the club as 'Hamburger SV' while
    # TheSportsDB files it as 'Hamburg'. Dropping the generic token
    # 'sv' leaves 'hamburger' vs 'hamburg', so the club fragmented:
    # the 'Hamburger SV' hub showed an empty squad while 'Hamburg SV'
    # held 26 players (verified live 2026-12-01, audit cycle 92).
    'hamburger': 'hamburg',
    # Montpellier HSC: ESPN files 'Montpellier HSC', TheSportsDB
    # 'Montpellier'. 'hsc' is not a generic token, so the keys
    # differed ('montpellier hsc' vs 'montpellier') and roster
    # records filed as 'Montpellier' were invisible to the
    # 'Montpellier HSC' hub (same cycle).
    'montpellier hsc': 'montpellier',
    # Ligue 1 split clubs (audit cycle 159, verified live 2026-12-04):
    # football.json changed its Ligue 1 vocabulary between seasons —
    # the 2022-23 archive files 'RC Lens', 'Olympique Marseille',
    # 'RC Strasbourg' and 'RC Strasbourg Alsace' while the 2025-26
    # archive and ESPN use the short forms — and ESPN files Rennes
    # as 'Stade Rennais' while the archive says 'Rennes'. Without
    # these entries each club fragmented into two (or three) hubs:
    # the archive half showed an empty squad with no fixtures
    # ('Rennes' 102 played / 0 squad) while the live half held the
    # squad ('Stade Rennais' 39 / 20). The halves' date ranges are
    # disjoint (archive ends 2026-05-17, live starts 2026-11-28),
    # so the union is a clean sum, not a double-count.
    'stade rennais': 'rennes',
    'rc strasbourg': 'strasbourg',
    'rc strasbourg alsace': 'strasbourg',
    'aj auxerre': 'auxerre',
    'olympique marseille': 'marseille',
    'rc lens': 'lens',
}


def normalize_text(value: Any) -> str:
    """Lower-case, strip accents and punctuation, collapse whitespace."""
    text = unicodedata.normalize('NFKD', str(value or ''))
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold()
    text = re.sub(r'[^a-z0-9]+', ' ', text)
    return ' '.join(text.split())


def team_key(name: Any) -> str:
    """Canonical key for a club name across provider vocabularies."""
    tokens = []
    for token in normalize_text(name).split():
        if token in _GENERIC_TOKENS or token.isdigit():
            continue
        tokens.append(_TOKEN_ALIASES.get(token, token))
    key = ' '.join(tokens)
    return _NAME_ALIASES.get(key, key)


def league_key(name: Any) -> str:
    """Canonical key for a competition name (season suffixes removed)."""
    text = normalize_text(name)
    text = re.sub(r'\b(19|20)\d{2}(\s+\d{2,4})?\b', ' ', text)  # 2026/2027, 2026 27
    tokens = [t for t in text.split() if not t.isdigit()]
    return ' '.join(tokens)


def match_key(record: dict) -> str:
    """Canonical match identity: teams + UTC date + competition."""
    kickoff = str(record.get('kickoff') or '')
    day = kickoff[:10] if len(kickoff) >= 10 else ''
    return '|'.join((team_key(record.get('home')), team_key(record.get('away')),
                     day, league_key(record.get('league'))))


def player_key(name: Any, team: Any = '') -> str:
    return '|'.join((normalize_text(name), team_key(team)))


def same_match(a: dict, b: dict) -> bool:
    return match_key(a) == match_key(b)


def _winner(field: str, current: dict, incoming: dict):
    """Decide which record supplies ``field`` under FIELD_PRIORITY.

    Returns (value, source) or (None, None) when neither has a value.
    Higher priority = earlier in the field's provider list. A provider
    not listed for the field ranks below every listed provider. Equal
    rank (same provider refreshing itself) lets the incoming value win,
    so live updates from the owning provider always land."""
    cur_val, inc_val = current.get(field), incoming.get(field)
    cur_src, inc_src = current.get('source'), incoming.get('source')
    if inc_val is None:
        return (cur_val, cur_src) if cur_val is not None else (None, None)
    if cur_val is None:
        return inc_val, inc_src
    if provider_rank(field, inc_src) <= provider_rank(field, cur_src):
        return inc_val, inc_src
    return cur_val, cur_src


_MERGE_FIELDS = ('home_score', 'away_score', 'status', 'minute', 'kickoff',
                 'league', 'country', 'venue', 'home_logo', 'away_logo')


def merge_match(current: dict, incoming: dict) -> tuple[dict, bool]:
    """Merge ``incoming`` into ``current`` (same canonical match).

    Returns (merged_record, changed). The canonical record keeps the
    EXISTING record's id — the first provider to store the match owns
    its identity; later providers enrich it. ``sources`` maps every
    contributing provider to its own external record id.
    """
    merged = dict(current)
    field_sources = dict(current.get('field_sources') or {})
    for field in _MERGE_FIELDS:
        value, source = _winner(field, current, incoming)
        if value is not None:
            merged[field] = value
            # Attribution stability: if the winning value is the value
            # already stored, keep the existing attribution — otherwise
            # a re-merge would endlessly "change" the record (the
            # record-level source is not the field's supplier).
            if source and (field not in field_sources or value != current.get(field)):
                field_sources[field] = source
    # Events: union by (minute, type, player) so two providers' timelines
    # for the same match never duplicate the same event.
    seen = set()
    events = []
    for event in list(current.get('events') or []) + list(incoming.get('events') or []):
        sig = (event.get('minute'), str(event.get('type') or '').upper(),
               normalize_text(event.get('player')), team_key(event.get('team')))
        if sig in seen:
            continue
        seen.add(sig)
        events.append(event)
    if events:
        merged['events'] = sorted(events, key=lambda e: (e.get('minute') or 0, str(e.get('type') or '')))
    sources = dict(current.get('sources') or {})
    if current.get('source') and current.get('id'):
        sources.setdefault(current['source'], current['id'])
    if incoming.get('source') and incoming.get('id'):
        sources[incoming['source']] = incoming['id']
    merged['sources'] = sources
    if field_sources:
        merged['field_sources'] = field_sources
    history = list(current.get('source_history') or [])
    for src in (current.get('source'), incoming.get('source')):
        if src and src not in history:
            history.append(src)
    merged['source_history'] = history
    changed = merged != current
    return merged, changed
