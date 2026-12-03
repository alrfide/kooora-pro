# Multi-Provider Data Layer — PROVIDERS.md (Iteration 53)

Mandate: **no single data source**. Each provider owns a domain, every
record lands in ONE canonical store, and de-duplication is enforced by
`services/api/providers/identity.py` + `services/api/sync/multi_provider.py`.

## Providers, domains and verification

| Provider | Domain of responsibility | Key? | Verified live |
|---|---|---|---|
| `espn` | Live scores, fixtures/results, standings for 22 leagues; match-centre events, lineups, statistics, venues; league news | No (unofficial public API) | 2026-11-27 (Phase 1), re-verified continuously by production syncs |
| `openligadb` | German football: Bundesliga + 2. Bundesliga fixtures, results (with goal scorers) and tables — independent cross-check/second source for German data | No | **2026-11-28**: `getmatchdata/bl1`, `getmatchdata/bl1/2026/10`, `getbltable/bl1/2025` → HTTP 200 with real current-season data |
| `thesportsdb` | Club & player METADATA only: badges, stadiums/venues, formed year, alternate names, squad lists, player bios | Free tier, documented public test key `123` (env `THESPORTSDB_KEY` overrides). The retired key `3` returns HTTP 403 — do not use it | **2026-11-28**: `searchteams.php?t=Arsenal` and `lookup_all_players.php?id=133604` → HTTP 200 with full records (incl. `idESPN` cross-reference) |
| `api-football` | Licensed production path for live fixtures when a key is configured | Yes (`APIFOOTBALL_KEY`) | Only when configured |
| `football-json` | **Historical backbone** (Phase 2): complete past seasons' fixtures/results for the major leagues; feeds the canonical store so predictions/ratings get real history | No — CC0-1.0 (public domain, commercial use allowed) | **2026-11-28**: season files 2022-23..2025-26 fetched live from GitHub raw; schema verified incl. the Serie A bare-list score variant |
| `football-data` | Independent fixtures/results/standings cross-check (v4) | **Free token required** (`FOOTBALL_DATA_TOKEN`) — owner registration | Adapter built + fixture-tested, **DISABLED**: makes zero network calls while the token is unset |

Sync scripts: `services/workers/sync_espn.py`, `services/workers/sync_openligadb.py`,
`services/workers/sync_thesportsdb.py`, `services/workers/sync_football_json.py`,
`services/workers/sync_football_data.py` (disabled no-op until token exists).
Each is idempotent and safe to re-run.

## De-duplication contract

* **Match key** — `team_key(home) | team_key(away) | UTC date | league_key`.
  `team_key` lower-cases, strips accents (München→munchen), drops generic
  club tokens (FC, SC, SV, VfL, TSG, numeric tokens…) and applies token
  aliases (munchen→munich, koln→cologne). So ESPN's "Bayern Munich" and
  OpenLigaDB's "FC Bayern München" are the same club, and their
  2026-11-20 Bundesliga fixture is the same match.
* **Merge, never duplicate** — a record whose key already exists merges
  into the stored canonical record (which keeps its original id).
  `sources` maps every contributing provider to its own record id;
  `field_sources` records which provider supplied each winning field.
* **Field priority** (earlier wins; a null never overwrites a value):
  scores/status/minute/kickoff → espn > api-football > openligadb;
  venue/badges → thesportsdb > espn; league/country → espn > openligadb.
  Full table: `services/api/providers/base.py::FIELD_PRIORITY`.
* **Events** union by (minute, type, player, team) — no duplicated goals.
* **Proof** — `tests/integration/test_iteration53.py`: an OpenLigaDB sync over a
  store already holding the same ESPN fixture inserts 0 records and the
  match count is unchanged; a second identical sync inserts 0 and
  merges 0 (fully unchanged).

## FreeSportsDataEngine (Phase 2)

`services/api/engine/` is the single entry point between HTTP handlers in
`services/api/server.py` and the provider layer — handlers no longer call
provider modules directly for the migrated surfaces:

* **Facade** (`services/api/engine/__init__.py`): `FreeSportsDataEngine`
  exposes domain methods only — `standings()`, `news_for_leagues()`,
  `summary()`, plus stored catalogue reads `fixtures()` / `results()` /
  `live_scores()` / `historical(season, league)`. Providers resolve through
  `services/api/providers/base.py::REGISTRY`; every fetch is wrapped in
  retry with exponential backoff and recorded into provider health.
* **Cache policy** (`services/api/engine/cache_policy.py`): `DomainCache`
  replaces the old flat 30 s TTL with per-domain freshness — live scores
  30 s, today's fixtures 120 s, future fixtures 1 h, **final results: no
  expiry (archive tier)**, standings 15 min (also invalidated whenever a
  provider refresh stores new results), news 30 min, live match summaries
  120 s, finished-match summaries 24 h, metadata 24 h, **walk-forward
  evaluations 6 h** (`evaluation`, keyed by a history fingerprint and
  invalidated by `note_results_changed()` when results land or a provider
  refresh stores new data). Envelopes carry `source`/`fetched_at`
  provenance; stale entries are served labelled `stale: true` with their
  original `updated_at` while a single background refresh runs — never as
  live data.
* **Health** (`services/api/engine/health.py`): `ProviderHealth` tracks
  per-provider last success/failure, last error, latency and consecutive
  failures → `unknown` / `healthy` / `degraded` (1–2 failures) / `down`
  (3+ failures). A snapshot is exposed on `/api/health` as `engine`
  (with `providers` and `domains`); failures are also persisted into the
  canonical store's `sync_run`/`sync_error` tables.
* **Retry/backoff** (`services/api/engine/retry.py`): two extra attempts
  by default, exponential delays (0.25 s doubling, capped at 4 s, small
  jitter) and the last exception re-raised unchanged so callers keep
  their existing fallbacks. Sleep, clock and jitter are injectable, so
  the schedule is testable without waiting or network.
* **`/api/news` fan-out fixed** — was a serial 22-league live fetch on a
  30 s cache (9.57 s measured). Now per-league 30-min caching,
  concurrent cold fetches, per-league failure isolation, and
  `source`/`updated_at`/`stale` provenance in the response.

## Intelligence surfaces on stored evidence (Phase 5)

No new provider is involved in these surfaces — they read only what the
providers above already persisted, and every derived field is labelled:

* `services/api/player_leaderboards.py` is the single goals/assists
  derivation for `/api/stats/top-scorers` and `/api/stats/top-assists`.
  Goals are explicit goal/penalty-goal events; assists are the `assist`
  name recorded on a goal event in the canonical ESPN payload (the primary
  events table has no assist column), never inferred. Both boards now use
  the same rule and response envelope (`metric`, `rank`, `teams`, provenance).
* `services/api/derived_players.py` supplies
  `/api/catalog/players` (list and detail) and `ScoutingEngine.profiles()`
  with `derived-from-stored-lineups` profiles when canonical player
  entities are absent. Identity is the recorded (name, team) pair, not a
  canonical id; appearances count only players who actually entered a
  match; per-90 fields stay `null` because exact minutes are not recorded.
  Full contract: `docs/PHASE5_INTELLIGENCE.md`.

## Historical database (football.json)

Default import set — deliberately bounded so a full import takes
seconds: leagues **en.1, es.1, it.1, de.1, fr.1** (the five that map
1:1 onto the ESPN top-5) × seasons **2022-23, 2023-24, 2024-25,
2025-26** = 20 static files, ~5,800 matches. The archive itself
reaches back to 2010-11 and 23 league files/season; widen with
`services/workers/sync_football_json.py --seasons ... --leagues ...`.
Club names are mapped to the platform vocabulary (verified alias
table in `services/api/providers/football_json.py`) so historical
records merge with — never duplicate — live-provider records for the
same fixture.

## ESPN call budget (Phase 2)

ESPN rejects multi-day scoreboard ranges, so cost = leagues × days
per run. The old production loop re-fetched the full 11-day × 22
window every 15 min: **242 calls/run ≈ 23,232 calls/day**. The new
deployment loop (`infra/docker/start-free.sh`) splits the cadence:

| Sync | Window | Calls/run | Cadence | Calls/day |
|---|---|---|---|---|
| ESPN recent | today..tomorrow (2 days × 22) | 44 | every 30 min | 2,112 |
| ESPN full window | −7..+7 days (15 × 22) | 330 | every 6 h | 1,320 |
| OpenLigaDB | 2 season files | 2 | every 6 h (+ first pass) | ~8 |
| football.json | 20 static files | 20 | first pass after boot | ~20 |
| TheSportsDB | per-club batch | ~2/club | every 7 days | — |
| TheSportsDB top-up | 3 clubs/tick | ~6–9 | every 30 min (sqlite mode) | ≤ ~432 while converging, 0 at steady state |

**Scheduled ESPN total ≈ 3,432 calls/day — an ~85% cut.** The 7-day-back
window (cycle 102, 2026-12-03) exists so a container restart — which wipes
the ephemeral sqlite store — restores club squads (derived from persisted
ESPN lineups) for every club that played within the last week, instead of
only the last 3 days: after the Dec-2 restart Inter and PSG showed empty
squads because their last matches were 4+ days back. The boot first pass
fetches the same 7-day window before the player-enrichment pass. The
metadata top-up (cycle 111, 2026-12-03) exists for the same restart
reason: the boot metadata run fires all clubs at once on the shared
free TheSportsDB test key and dies partway (after the 06:15Z deploy it
landed 4 clubs and the canonical store froze at 34 entities), so 3
clubs per 30-min tick -- skip-existing, `--limit` counting attempted
clubs only -- converge the directory without re-creating the burst. Live-day
freshness does not depend on the loop: the gateway's own
stale-while-revalidate refresh serves `/api/matches` and is bounded
by traffic, and finished days (immutable) are never re-fetched by
the recent window at all.

## CI gate (Phase 2)

The monorepo ships exactly one workflow, `.github/workflows/ci.yml`,
which calls the single gate definition `infra/ci/gates.py`: `static`,
`unit`, `integration` and `e2e` jobs on pushes to `main` and pull
requests, plus an `images` job that builds both Dockerfiles and
smoke-tests the gateway and admin console. It runs tests and static/
data checks only — it does **not** schedule provider syncs. Real
scheduling is the in-container loop in `infra/docker/start-free.sh`.

**Honest blocker:** GitHub Actions runners are ephemeral, so scheduled
syncs would persist nothing until a free persistent Postgres (Neon or
Supabase) is provisioned — that needs the owner's signup. This
repository has no scheduled sync or backup workflows; any future
scheduled persistence must wait for `KOOORA_PERSISTENT_DB_CONFIGURED=true`
and the `PRIMARY_DATABASE_URL` secret. Until then the in-container
loop above is the only real scheduler, and historical data is never
claimed to be durably scheduled by CI.

## Club hubs

`GET /api/teams/<id>/hub` (id, slug or name) aggregates one club:
profile (+ TheSportsDB metadata when synced), squad (stored ESPN
lineup appearances first, TheSportsDB roster records filling in),
upcoming fixtures, recent results, form and top scorers — computed
only from stored records, with the scope stated in the response.
The SPA opens the same hub in a tabbed view (Overview / Squad /
Fixtures / Results) when any team name is clicked.

## Cold start & performance

* The gateway serves stored data IMMEDIATELY at boot: when a provider
  cache is cold but the database holds matches, `/api/matches` returns
  the stored catalogue at once and refreshes in the background
  (stale-while-revalidate at boot). No request ever blocks on a
  provider sync when stored data exists. Measured locally
  (297 stored matches, ESPN mode, cold process): **33.3s → ~0.005s**
  for the first `/api/matches` after boot.
* `GET /api/health/ping` is a featherweight liveness endpoint (no DB,
  no provider calls) for keep-alive pings and platform health checks.
* Keep-alive on the Render free backup: point any free external
  pinger (cron-job.org, UptimeRobot) at `/api/health/ping` every
  10 minutes, or run `services/workers/keep_alive.py <base-url>` from cron.
* **Northflank is the primary host** (owner's decision): always-on,
  no sleep. Deployment spec: `infra/deploy/northflank.yaml`; steps:
  `docs/NORTHFLANK.md`.

## Capability registry and offline fallback (Phase 9)

`services/api/providers/registry.py` adds credential-aware selection on top of
`base.REGISTRY`:

- `selection(domain)` orders providers that own a domain and filters out
  key-requiring providers whose key is absent.
- `DATA_PROVIDER` marks the preferred live source, but a missing key never
  silently selects it.
- `describe()` returns a secret-free inventory for diagnostics (capabilities,
  domains, `configured` boolean).
- `fallback(domain)` returns the best configured provider, or `seed` when the
  deployment is fully offline.

`python services/workers/sync_espn.py` and the sibling sync workers remain the
only network-writing paths. Reads always use stored records first; see
`docs/SEEDS.md` for the deterministic catalog used when even the provider
layer is unavailable..
