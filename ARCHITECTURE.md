# KOOORA PRO — Architecture

This is the authoritative map of the refactored monorepo. It records what each
component owns, how a request travels through it, and which invariants the
test suite enforces. Implementation details live in the linked `docs/*.md`.

## 1. Principles

1. **One canonical store, explicit provenance.** A fixture exists once.
   Provider records are merged into it through stable identity keys; names are
   labels, never primary keys. No silent auto-merge on unresolved identity.
2. **No single data source.** Capability-owning providers feed the same store;
   a deterministic seed catalogue is the honest offline fallback.
3. **Fail closed, fail early.** Malformed or contradictory configuration stops
   the process at startup with a value-free error. Unknown roles, missing keys
   and incomplete multi-instance topology never degrade to "open".
4. **One definition of truth per concern.** One migration runner, one gate
   runner, one environment validator, one admin policy, one cache policy.
5. **Verify the shipped artifact.** SEO/i18n are checked against the real shell,
   the served HTML and the live handler — not by inspection.
6. **Free by default, optional scaling.** SQLite + in-process cache/sessions
   work with zero third-party packages; PostgreSQL and Redis are opt-in and
   become mandatory only for the topologies that require them.

## 2. Repository map

| Path | Responsibility |
| --- | --- |
| `apps/web/` | Public SPA shell, styles, self-hosted Cairo fonts, PWA manifest/icons, service worker, 16-locale client catalogue (`app.js`), lazy page modules in `views/`, monetization client. |
| `apps/admin/` | Standalone admin console bundle with its own design tokens and local Cairo fonts. Never included in the public web bundle. |
| `services/api/server.py` | Stdlib `ThreadingHTTPServer` gateway: legacy `/api/...` routes, SEO pages, SSE, static shell, health. |
| `services/api/http/` | `/api/v1/...` router, declarative schemas/validation, error mapping, legacy compat bridge, OpenAPI 3.1 + Swagger UI, cache policy. |
| `services/api/{matches,leagues,players,teams,news,community,ratings,admin,auth,system}/` | Phase 3 domain layers: `router → controller → service → repository`. |
| `services/api/providers/` | Registry/capabilities, `identity.py`, `espn`, `openligadb`, `thesportsdb`, credential-aware `registry.py`, `ratings_engine.py` (published rating model). |
| `services/api/persistence/`, `services/api/db.py` | Canonical store and primary store adapters (SQLite reference, PostgreSQL option), probe and migrations DDL source. |
| `services/api/cache/`, `services/api/auth/session_store.py`, `services/api/stream/` | Response cache, Redis/memory adapter, session store, distributed event bus. |
| `services/api/{seo_pages,seo_verify,monetization,newsroom,...}.py` | Cross-cutting domain engines: deep pages, verification, test-mode monetization, editorial reports, quality, widgets. |
| `services/api/{elo,predictions,player_leaderboards,derived_players,scouting}.py` | Intelligence layer: chronological Elo, O(n) walk-forward Poisson/Poisson-vs-Elo comparison under the engine's `evaluation` cache domain, one shared goals/assists derivation path, and a labelled scouting fallback built from stored lineups/events. |
| `services/workers/` | CLI jobs: provider syncs, push delivery, reports, social packs, admin hash/VAPID generators, perf/SEO/health checkers. |
| `database/migrations/`, `database/migrate.py`, `database/seed.py`, `database/seeds/` | Numbered up/down SQL, the only migration runner, idempotent deterministic seed loader. |
| `packages/config`, `packages/ui-kit`, `packages/shared-types` | Budget manifest (shell + every lazy view module), no-build component manifest, shared type placeholders. |
| `infra/docker/`, `infra/deploy/`, `infra/ci/` | Two images, deployment blueprints, the single CI gate definition. |
| `tests/{unit,integration,e2e}/`, `tests/fixtures/` | behavioural suites and recorded real provider payloads. |

## 3. Runtime topology

### Single instance (default)

```
browser ──HTTP──> gateway (:8080)
                    ├─ static SPA shell (PUBLIC_DOMAIN rewrite + optional beacon)
                    ├─ /api/... legacy + /api/v1/... versioned JSON
                    ├─ /match|team|player|league|report/... server-rendered SEO
                    ├─ /sitemap*.xml, /robots.txt, /widget/today
                    └─ /api/stream (SSE)
                    ↓
              primary store (SQLite) + canonical store (SQLite)
              response cache / session store / event bus (in-process)
```

Zero install: `python services/api/server.py`. Admin runs as a **separate**
process/image (`python services/api/admin/app.py`, `:8081`) and proxies writes
through `API_UPSTREAM`; the gateway remains the only auth authority.

### Multi instance / distributed

`APP_TOPOLOGY` other than `single` requires, enforced at startup and in
`/api/health/ready`:

- `KOOORA_PRIMARY_BACKEND=postgres` with a DSN (shared fixtures/users);
- `REDIS_URL` plus `SESSION_STORE_REQUIRE_REDIS=true` (shared sessions);
- `STREAM_EVENTS_REQUIRE_REDIS=true` (cross-instance invalidations).

Readiness reports the precise unmet reason rather than a boolean lie. See
`docs/ENVIRONMENT.md` and `docs/DATABASE.md`.

## 4. Request lifecycle

1. **Environment** — `env.py` validated all variables before any subsystem
   read them (`ENVIRONMENT` on `server.py`).
2. **Admin gate** — `services/api/admin/auth.py` runs first. `/api/admin/login`
   is the only public admin path; every other admin path requires a staff
   session with an allowed role (`admin/editor/reviewer/analyst`) and returns
   `401`/`403` on failure.
3. **Cache lookup** — only allowlisted anonymous `GET`s are considered
   (`http/cache_policy.py`); `Authorization` or `Cache-Control: no-cache`
   bypasses it. Hits return `cached=true`.
4. **Versioned dispatch** — `/api/v1/...` goes to `http/dispatch.py`, which
   resolves a declarative route to `router → controller → service →
   repository`. Legacy `/api/...` handlers are reused through `http/compat.py`
   so the two surfaces cannot drift. Validation failures are uniform:
   `{"error":"validation_failed","issues":[...]}` with HTTP 400.
5. **Domain work** — services own business rules and call repositories only;
   repositories own storage. External providers are never read on a request:
   sync workers write records first, reads use the store.
6. **Response** — ETag/304, `Cache-Control`/CDN headers and generation-based
   invalidation are applied centrally (`docs/CACHING.md`). SSE clients wake on
   local writes and on Redis invalidation messages.

## 5. Data layer

- **Primary store** (`db.py`): users, fixtures, events, community, notifications.
  `003_primary_store.up.sql` is both the reviewed migration and the DDL the
  runtime reads, so declared and live schema cannot diverge.
- **Canonical store** (`persistence/store.py`): `canonical_entity`,
  `source_record`, `entity_link`, `sync_run`, `sync_error`. Writes are
  transactional upserts on stable IDs.
- **Identity** (`providers/identity.py`): explicit source identities,
  `match_key`/`merge_match`, field priorities from `providers/base.py`.
  `sync/multi_provider.py` makes repeated cross-provider syncs report
  `inserted=0` for known matches.
- **Migrations**: `database/migrate.py` owns transactions; `NNN_*.up.sql` /
  `*.down.sql` pairs; `002_fan_accounts_legacy.sql` is intentionally ignored.
- **Seeds** (`database/seed.py`): 4 leagues + 8 teams with `seed-*` IDs,
  `source=seed`, no live fields; re-running converges (no duplicates).
- **Hot paths**: fan-out notifications, poll tallies and reaction aggregation
  use grouped SQL instead of N+1 loops; covering indexes are in `004_query_indexes`.

## 6. Providers

`providers/base.py` declares each provider's **domain of responsibility**
(what it is authoritative for) and capabilities. `providers/registry.py`
selects usable providers for a domain: `DATA_PROVIDER` ranks the preferred
source first, but a key-requiring provider is filtered out without its key;
`describe()` is secret-free; `fallback()` returns `seed` when offline.

| Provider | Owns |
| --- | --- |
| `espn` | Live scores, fixtures/results, standings, match-centre enrichment (unofficial public API). |
| `openligadb` | German fixtures/results/tables — independent cross-check. |
| `thesportsdb` | Metadata only: badges, venues, squads, bios, cross-IDs. |
| `api-football` | Licensed live data when `APIFOOTBALL_KEY` is configured. |
| `seed` | Static reference directory for cold/offline stores; never live state. |

Sync workers are the only network-writing path. Full verification record:
`docs/PROVIDERS.md`, `docs/SEEDS.md`.

## 7. API and SEO surfaces

- **Versioned API**: `/api/v1/...`, OpenAPI 3.1 at `/api/v1/openapi.json`,
  Swagger UI at `/api/docs`. Declarative query/body schemas in
  `http/schemas.py`. 126 documented routes across 10 domains.
- **Legacy API**: `/api/...` remains available; versioned handlers reuse it via
  `http/compat.py` where migration is in progress.
- **Server-rendered SEO**: `/match/<id>`, `/team/<slug>`, `/player/<id>`,
  `/league/<slug>`, `/report/<id>` with SportsEvent/SportsTeam/Person/
  SportsLeague JSON-LD, canonical/OG/Twitter tags and honest `noindex` for
  demo or thin pages. `/sitemap.xml` is an index of five children; all URLs
  come from stored data and stay below the 50,000-URL protocol limit.
- **i18n**: 16 locales in the client; `setLang` switches `lang`/`dir` (RTL for
  Arabic), re-renders dynamic surfaces from cached state and falls back to
  English for untranslated keys.
- **Verification**: `services/api/seo_verify.py` + `services/workers/check_seo.py`
  check the shell, locale catalogue, JSON-LD, noindex policy, sitemaps and
  robots; strict mode rejects the placeholder host in **served** HTML. Live
  coverage is in `tests/integration/test_phase10_seo.py`. Details:
  `docs/SEO_I18N.md`.

## 8. Security and configuration

- Admin credentials: PBKDF2 hash (`create_admin_hash.py`) or a role-checked
  `ADMIN_ACCOUNTS_JSON`; no plaintext passwords, no browser-side role logic.
- Fan sessions: `SessionStore` with Redis when configured, process-local
  otherwise; require flags fail closed. No provider keys in browser payloads.
- `env.py` getters type and bound booleans, integers, numbers, enums and JSON;
  `validate()` aggregates dependency errors (DSNs, keys, VAPID pair, admin
  roles, connector numerics). Production/strict additionally requires a real
  `PUBLIC_DOMAIN`, admin credentials and a complete shared topology.
- Template: `.env.example`; optional driver: `requirements-postgres.txt`.

## 9. Quality gates

`infra/ci/gates.py` is the only gate definition used locally and by
`.github/workflows/ci.yml` (9 gates):

| Group | Gates |
| --- | --- |
| `static` | `compileall`, `perf-budget`, `seo:i18n`, both JS syntax checks, `migrations:verify` |
| `unit` / `integration` / `e2e` | `unittest discover` per suite; the `images` job then builds both Dockerfiles and smoke-tests them |

Optional Node checks skip locally when Node is absent; CI always installs it.
A green local `--group all` therefore means a green pipeline. See `docs/CI.md`,
`docs/PERFORMANCE.md`.

## 10. Deployment

- `infra/docker/` has the free single-container image and the standalone admin
  image; `infra/deploy/` holds Northflank (primary, always-on) and Render
  blueprints. `docs/FREE-LAUNCH_AR.md`, `docs/NORTHFLANK.md`, `docs/RENDER.md`,
  `docs/ADMIN_DEPLOYMENT.md` contain the operator steps.
- `PUBLIC_DOMAIN` is the canonical host for sitemap/canonical links; the shell
  template placeholder is rewritten at serve time. Search Console tag is in
  the shell; submitting the sitemap remains an owner task.
- No third-party analytics is injected unless `ANALYTICS_ENDPOINT` is set.

## 11. Refactoring history and final verification

### Phase 12 integration

The post-phase merge from `origin/main` (`18c8a83`) lands the Phase-2 data
layer at monorepo paths without replacing the staged docs:
`services/api/engine/` (`FreeSportsDataEngine`, `DomainCache`,
`ProviderHealth`, retry/backoff and stale-while-revalidate) is the single
facade for standings, news, summaries and stored catalogue reads.
`services/api/providers/football_json.py` supplies the CC0 historical
backbone and `services/api/providers/football_data.py` is a token-gated
cross-check disabled by default. Three workers —
`services/workers/sync_football_json.py`,
`services/workers/sync_football_data.py` and
`services/workers/validate_data.py` — join the staged first-pass, 30-min,
6-hourly and 7-day sync cadence in `infra/docker/start-free.sh`. The
ported Phase-2 tests live in `tests/unit/test_phase2_engine.py` and
`tests/integration/test_phase2_providers.py`; the de-duplication proof
remains `tests/integration/test_iteration53.py`. Details:
`docs/PROVIDERS.md`.

| Phase | Outcome | Tests after phase |
| --- | --- | --- |
| 1 | Monorepo layout, portable imports/docs | 19 |
| 2 | Standalone admin app/image, central admin gate | 34 |
| 5 | Numbered migrations, covering indexes, no-N+1, Redis sessions | 49 |
| 3 | Versioned API, 10 domain layers, OpenAPI 3.1 | 64 |
| 4 | Central cache policy, ETag/304, generation invalidation | 75 |
| 6 | Component manifest, enforced size/gzip budget | 80 |
| 7 | One CI gate definition + GitHub Actions | 88 |
| 8 | Typed environment validation, production fail-fast | 101 |
| 9 | Provider registry and deterministic seeds | 110 |
| 10 | SEO/i18n verification; ratings shadowing regression fixed | 131 |
| 11 | This document, stale doc references corrected | 131 |
| 12 | Post-phase integration: engine/providers/workers at monorepo paths, ported Phase-2 tests | 166 |
| 13 | Upstream Phase 5: Elo, model comparison, unified leaderboards, derived scouting, O(n) evaluation | 184 |
| 14 | Upstream redesign Stages 1–8 + overhaul Stages 1–2; LF-normalized performance budget | 215 |

### Phase 13 integration

The two upstream commits after `18c8a83` (`8d32735`, `190d08b`) are likewise
ported into monorepo paths rather than restoring the legacy `integration/`,
`scripts/` and `free/` trees. `services/api/elo.py` computes chronological
Elo from stored completed non-demo fixtures; `services/api/predictions.py`
now evaluates walk-forward in O(n) and compares Poisson, Elo and two honest
baselines on one shared test set, cached under the engine's new `evaluation`
domain (6 h, fingerprinted by history and invalidated by
`note_results_changed()`). `services/api/player_leaderboards.py` is the single
goals/assists derivation used by both `/api/stats` boards;
`services/api/derived_players.py` gives `/api/catalog/players` and
`/api/scouting/players` a clearly labelled fallback where the canonical
player import has not run. `infra/docker/start-free.sh` now imports the CC0
history first after a short head start, then the German cross-check and the
player fan-out — all niced below the server — because the previous ordering
starved the free instance's health check. The 18 ported tests live in
`tests/unit/test_gap_fixes.py`, `tests/unit/test_phase5_intelligence.py` and
`tests/integration/test_phase5_intelligence.py`; full detail is in
`docs/PHASE5_INTELLIGENCE.md`.

### Phase 14 integration

`main` fast-forwarded to `origin/main` (`2fd53ae`), landing the product redesign
and owner overhaul at monorepo paths. The public shell keeps `app.js` as the
router and state owner, while every page is a lazy `apps/web/views/*.js` module
(home, match, league, team, player, news, transfers, stats, account), each
registered in `component-manifest.json` and capped by the performance budget.
Cairo Arabic/Latin `woff2` files are self-hosted in `apps/web/fonts/` and
`apps/admin/fonts/`; the admin console was restyled without changing
`admin.js`. The redesign mission is recorded in `docs/REDESIGN_AUDIT_AR.md`
(including honest unsupported features and the remaining owner decisions). The
overhaul added a shared fetch layer (`fetchShared`) plus the lazy-section
observer — 18 boot requests became 7 — and an identity/explainer pass (hero
promise, value props, data-backed proof chips, section subtitles, About) in all
16 locales. Scheduled keep-alive/sync/backup workflows run the monorepo worker
paths.

The budget now measures the LF artifact (`check_perf_budget._artifact_bytes`)
and `.gitattributes` normalizes every checkout to LF, so a Windows
`core.autocrlf=true` tree no longer fails a gate that Linux CI passes.

Final verification (Phase 14):

```powershell
python infra/ci/gates.py --group all      # 9 passed, 0 skipped, 0 failed
python -m unittest discover -s tests      # Ran 215 tests, OK
```

## 12. Boundaries / non-goals

- **Live scores without a licensed key**: demo fixtures stay labelled and
  `noindex`; the free tier does not claim real live data.
- **Payments**: monetization is `off`/`test` only. `MONETIZATION_MODE=live`
  is rejected in strict mode until a real provider exists; no real money moves.
- **No hidden personal data in analytics**: first-party, no cookies or
  fingerprinting, and disabled by default.
- **No auto-identity merge**: cross-source records without an explicit link go
  to review (`sync/identity_review.py`), never into a canonical entity.
