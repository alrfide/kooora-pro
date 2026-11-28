# Multi-Provider Data Layer — PROVIDERS.md (Iteration 53)

Mandate: **no single data source**. Each provider owns a domain, every
record lands in ONE canonical store, and de-duplication is enforced by
`integration/providers/identity.py` + `integration/sync/multi_provider.py`.

## Providers, domains and verification

| Provider | Domain of responsibility | Key? | Verified live |
|---|---|---|---|
| `espn` | Live scores, fixtures/results, standings for 22 leagues; match-centre events, lineups, statistics, venues; league news | No (unofficial public API) | 2026-11-27 (Phase 1), re-verified continuously by production syncs |
| `openligadb` | German football: Bundesliga + 2. Bundesliga fixtures, results (with goal scorers) and tables — independent cross-check/second source for German data | No | **2026-11-28**: `getmatchdata/bl1`, `getmatchdata/bl1/2026/10`, `getbltable/bl1/2025` → HTTP 200 with real current-season data |
| `thesportsdb` | Club & player METADATA only: badges, stadiums/venues, formed year, alternate names, squad lists, player bios | Free tier, documented public test key `123` (env `THESPORTSDB_KEY` overrides). The retired key `3` returns HTTP 403 — do not use it | **2026-11-28**: `searchteams.php?t=Arsenal` and `lookup_all_players.php?id=133604` → HTTP 200 with full records (incl. `idESPN` cross-reference) |
| `api-football` | Licensed production path for live fixtures when a key is configured | Yes (`APIFOOTBALL_KEY`) | Only when configured |
| `football-json` | **Historical backbone** (Phase 2): complete past seasons' fixtures/results for the major leagues; feeds the canonical store so predictions/ratings get real history | No — CC0-1.0 (public domain, commercial use allowed) | **2026-11-28**: season files 2022-23..2025-26 fetched live from GitHub raw; schema verified incl. the Serie A bare-list score variant |
| `football-data` | Independent fixtures/results/standings cross-check (v4) | **Free token required** (`FOOTBALL_DATA_TOKEN`) — owner registration | Adapter built + fixture-tested, **DISABLED**: makes zero network calls while the token is unset |

Sync scripts: `scripts/sync_espn.py`, `scripts/sync_openligadb.py`,
`scripts/sync_thesportsdb.py`, `scripts/sync_football_json.py`,
`scripts/sync_football_data.py` (disabled no-op until token exists).
Each is idempotent and safe to re-run.

Explicitly **rejected** in the Phase 1 audit (license): StatsBomb
Open Data (user agreement forbids distribution/commercial use) and
Open Matchday (explicitly non-commercial). Neither is imported into
the product, in any form.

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
  Full table: `integration/providers/base.py::FIELD_PRIORITY`.
* **Events** union by (minute, type, player, team) — no duplicated goals.
* **Proof** — `tests/test_iteration53.py`: an OpenLigaDB sync over a
  store already holding the same ESPN fixture inserts 0 records and the
  match count is unchanged; a second identical sync inserts 0 and
  merges 0 (fully unchanged).

## FreeSportsDataEngine (Phase 2)

`integration/engine/` is the single entry point between HTTP handlers
and providers — handlers no longer call provider modules directly for
the migrated surfaces:

* **Facade** (`engine/__init__.py`): domain methods only —
  `standings()`, `news_for_leagues()`, `summary()`, plus stored
  catalogue reads `fixtures()` / `results()` / `live_scores()` /
  `historical(season, league)`. Providers resolve through
  `providers/base.py::REGISTRY`; every fetch is wrapped in retry with
  exponential backoff and recorded into provider health.
* **Health** (`engine/health.py`): per-provider last success/failure,
  latency, consecutive failures → `healthy` / `degraded` / `down`,
  exposed on `/api/health` as `engine`. Failures are also persisted
  into the canonical store's `sync_run`/`sync_error` tables.
* **Cache policy** (`engine/cache_policy.py`): per-domain freshness
  replacing the old flat 30 s TTL — live scores 30 s, today's
  fixtures 120 s, future fixtures 1 h, **final results: no expiry
  (archive tier)**, standings 15 min (also invalidated whenever a
  provider refresh stores new results), news 30 min, live match
  summaries 120 s, finished-match summaries 24 h, metadata 24 h.
  Stale entries are served labelled `stale: true` with their original
  `updated_at` while a background refresh runs — never as live data.
* **`/api/news` fan-out fixed**: was a serial 22-league live fetch on
  a 30 s cache (9.57 s measured). Now per-league 30-min caching,
  concurrent cold fetches, per-league failure isolation, and
  `source`/`updated_at`/`stale` provenance in the response.

## Historical database (football.json)

Default import set — deliberately bounded so a full import takes
seconds: leagues **en.1, es.1, it.1, de.1, fr.1** (the five that map
1:1 onto the ESPN top-5) × seasons **2022-23, 2023-24, 2024-25,
2025-26** = 20 static files, ~5,800 matches. The archive itself
reaches back to 2010-11 and 23 league files/season; widen with
`scripts/sync_football_json.py --seasons ... --leagues ...`.
Club names are mapped to the platform vocabulary (verified alias
table in the provider) so historical records merge with — never
duplicate — live-provider records for the same fixture.

## ESPN call budget (Phase 2)

ESPN rejects multi-day scoreboard ranges, so cost = leagues × days
per run. The old production loop re-fetched the full 11-day × 22
window every 15 min: **242 calls/run ≈ 23,232 calls/day**. The new
deployment loop (`free/start-free.sh`) splits the cadence:

| Sync | Window | Calls/run | Cadence | Calls/day |
|---|---|---|---|---|
| ESPN recent | today..tomorrow (2 days × 22) | 44 | every 30 min | 2,112 |
| ESPN full window | −3..+7 days (11 × 22) | 242 | every 6 h | 968 |
| OpenLigaDB | 2 season files | 2 | every 6 h (+ first pass) | ~8 |
| football.json | 20 static files | 20 | first pass after boot | ~20 |
| TheSportsDB | per-club batch | ~2/club | every 7 days | — |

**Scheduled ESPN total ≈ 3,080 calls/day — an ~87% cut.** Live-day
freshness does not depend on the loop: the gateway's own
stale-while-revalidate refresh serves `/api/matches` and is bounded
by traffic, and finished days (immutable) are never re-fetched by
the recent window at all.

## GitHub Actions (Phase 2)

`.github/workflows/` now ships with the repo: `ci.yml` (test suite),
`sync-fixtures.yml` (6-hourly), `sync-history.yml` (weekly football.json
import + idempotency proof + duplicate scan), `sync-metadata.yml`
(weekly TheSportsDB), `validate.yml` (tests + data-integrity gate),
`backup.yml` (daily). All sync jobs are idempotent and guarded by a
`concurrency` group.

**Honest blocker:** Actions runners are ephemeral, so scheduled
syncs persist nothing until a free persistent Postgres (Neon or
Supabase) is provisioned — that needs the **owner's signup**. Until
repository variable `KOOORA_PERSISTENT_DB_CONFIGURED=true` and the
`PRIMARY_DATABASE_URL` secret exist, the sync workflows run the same
pipelines against throwaway stores as end-to-end proofs (clearly
labelled in each run) and the backup workflow is a no-op with a
notice. In the meantime the in-container loop above does the real
scheduling on the deployment.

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
  10 minutes, or run `scripts/keep_alive.py <base-url>` from cron.
* **Northflank is the primary host** (owner's decision): always-on,
  no sleep. Deployment spec: `free/northflank.yaml`; steps:
  `free/northflank.md`.
