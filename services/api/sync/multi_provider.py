"""De-duplicating upsert of provider records into the primary store.

Iteration 53: every provider sync (ESPN included, going forward) can
route its records through here. Records are indexed by their canonical
match identity (services.api.providers.identity.match_key); a record
whose key already exists in the store — from ANY provider — is MERGED
into the stored canonical record (keeping its id) instead of being
inserted as a duplicate. Re-running any sync therefore reports
inserted=0 for already-known matches, which the test suite proves.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from services.api.providers.identity import match_key, merge_match


def load_stored_matches(connect: Callable) -> list[dict]:
    with connect() as c:
        rows = c.execute('SELECT payload FROM matches').fetchall()
    out = []
    for row in rows:
        try:
            payload = json.loads(row['payload'])
        except (TypeError, ValueError, KeyError, IndexError):
            continue
        if isinstance(payload, dict) and payload.get('home') and payload.get('away'):
            out.append(payload)
    return out


def upsert_records(connect: Callable, save_match: Callable,
                   records: list[dict], source: str) -> dict[str, Any]:
    """Insert new matches, merge known ones. Returns auditable counts."""
    index: dict[str, dict] = {}
    for stored in load_stored_matches(connect):
        index.setdefault(match_key(stored), stored)
    inserted = merged_count = unchanged = 0
    merged_pairs: list[dict] = []
    with connect() as c:
        for record in records:
            key = match_key(record)
            current = index.get(key)
            if current is None:
                if 'sources' not in record:
                    # Stamp full provenance at insert (the same fields
                    # merge_match would add) so a later self-merge is a
                    # true no-op — re-syncs are fully idempotent.
                    record = {**record,
                              'sources': {source: record.get('id')},
                              'source_history': [source],
                              'field_sources': {f: source for f in
                                                ('home_score', 'away_score', 'status',
                                                 'minute', 'kickoff', 'league', 'country',
                                                 'venue', 'home_logo', 'away_logo')
                                                if record.get(f) is not None}}
                save_match(c, record, source)
                index[key] = record
                inserted += 1
                continue
            merged, changed = merge_match(current, record)
            index[key] = merged
            if changed:
                save_match(c, merged, merged.get('source') or source)
                merged_count += 1
                merged_pairs.append({'canonical_id': merged.get('id'),
                                     'merged_from': record.get('id'),
                                     'source': record.get('source')})
            else:
                unchanged += 1
    return {'source': source, 'fetched': len(records), 'inserted': inserted,
            'merged': merged_count, 'unchanged': unchanged,
            'merged_pairs': merged_pairs}
