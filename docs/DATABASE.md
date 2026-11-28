# Database, migrations and session storage (Phase 5)

## Versioned PostgreSQL migrations

Migrations live in `database/migrations/` as numbered `NNN_name.up.sql` /
`NNN_name.down.sql` pairs. `database/migrate.py` is the only runner:

```powershell
python database/migrate.py verify          # pairs valid, no DB needed
python database/migrate.py status          # applied vs pending
python database/migrate.py up              # apply all pending
python database/migrate.py up 3            # stop at version 3
python database/migrate.py down 1          # roll back 4, 3, then 1+ are left
```

- Connection string: `PRIMARY_DATABASE_URL` (or `POSTGRES_URL`, or `--dsn`).
- Requires psycopg 3 (`requirements-postgres.txt`). Nothing is installed at
  import time; missing config/psycopg fails fast with an explicit message.
- Each migration runs in one transaction; `BEGIN`/`COMMIT` lines in SQL files
  are stripped because the runner owns transaction control.
- Applied versions are recorded in `kooora_schema_migrations(component='schema')`.
- `002_fan_accounts_legacy.sql` has no up/down pair and is deliberately ignored:
  its `fan_*` tables never matched the app. `003_primary_store.up.sql` is the
  authoritative runtime schema and `services/api/db.py` reads that file
  directly, so the reviewed migration and live DDL cannot drift.
- The down scripts drop tables in reverse dependency order and never drop the
  bookkeeping table.

### Indexes

`001` creates canonical-entity indexes, `003` creates the application indexes
(matches by kickoff, events by match, notifications by user, favorites lookup,
editorial reports, community tables), and `004_query_indexes` adds covering
indexes for the new batched queries:

| Index | Serves |
| --- | --- |
| `idx_favorites_entity_user(entity_type, entity_id, user_id)` | notification fan-out join |
| `idx_community_reactions_post_reaction(post_id, reaction)` | one-shot reaction aggregation |
| `idx_community_votes_poll_option(poll_id, option_index)` | one-shot poll tally |
| `idx_matches_source_kickoff(source, kickoff)` | provider-scoped fixture lists |
| `idx_users_active(active)` | active-user filters |

`004_query_indexes.down.sql` drops exactly those indexes.

## No N+1 reads on hot paths

- `notify_followers()` in `services/api/server.py` creates all eligible
  notifications with a single `INSERT ... SELECT` that joins `favorites` and
  `notification_preferences`; previously it ran one preference query per user.
- `poll_results()` aggregates all poll votes with one grouped query plus one
  "my vote" query per request; previously both ran per poll. Both the public
  and authenticated HTTP branches call the same helper.
- Community post reactions are aggregated with one grouped query plus one
  "my reaction" query for the whole page, not per post.
- `liked_by_me` was already batched with an `IN (...)` query.

Tests assert the query counts: `tests/unit/test_phase5_database.py` uses a
counting connection, and `tests/integration/test_phase5_queries.py` verifies the
HTTP responses.

## Redis sessions when `REDIS_URL` is present

`services/api/auth/session_store.py` backs both admin tokens (`TOKENS`) and fan
tokens (`USER_TOKENS`) with the same `SessionStore`:

- With `REDIS_URL` and a reachable Redis, sessions live in Redis with per-key
  TTLs (`SETEX`), JSON payloads and namespace prefixes. Horizontal instances
  then share login state.
- Without `REDIS_URL` (or if Redis is unreachable), the store falls back to the
  process-local map with the same mapping API and expiry semantics.
- `SESSION_STORE_REQUIRE_REDIS=true` turns fallback off: requests fail closed
  with an explicit error instead of silently using local sessions.
- `/api/health/ready` reports `sessions_shared` / `session_backend`, and
  multi-instance readiness requires **both** PostgreSQL and Redis-backed
  sessions.

`tests/unit/test_phase5_database.py` exercises Redis selection, TTLs, expiry,
fallback and fail-closed behavior with an in-memory fake Redis client.
