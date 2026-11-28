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

Sync scripts: `scripts/sync_espn.py`, `scripts/sync_openligadb.py`,
`scripts/sync_thesportsdb.py`. Each is idempotent and safe to re-run.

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
