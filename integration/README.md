# Integration layer contract (design handoff)

This directory documents the boundary between two existing products. It intentionally does not claim a live gateway exists. Implement the gateway as an independent NestJS module/service or a small separate service, with read-only adapters initially.

## Stable identity
Persist external identity mapping with unique `(source_system, entity_type, external_id)`. Internal IDs must be UUIDs. Names are labels, never primary keys.

## Read adapter contracts
- `FootballProviderAdapter`: fixtures, leagues, standings, teams, provider status and `observed_at`.
- `MatchroomEditorialAdapter`: matchroom fixtures, squads, lineups, event timeline, manual stats and editorial status.
- `IdentityResolver`: explicit mappings only; unresolved matches are not merged.
- `UnifiedFixture`: internal ID, source, external ID, competition, home/away identity, kickoff, status, score, events, source timestamp, fetched timestamp, provenance.

## Conflict policy
Provider owns external live score/status; Matchroom owns manually edited lineup, commentary, and editorial annotations. A manual matchroom fixture must not be overwritten by provider sync. Conflicting identity or stale timestamps go to a review queue. Event ingestion is idempotent using `(source, fixture_external_id, event_external_id)`.

## Security
Service-to-service auth, read-only credentials for source adapters, schema validation, rate limiting, structured audit events, no provider keys in browser payloads.


## Iteration 16 — read-only upstream verification

`JsonRestClient.test_connection()` now performs a bounded GET against the configured fixture endpoint, validates the JSON envelope and first-page record types, and returns a record count. It does not write to the canonical store or claim that a source is connected merely because its URL/token exists.

Run `python scripts/check_upstreams.py` from the project root after setting `OPENMATCHROOM_URL` and/or `FOOTBALL_PORTAL_URL` (and any required path/auth variables). The command is read-only. It reports unconfigured sources separately from failed connectivity. Never place provider tokens in browser code or commit `.env` secrets.
\n\n## Live update delivery\n\nThe gateway exposes Server-Sent Events at `/api/stream`. Local match and event writes increment a process-local revision and wake connected clients immediately. A 15-second bounded refresh remains in place to detect upstream provider changes; keepalive comments preserve idle connections. This is one-way server push, not a WebSocket transport, and upstream live data still requires a configured provider.\n\n## Data quality\n\n`integration.quality.audit_store(store)` performs a read-only audit and only compares cross-source fixture scores where an explicit canonical link already exists. It never auto-merges identities.\n