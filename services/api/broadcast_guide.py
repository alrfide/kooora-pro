"""Phase 5 (surpass plan): the broadcast & commentator guide.

This is an EDITORIAL guide, not a live data feed — the distinction is
the feature's honesty contract. Broadcast rights are held per
competition and region and change between (and sometimes during)
seasons; per-match channel numbers and commentators are announced by
the networks close to matchday. No free source verifies them per
match, so:

- league entries are curated defaults per region (seeded from public
  rights listings, then admin-editable);
- per-match overrides (specific channels, the commentator) exist only
  when an admin enters them;
- every response carries the guide label below, and the UI shows it.

Storage is a small JSON document (database/broadcast_guide.json,
BROADCAST_GUIDE_PATH) written atomically. Known limitation, declared:
in a multi-instance PostgreSQL deployment this file is per-instance —
migrating the guide into the primary store is a documented follow-up,
not silently assumed away.
"""
from __future__ import annotations

import json, os, threading, time
from pathlib import Path
from typing import Any

GUIDE_LABEL = {
    'kind': 'editorial-guide',
    'note': ('Editorial guide — not a live data feed. Rights change and '
             'per-match channels/commentators are announced by networks '
             'close to matchday; verify with the broadcaster.'),
}
DEFAULT_REGION = 'MENA'
_LOCKS: dict[str, threading.Lock] = {}


def _lock_for(path: Path) -> threading.Lock:
    key = str(path)
    if key not in _LOCKS:
        _LOCKS[key] = threading.Lock()
    return _LOCKS[key]


def _clean_channels(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [part.strip() for part in value.split(',')]
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if str(v).strip()][:12]


class BroadcastGuide:
    def __init__(self, path):
        self.path = Path(path)

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {'entries': [], 'match_overrides': []}
        if not isinstance(data, dict):
            return {'entries': [], 'match_overrides': []}
        data.setdefault('entries', [])
        data.setdefault('match_overrides', [])
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tmp, self.path)

    # -- league entries -------------------------------------------------
    def list_entries(self, region: str | None = None) -> list[dict]:
        entries = self._load()['entries']
        if region:
            entries = [e for e in entries
                       if str(e.get('region', '')).upper() == region.upper()]
        return sorted(entries, key=lambda e: (str(e.get('region', '')),
                                              str(e.get('league', ''))))

    def upsert_entry(self, entry: dict, origin: str = 'admin') -> dict:
        league = str(entry.get('league') or '').strip()
        region = str(entry.get('region') or DEFAULT_REGION).strip().upper()
        if not league:
            raise ValueError('league is required')
        record = {'league': league, 'region': region,
                  'channels': _clean_channels(entry.get('channels')),
                  'streaming': _clean_channels(entry.get('streaming')),
                  'note': str(entry.get('note') or '').strip(),
                  'origin': str(entry.get('origin') or origin),
                  'updated_at': int(time.time())}
        with _lock_for(self.path):
            data = self._load()
            data['entries'] = [e for e in data['entries']
                               if not (str(e.get('league', '')).casefold() == league.casefold()
                                       and str(e.get('region', '')).upper() == region)]
            data['entries'].append(record)
            self._save(data)
        return record

    def delete_entry(self, league: str, region: str = DEFAULT_REGION) -> bool:
        with _lock_for(self.path):
            data = self._load()
            before = len(data['entries'])
            data['entries'] = [e for e in data['entries']
                               if not (str(e.get('league', '')).casefold() == str(league).casefold()
                                       and str(e.get('region', '')).upper() == region.upper())]
            if len(data['entries']) == before:
                return False
            self._save(data)
            return True

    # -- per-match overrides ---------------------------------------------
    def upsert_override(self, override: dict) -> dict:
        match_id = str(override.get('match_id') or '').strip()
        if not match_id:
            raise ValueError('match_id is required')
        region = str(override.get('region') or DEFAULT_REGION).strip().upper()
        record = {'match_id': match_id, 'region': region,
                  'channels': _clean_channels(override.get('channels')),
                  'commentator': str(override.get('commentator') or '').strip() or None,
                  'note': str(override.get('note') or '').strip(),
                  'updated_at': int(time.time())}
        with _lock_for(self.path):
            data = self._load()
            data['match_overrides'] = [o for o in data['match_overrides']
                                       if not (o.get('match_id') == match_id
                                               and str(o.get('region', '')).upper() == region)]
            data['match_overrides'].append(record)
            self._save(data)
        return record

    def delete_override(self, match_id: str, region: str = DEFAULT_REGION) -> bool:
        with _lock_for(self.path):
            data = self._load()
            before = len(data['match_overrides'])
            data['match_overrides'] = [o for o in data['match_overrides']
                                       if not (o.get('match_id') == str(match_id)
                                               and str(o.get('region', '')).upper() == region.upper())]
            if len(data['match_overrides']) == before:
                return False
            self._save(data)
            return True

    # -- resolution -------------------------------------------------------
    def for_match(self, league: str | None, match_id: str,
                  region: str = DEFAULT_REGION) -> dict:
        """Resolve what to show for one match: the per-match override wins
        field by field; anything it leaves empty falls back to the league
        guide entry. Commentators only ever come from an override."""
        region = str(region or DEFAULT_REGION).upper()
        data = self._load()
        entry = next((e for e in data['entries']
                      if str(e.get('league', '')).casefold() == str(league or '').casefold()
                      and str(e.get('region', '')).upper() == region), None)
        override = next((o for o in data['match_overrides']
                         if o.get('match_id') == str(match_id)
                         and str(o.get('region', '')).upper() == region), None)
        channels = (override or {}).get('channels') or (entry or {}).get('channels') or []
        streaming = (entry or {}).get('streaming') or []
        return {
            'league': league, 'region': region,
            'channels': channels,
            'streaming': streaming,
            'commentator': (override or {}).get('commentator'),
            'channels_source': ('match-override' if (override or {}).get('channels')
                                else 'league-guide' if channels else None),
            'entry_note': (entry or {}).get('note'),
            'override_note': (override or {}).get('note'),
            'updated_at': max((entry or {}).get('updated_at') or 0,
                              (override or {}).get('updated_at') or 0) or None,
            'guide': GUIDE_LABEL,
        }
