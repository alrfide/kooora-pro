"""Global football data hub over canonical identities and reviewed transfer records."""
from __future__ import annotations
import time
from datetime import date
from services.api.persistence import CanonicalStore
from services.api.providers import espn as espn_provider
from services.api.providers.identity import team_key
from services.api.textutil import fold_accents


def _stored_league_id(value):
    """Mirror of server._stored_league_id: resolve a slug, display name
    or stored league id to the stored id ('league:<canonical-name>').

    Unresolvable values keep the old exact comparison (no new error
    mode): they match no stored match row, so a league filter on them
    is honestly empty instead of silently unfiltered.
    """
    if not value:
        return None
    slug = espn_provider.resolve_league(str(value).strip())
    if slug:
        return ('league:'
                + espn_provider.LEAGUES[slug][0].lower().replace(' ', '-'))
    return str(value).strip()


class GlobalDataHub:
    def __init__(self, database_path=None, *, backend=None, dsn=None,
                 primary_connect=None):
        self.store = CanonicalStore(database_path, backend=backend, dsn=dsn)
        # Callable returning a primary-store connection context manager
        # (server.connect); None keeps the old transfer-only behaviour.
        self._primary_connect = primary_connect

    def _league_team_keys(self, stored_league_id):
        """Canonical team keys playing in one stored league, derived
        from stored matches (audit cycle 118).

        The primary store's matches table carries league_id plus
        home/away team ids — the same real data the club hubs read —
        so a league filter needs no canonical league entities and no
        team-to-league table of its own. Identity is the canonical
        team_key, so spelling variants ('Inter' in Serie A matches vs
        canonical 'Internazionale') resolve to one club, as they do
        in team_hub. None when no primary store is wired.
        """
        if self._primary_connect is None:
            return None
        with self._primary_connect() as c:
            rows = c.execute(
                """SELECT DISTINCT t.name FROM matches m
                   JOIN teams t ON t.id = m.home_id WHERE m.league_id=?
                   UNION
                   SELECT DISTINCT t.name FROM matches m
                   JOIN teams t ON t.id = m.away_id WHERE m.league_id=?""",
                (stored_league_id, stored_league_id)).fetchall()
        return {team_key(row[0]) for row in rows}

    def _team_keys(self, team_id):
        """Canonical team keys for one hub team filter (audit cycle 119).

        Resolves the filter the way team_hub.find_team resolves a hub
        reference: the stored canonical id first, then an exact
        team_key match on the display name or an alias, then the
        cycle-103 subset rule (the ref's tokens a strict subset of
        one club's tokens, unique team_key only — 'bayern' for
        Bayern Munich, never a guess across different keys). None
        when the value names no canonical team: the caller keeps the
        old transfer-records-only behaviour, so an unresolvable team
        is honestly empty instead of silently unfiltered.
        """
        if not team_id:
            return None
        ref = str(team_id).strip()
        team = self.store.get_entity('team', ref)
        if team is not None:
            attrs = team.get('attributes') or {}
            names = [team.get('display_name')]
            names.extend(attrs.get('aliases') or [])
            return {team_key(n) for n in names if n}
        teams = self._all_entities('team')

        def _keys(item):
            attrs = item.get('attributes') or {}
            names = [item.get('display_name')]
            names.extend(attrs.get('aliases') or [])
            return {team_key(n) for n in names if n}

        wanted = team_key(ref.removeprefix('team:'))
        exact = [it for it in teams if wanted in _keys(it)]
        if len({team_key(it.get('display_name')) for it in exact}) == 1:
            return _keys(exact[0])
        ref_tokens = set(wanted.split())
        if ref_tokens:
            matches = [it for it in teams
                       if ref_tokens
                       <= set(team_key(it.get('display_name')).split())]
            if len({team_key(m.get('display_name'))
                    for m in matches}) == 1:
                return _keys(matches[0])
        return None

    def _ensure_league_entities(self):
        """Seed canonical league entities from the stored primary
        leagues table (audit cycle 118): /api/hub/leagues was empty
        because the canonical store holds no league entities at all.

        Idempotent (ensure_entity upserts by id) and best-effort — a
        seeding failure must never break a search. The entity id is
        the stored primary id itself ('league:bundesliga'), so
        /api/hub/leagues/<id> and record_transfer's league validation
        resolve against the same ids the rest of the API uses.
        """
        if self._primary_connect is None:
            return
        try:
            with self._primary_connect() as c:
                rows = [dict(r) for r in c.execute(
                    'SELECT id, name, country FROM leagues ORDER BY name')]
            # Audit cycle 247: one batched upsert, not one connection
            # per league -- 21 fresh pooler connections made
            # /api/hub/leagues answer in ~60s for 21 rows.
            self.store.ensure_entities([
                ('league', row['name'],
                 {'country': row.get('country') or '',
                  'source': 'stored-catalogue'},
                 row['id']) for row in rows])
        except Exception:
            pass

    def _all_entities(self, entity_type, query=''):
        """One unpaged read of the whole catalogue, with the query
        filter search_entities applies, in Python.

        Audit cycle 245 (2026-12-06): this paged the catalogue
        through search_entities (100 rows/page) — 31 fresh Supabase
        pooler connections for the player catalogue, so one
        /api/hub/players?team_id=... call took >90s and timed out
        (live: HTTP 000 at a 90s curl timeout; the smoke recorded
        total 0 / total None for Bayern and Bournemouth). The
        team_hub squad read had the same disease this cycle and was
        fixed the same way (list_all_entities, one connection).
        list_all_entities returns the same rows in the same order;
        the query filter is the same substring match search_entities
        uses (case-insensitive, with the accent-insensitive fallback
        when nothing matches exactly — 'Mbappe' finds 'Mbappé')."""
        items = self.store.list_all_entities(entity_type)
        needle = (query or '').strip()
        if not needle:
            return items
        lowered = needle.casefold()
        matched = [it for it in items
                   if lowered in (it.get('display_name') or '').casefold()]
        if matched:
            return matched
        folded = fold_accents(needle)
        if folded:
            return [it for it in items
                    if folded in fold_accents(it.get('display_name') or '')]
        return []

    def search(self, entity_type, query='', limit=50, offset=0, team_id=None, league_id=None):
        if entity_type not in {'league','team','player'}:
            raise ValueError('entity_type must be league, team or player')
        if entity_type == 'league':
            self._ensure_league_entities()
        if league_id and entity_type in {'team', 'player'}:
            keys = self._league_team_keys(_stored_league_id(league_id))
            if keys is not None:
                items = self._all_entities(entity_type, query)
                if entity_type == 'team':
                    def _in_league(item):
                        attrs = item.get('attributes') or {}
                        names = [item.get('display_name')]
                        names.extend(attrs.get('aliases') or [])
                        return any(team_key(n) in keys
                                   for n in names if n)
                    items = [it for it in items if _in_league(it)]
                else:
                    # Cycle 119: the transfer lookup takes the
                    # resolved stored league id (a reviewed transfer
                    # stores 'league:premier-league', never the raw
                    # slug 'eng.1'), and a team filter intersects
                    # the league filter instead of being ignored:
                    # the player's team must be in the league AND
                    # (be the filtered team OR carry a reviewed
                    # transfer involving it). Without a team filter
                    # the predicate is exactly the cycle-118 one.
                    transfer_ids = self.store.search_transfer_player_ids(
                        team_id, _stored_league_id(league_id))
                    team_keys = (self._team_keys(team_id)
                                 if team_id else None)
                    kept = []
                    for it in items:
                        attr_key = team_key(
                            (it.get('attributes') or {}).get('team'))
                        if attr_key not in keys:
                            continue
                        if (team_id
                                and attr_key not in (team_keys or set())
                                and it['id'] not in transfer_ids):
                            continue
                        kept.append(it)
                    items = kept
                total = len(items)
                limit = max(1, min(int(limit), 100))
                offset = max(0, int(offset))
                return {'items': items[offset:offset + limit], 'total': total,
                        'limit': limit, 'offset': offset,
                        'entity_type': entity_type,
                        'filters': {'team_id': team_id,
                                    'league_id': league_id}}
        if entity_type == 'player' and team_id and not league_id:
            # Cycle 245: resolve the team FIRST. When it resolves, the
            # answer comes from one unpaged catalogue read, so the
            # paged search below (whose page this branch discards) is
            # skipped entirely — it was a wasted pooler connection per
            # call on top of the 31-page loop _all_entities used to
            # run. An unresolvable team falls through to the old
            # transfer-only path below, unchanged.
            team_keys = self._team_keys(team_id)
            if team_keys is not None:
                matching = self.store.search_transfer_player_ids(
                    team_id, _stored_league_id(league_id))
                items = self._all_entities(entity_type, query)
                items = [it for it in items
                         if team_key((it.get('attributes') or {})
                                     .get('team')) in team_keys
                         or it['id'] in matching]
                total = len(items)
                limit = max(1, min(int(limit), 100))
                offset = max(0, int(offset))
                return {'items': items[offset:offset + limit],
                        'total': total, 'limit': limit, 'offset': offset,
                        'entity_type': entity_type,
                        'filters': {'team_id': team_id,
                                    'league_id': league_id}}
        items,total=self.store.search_entities(entity_type,query,limit,offset)
        if entity_type == 'player' and (team_id or league_id):
            matching=self.store.search_transfer_player_ids(
                team_id, _stored_league_id(league_id))
            # Cycle 119: derive the team filter from the player's
            # canonical team attribute. The transfer-records-only
            # filter was empty live (no reviewed transfers), so a
            # team-only query answered nothing for a team that has
            # players. Transfer records stay as a union, not a
            # replacement. This branch runs only when no league
            # filter is in play — with a league filter the league
            # branch above intersects instead, and an unresolvable
            # league keeps the old transfer-only behaviour (the
            # cycle-118 "unknown league is honestly empty" rule).
            # (Cycle 245: the resolvable-team case is handled above
            # without the wasted paged read; this path now only
            # serves unresolvable teams, i.e. transfer-only.)
            items=[item for item in items if item['id'] in matching]
            total=len(items)
        return {'items':items,'total':total,'limit':max(1,min(int(limit),100)),
                'offset':max(0,int(offset)),'entity_type':entity_type,
                'filters':{'team_id':team_id,'league_id':league_id}}

    def profile(self, entity_type, entity_id):
        if entity_type not in {'league','team','player'}:
            raise ValueError('entity_type must be league, team or player')
        item=self.store.get_entity(entity_type,entity_id)
        if item is None:return None
        item['data_completeness']={
            'has_attributes':bool(item.get('attributes')),
            'source_count':len(item.get('sources',[])),
            'last_seen_at':max((x['last_seen_at'] for x in item.get('sources',[])),default=None)
        }
        if entity_type=='player':
            item['transfers']=self.transfers(player_id=entity_id)
        return item

    def record_transfer(self, record):
        if not isinstance(record,dict):raise ValueError('transfer must be an object')
        player_id=str(record.get('player_id') or '').strip()
        source=str(record.get('source') or '').strip()
        reference=str(record.get('source_reference') or '').strip()
        effective=str(record.get('effective_date') or '').strip()
        transfer_type=str(record.get('transfer_type') or 'unknown').strip().lower()
        if transfer_type not in {'permanent','loan','free','unknown'}:
            raise ValueError('transfer_type must be permanent, loan, free or unknown')
        if not all((player_id,source,reference,effective)):
            raise ValueError('player_id, source, source_reference and effective_date are required')
        try: date.fromisoformat(effective)
        except ValueError: raise ValueError('effective_date must use YYYY-MM-DD')
        player=self.store.get_entity('player',player_id)
        if not player:raise ValueError('canonical player not found')
        from_id=record.get('from_team_id'); to_id=record.get('to_team_id')
        if from_id and not self.store.get_entity('team',str(from_id)):raise ValueError('from_team_id is not a canonical team')
        if to_id and not self.store.get_entity('team',str(to_id)):raise ValueError('to_team_id is not a canonical team')
        league_id=record.get('league_id')
        if league_id and not self.store.get_entity('league',str(league_id)):raise ValueError('league_id is not a canonical league')
        if from_id and to_id and str(from_id)==str(to_id):raise ValueError('from and to teams must differ')
        return self.store.upsert_transfer({
            'player_id':player_id,'from_team_id':str(from_id) if from_id else None,
            'to_team_id':str(to_id) if to_id else None,'effective_date':effective,
            'transfer_type':transfer_type,'source':source,'source_reference':reference,
            'notes':record.get('notes') or '', 'league_id':str(league_id) if league_id else None,
            'created_at':int(time.time())})

    def transfers(self, player_id=None, limit=50, team_id=None, league_id=None, transfer_type=None):
        if transfer_type and transfer_type not in {'permanent','loan','free','unknown'}:
            raise ValueError('invalid transfer_type')
        return self.store.list_transfers(player_id,limit,team_id,league_id,transfer_type)

    def career(self, player_id):
        player=self.store.get_entity('player',player_id)
        if not player:return None
        records=self.transfers(player_id=player_id,limit=100)
        records.sort(key=lambda row:(row['effective_date'],row['created_at']))
        timeline=[]
        for row in records:
            timeline.append({'date':row['effective_date'],'from_team_id':row['from_team_id'],
                'from_team':row['from_team'],'to_team_id':row['to_team_id'],'to_team':row['to_team'],
                'type':row['transfer_type'],'league_id':row.get('league_id'),
                'league':row.get('league_name'),'source':row['source'],
                'source_reference':row['source_reference']})
        return {'player_id':player_id,'player':player['display_name'],'transfers':timeline,
                'clubs':list(dict.fromkeys([x for row in timeline for x in (row['from_team'],row['to_team']) if x])),
                'source':'reviewed-transfer-records','complete_career_verified':False}

    def team_transfer_stats(self, team_id):
        team=self.store.get_entity('team',team_id)
        if not team:return None
        return {'team_id':team_id,'team':team['display_name'],
                **self.store.transfer_stats(team_id),
                'source':'reviewed-transfer-records','verified_complete_window':False}
