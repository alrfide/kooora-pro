# API / integration layer

This directory contains the live Python gateway (`server.py`), the primary store
adapter (`db.py`), provider adapters, sync engines and domain modules. The
contracts below describe the boundary between provider data and editorial data;
read-only adapters and explicit identity links remain the rule. Domain-specific
routes are split into the `matches/`, `leagues/`, `players/`, `teams/`,
`news/`, `community/`, `ratings/` and `admin/` subpackages (Phase 3).
The published rating engine lives in `ratings_engine.py`; the `ratings/`
package re-exports it so legacy callers keep working (Phase 10).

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

Run `python services/workers/check_upstreams.py` from the project root after setting `OPENMATCHROOM_URL` and/or `FOOTBALL_PORTAL_URL` (and any required path/auth variables). The command is read-only. It reports unconfigured sources separately from failed connectivity. Never place provider tokens in browser code or commit `.env` secrets.
\n\n## Live update delivery\n\nThe gateway exposes Server-Sent Events at `/api/stream`. Local match and event writes increment a process-local revision and wake connected clients immediately. A 15-second bounded refresh remains in place to detect upstream provider changes; keepalive comments preserve idle connections. This is one-way server push, not a WebSocket transport, and upstream live data still requires a configured provider.\n\n## Data quality\n\n`services.api.quality.audit_store(store)` performs a read-only audit and only compares cross-source fixture scores where an explicit canonical link already exists. It never auto-merges identities.\n