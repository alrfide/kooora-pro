# Changelog

All notable changes to KOOORA PRO are recorded here. Each refactoring phase is
listed as a separate, verifiable step.

## 2026-11-28 — Phase 1: monorepo layout (in progress)

The application is being split from a single `frontend/` + `integration/` +
`scripts/` + `free/` tree into a product monorepo. Moves are incremental and the
app stays runnable after each one.

### 1.1 Target directories created

`apps/{web,admin}`, `services/api/{matches,leagues,players,teams,news,community,ratings,admin,http,repositories}`,
`services/workers`, `packages/{shared-types,ui-kit,config}`, `database/{migrations,seeds}`,
`infra/{docker,ci,deploy}`, `docs`, `tests/{unit,integration,e2e}`.
Empty placeholders are tracked with `.gitkeep`.

### 1.2 Web bundle moved

- `frontend/**` → `apps/web/**` (HTML, SPA, CSS, PWA assets, icons, screenshots).

### 1.3 API / domain code moved

- `integration/**` → `services/api/**`.
- `integration/api/server.py` → `services/api/server.py` (gateway core).
- `integration/api/db.py` → `services/api/db.py` (primary store adapter).

### 1.4 Workers moved

- `scripts/*.py` → `services/workers/*.py` (sync jobs, push worker, ops utilities).

### 1.5 Deployment assets moved

- `free/Dockerfile.free` → `infra/docker/Dockerfile.free`.
- `free/start-free.sh` → `infra/docker/start-free.sh`.
- `free/render.yaml`, `free/northflank.yaml` → `infra/deploy/`.
- `free/*.md` → `docs/` (Arabic launch guides).

### 1.6 Tests reorganized

- `tests/test_iteration53.py` → `tests/integration/test_iteration53.py`.
- Added `tests/__init__.py`, `tests/{unit,integration,e2e}/__init__.py` so
  `python -m unittest discover -s tests` works from the repository root.

### 1.7 All references rewired

- Python imports: `integration.*` → `services.api.*`; `from integration import …`
  → `from services.api import …`.
- Abolished stale `ROOT / 'integration' / 'api'` sys.path hacks in workers/tests;
  `ROOT` is now `parents[2]` everywhere.
- Server static root: `ROOT/'frontend'` → `ROOT/'apps'/'web'`.
- Dockerfile now copies `apps/web`, `services/api`, `services/workers`,
  `infra/docker` and `docs`; entrypoint path updated.
- `start-free.sh` computes the repository root from `infra/docker/` and runs
  `services/api/server.py`.
- Documentation links updated to the new `docs/`, `infra/` and `apps/web/` paths.

### 1.8 Portability / correctness fixes found during verification

- `CanonicalStore.__init__` now closes its SQLite schema-probe connection
  (previous `with sqlite3.connect(...)` committed but did not close — caused a
  Windows `PermissionError` when tests deleted the DB).
- Tests use unique OS-temp DB paths instead of hard-coded `/tmp/...` names.
- `services/workers/sync_espn.py` no longer prints undefined variables after a
  successful sync (`NameError` → exit code 2 on every successful ESPN run).

### Verification

```dotnetcli
python -m compileall -q services tests
python -m unittest discover -s tests -v
```

Result: compile OK; 14/14 tests pass (previously 13/14 with one Windows lock
error). HTTP smoke checks covered `/api/health/ping` and the club-hub 404 path.

## 2026-11-28 — Phase 2: standalone admin app + server-side auth gate

### 2.1 Admin removed from the public bundle

- `apps/web/index.html`: removed the entire `<section id="admin">` block.
- `apps/web/app.js`: removed the ~100-line admin client (login, reports,
  moderation, identity review, broadcast, monitoring, match inspector).
- `apps/web/style.css`: removed the admin/ops/review rules.
- A test now asserts the public bundle contains no `id="admin"`,
  `admin-workspace`, `kooora-admin-token`, `/api/admin/` or `login-form`.

### 2.2 Independent admin app

- New `apps/admin/{index.html,admin.js,style.css}` — self-contained console,
  `noindex,nofollow,nosnippet`, `Referrer-Policy: no-referrer`.
- New `services/api/admin/app.py` — standalone static server + API proxy
  (`API_UPSTREAM`, default `http://127.0.0.1:8080`) so admin calls stay
  same-origin without permissive CORS.
- New `infra/docker/Dockerfile.admin` and `infra/deploy/render-admin.yaml`.
- New `docs/ADMIN_DEPLOYMENT.md` with the separation and security boundary.

### 2.3 Central authorization middleware

- New `services/api/admin/auth.py` with the single role policy
  (`admin > editor > reviewer > analyst`, fail-closed, login-only exception).
- `services/api/server.py`: `Handler.authorized_for()` delegates to that policy;
  new `Handler.enforce_admin_auth()` runs at the top of **both** `do_GET` and
  `do_POST` for every `/api/admin/*` path — 401 unauthenticated, 403 wrong role,
  before any handler executes. Per-handler checks remain as defence in depth.

### 2.4 Tests

- `tests/unit/test_admin_policy.py`: role matrix, path detection, bundle split.
- `tests/integration/test_admin_auth.py`: 26 negative HTTP checks covering every
  admin GET/POST route, forged header rejection, public-but-validating login.
- `tests/integration/test_admin_console.py`: standalone console static serving
  and API proxy smoke tests.

### Verification

```dotnetcli
python -m compileall -q services tests
node --check apps/web/app.js; node --check apps/admin/admin.js
python -m unittest discover -s tests -v
```

Result: compile OK; both JS bundles parse; **34/34 tests pass** (was 19).

## 2026-11-28 — Phase 5: real PostgreSQL migrations, batched queries, Redis sessions

### 5.1 Numbered up/down migrations + runner

- Renamed `001_canonical_core.postgresql.sql` → `001_canonical_core.up.sql` and
  `003_primary_store.postgresql.sql` → `003_primary_store.up.sql`; added
  matching `001_canonical_core.down.sql` and `003_primary_store.down.sql`
  (reverse dependency order, bookkeeping table preserved).
- `002_fan_accounts.postgresql.sql` → `002_fan_accounts_legacy.sql` and marked
  DO NOT APPLY: its `fan_*` names never matched the app; the runner ignores
  files without a numbered up/down pair.
- New `database/migrate.py`: `verify`, `status`, `up [version]`, `down <version>`;
  one transaction per migration, applied versions tracked in
  `kooora_schema_migrations(component='schema')`, DSN from
  `PRIMARY_DATABASE_URL`/`POSTGRES_URL`/`--dsn`, psycopg 3 required only when a
  DB command runs.
- Removed inline bookkeeping/`COMMIT` from `003` (the runner owns transactions).
  `services/api/db.py` now reads `003_primary_store.up.sql` at runtime, so the
  reviewed migration is the authoritative DDL.

### 5.2 Indexes + no N+1

- New `004_query_indexes.{up,down}.sql`: covering indexes for favorites fan-out,
  community reactions/votes aggregation, provider-scoped fixtures and active
  users.
- `services/api/server.py`: new `notify_followers()` writes all eligible
  notifications with one `INSERT ... SELECT` joining favorites and
  notification preferences (was one preference query + one insert per user).
- New `poll_results()` batches vote counts and "my vote" for all polls; both
  public and authenticated HTTP branches use it (was two queries per poll).
- Community post reactions now use one grouped query + one "my reaction" query
  per page (was two queries per post).

### 5.3 Redis sessions

- `services/api/auth/session_store.py` already selects Redis automatically when
  `REDIS_URL` is set, with TTLs and fail-closed `SESSION_STORE_REQUIRE_REDIS`.
  Phase 5 verifies and documents it: `TOKENS`/`USER_TOKENS` in
  `services/api/server.py` use that store; readiness requires shared DB + Redis
  sessions in multi-instance mode.

### 5.4 Tests and docs

- New `tests/unit/test_phase5_database.py` (13 tests): migration pairing,
  missing-down failure, transaction stripping, index rollback, offline verify,
  runtime/migration DDL identity, single-statement notification fan-out,
  invalid-category guard, batched poll results, Redis TTL/fallback/fail-closed.
- New `tests/integration/test_phase5_queries.py` (2 tests): HTTP responses for
  polls and posts reflect batched aggregation.
- New `docs/DATABASE.md`; `README.md` updated.

### Verification

```powershell
python -m compileall -q services tests database
python database/migrate.py verify
python -m unittest discover -s tests -v
```

Result: compile OK; 3 up/down pairs valid; **49/49 tests pass** (was 34).

## 2026-11-28 — Phase 3: versioned domain API, validation and OpenAPI

### 3.1 Versioned router

- New `services/api/http/router.py`: one `Route` registry drives dispatch and
  OpenAPI 3.1 generation. 126 routes across 10 domains are declared under
  `/api/v1/...`; duplicate methods/templates are rejected.
- New `services/api/http/routes.py` registers domains in deterministic order.
- Each domain (`system`, `matches`, `leagues`, `teams`, `players`, `news`,
  `community`, `ratings`, `auth`, `admin`) now has `router.py`, `controller.py`,
  `service.py` and `repository.py`; services are backend agnostic and
  repositories use `PrimaryStore`.
- `services/api/server.py` dispatches `/api/v1/...` before legacy routing and
  reuses the existing handlers through `services/api/http/compat.py` while
  domain logic is extracted.

### 3.2 Mandatory schemas + clear errors

- New `services/api/http/validation.py`: dependency-free Joi/Zod-style DSL
  (`S.str/int/number/bool/enum/list/nested/obj`) with `required`, `optional`,
  `default`, `min`, `max`, `pattern`, `items` and `describe`. Every problem is
  collected into `{"error":"validation_failed","issues":[...]}` (HTTP 400).
- New `services/api/http/schemas.py` defines named query/body schemas. Routes
  cannot be registered without both schemas; OpenAPI fragments come from the
  same field objects.
- New `services/api/http/dispatch.py` applies the centralized admin role policy
  to `/api/v1/admin/...` before validation/controllers; forged role headers and
  forged tokens fail closed.

### 3.3 Documentation and tests

- New `GET /api/v1/openapi.json` and self-contained `GET /api/v1/docs`
  (`services/api/http/docs.py` Swagger UI, graceful fallback when CDN blocked).
- New `docs/API.md`; `README.md` updated.
- New `tests/unit/test_phase3_api.py` (7 tests): route/schema coverage, compat
  targets exist, OpenAPI completeness, domain layers, validation defaults,
  aggregated issues and nested objects.
- New `tests/integration/test_phase3_api.py` (8 tests): v1 liveness, OpenAPI,
  Swagger, legacy-handler bridge, query/body validation errors, admin v1 auth
  gate and public-but-validated admin login.

### Verification

```powershell
python -m compileall -q services tests database
python -m unittest tests.unit.test_phase3_api -v
python -m unittest tests.integration.test_phase3_api -v
python database/migrate.py verify
python -m unittest discover -s tests -v
```

Result: compile OK; OpenAPI 3.1 generated; **64/64 tests pass** (was 49).

## 2026-11-28 — Phase 4: HTTP caching, CDN headers and invalidation

### 4.1 Central cache policy

- New `services/api/http/cache_policy.py`: explicit allowlist for anonymous,
  non-personalized public GETs; admin/auth/community/fan/payment/health/stream
  routes are always `no-store`. Emits browser `Cache-Control`, CDN
  `CDN-Cache-Control`/`Surrogate-Control`, `Vary` and `X-Cache-Policy`.
- `services/api/server.py`: `send_json()` now applies the policy (was
  unconditional `no-store`), supports `X-Cache: MISS|HIT`, and honours a client
  `Cache-Control: no-cache` request. `end_headers()` uses the same policy for
  static assets instead of its own inline string table.

### 4.2 Shared response cache + ETag

- New `services/api/cache/response_cache.py`: normalized method/path/query keys,
  Redis-or-memory storage through the existing `Cache` adapter, and a generation
  key that invalidates all prior responses.
- `publish_stream_change()` bumps the generation on every committed mutation,
  so browsers, CDNs and peer instances stop serving stale public JSON.
- New `Handler.send_head()`: ETag from file mtime/size for static assets and
  `304 Not Modified` without a body for matching `If-None-Match`.

### 4.3 Tests and docs

- New `tests/unit/test_phase4_cache.py` (6 tests): allow/deny policy, browser vs
  CDN headers, ETag metadata, stable cache keys, generation invalidation.
- New `tests/integration/test_phase4_cache.py` (5 tests): MISS→HIT→MISS after a
  write, no-cache bypass, private no-store, static ETag/304, Swagger CDN headers.
- New `docs/CACHING.md`; `README.md` updated.

### Verification

```powershell
python -m compileall -q services tests database
python -m unittest tests.unit.test_phase4_cache -v
python -m unittest tests.integration.test_phase4_cache -v
python -m unittest discover -s tests -v
```

Result: compile OK; **75/75 tests pass** (was 64).

## 2026-11-28 — Phase 6: component boundaries and performance budget

### 6.1 Component registry

- New `packages/ui-kit/component-manifest.json`: every web `<section>` now has
  one registered root, renderer and state owner; overlays and admin surfaces
  are listed separately.
- New `packages/ui-kit/README.md`: no-build component contract and extraction
  order for the fenced pure helpers in `apps/web/app.js`.
- `apps/web/index.html`: external script is now `defer`red (admin already was).

### 6.2 Enforced budget

- New `packages/config/performance-budget.json`: raw/gzip byte limits per
  bundle plus initial web/admin payload ceilings.
- New `services/workers/check_perf_budget.py`: dependency-free checker that
  verifies file/gzip sizes, initial payload totals, deferred external scripts,
  no remote runtime assets, and manifest coverage of shell sections.
- New `tests/unit/test_phase6_perf.py` (5 tests): repository passes its budget,
  renderer names resolve, pure fence exists, all scripts are deferred, and a
  temp fixture proves unregistered sections/missing `defer` are rejected.
- New `docs/PERFORMANCE.md`; `README.md` updated.

### Verification

```powershell
python services/workers/check_perf_budget.py
python -m compileall -q services tests database
python -m unittest tests.unit.test_phase6_perf -v
python -m unittest discover -s tests -v
```

Result: budget PASS (web JS 104,306 B / 30,259 B gzip); **80/80 tests pass**
(was 75).

## 2026-11-28 — Phase 7: CI gates

### 7.1 One gate definition

- New `infra/ci/gates.py`: dependency-free runner with `static`, `unit`,
  `integration`, `e2e` and `all` groups. Uses `sys.executable`, skips optional
  Node checks when Node is absent locally, and prints failing command output.
- Gates cover compileall (including `infra`), the performance budget, both JS
  bundle syntax checks, `database/migrate.py verify`, and all three test
  discovery suites.

### 7.2 GitHub Actions

- New `.github/workflows/ci.yml`: runs on pushes to `main` and pull requests;
  separate `static`, `unit`, `integration` and `e2e` jobs use the gate groups.
- The `images` job depends on all four and builds both Dockerfiles, then smoke
  tests the public `/api/health/ready` endpoint and the admin console shell.
- New `tests/unit/test_phase7_ci.py` (5 tests): gate group definitions,
  optional Node policy, fail/skip reporting, workflow group coverage and image
  smoke assertions.
- New `tests/e2e/test_smoke.py` (3 tests): public shell/health/OpenAPI,
  admin-bundle isolation and standalone admin console shell. This also makes
  the E2E gate meaningful instead of failing on zero discovered tests.
- New `docs/CI.md`; `README.md` updated.

### Verification

```powershell
python infra/ci/gates.py --group all
python -m unittest tests.unit.test_phase7_ci -v
python -m unittest discover -s tests -v
```

Result: all gate groups PASS; **88/88 tests pass** (was 80).

## 2026-11-28 — Phase 8: environment hardening and fail-fast

### 8.1 Typed validation

- New `services/api/env.py`: single source for boolean/integer/number/enum/JSON
  parsing with bounds and clear errors that never include secret values.
- Always-validated dependencies: API-Football key, Redis URLs for enforcement
  flags, PostgreSQL DSNs, VAPID keypair completeness, admin-account roles and
  REST connector numeric settings.
- Production (`KOOORA_ENV=production`) or `KOOORA_STRICT_ENV=true` additionally
  requires a real `PUBLIC_DOMAIN`, admin credentials, and a complete
  PostgreSQL+Redis topology for multi-instance deployments. Live monetization
  is rejected until a real provider ships.
- `services/api/server.py`, `services/api/admin/app.py` and
  `services/workers/push_worker.py` now validate before doing work;
  `services/api/http/cache_policy.py` uses typed TTLs instead of raw
  `int(os.getenv(...))`.

### 8.2 Templates and docs

- New `.env.example` with all validated variables and safe defaults.
- New `requirements-postgres.txt` for the optional psycopg 3 driver referenced
  by `docs/DATABASE.md` and `database/migrate.py`.
- New `docs/ENVIRONMENT.md`; `README.md` updated.

### 8.3 Tests

- New `tests/unit/test_phase8_env.py` (13 tests): typed getters and bounds,
  aggregated error reporting without secret leakage, production/multi-instance
  requirements, provider/VAPID dependencies, admin-account role checks,
  entry-point validation wiring and `.env.example` inventory.

### Verification

```powershell
python -m unittest tests.unit.test_phase8_env -v
python infra/ci/gates.py --group all
python -m unittest discover -s tests -v
```

Result: all gate groups PASS; **101/101 tests pass** (was 88).

## 2026-11-28 — Phase 9: deterministic seeds and provider selection

### 9.1 Provider capability layer

- New `services/api/providers/registry.py`: credential-aware
  `selection(domain)`, `describe()`, `fallback()` and exported `SEED_SOURCE`.
  `DATA_PROVIDER` ranks the preferred source first, but a key-requiring
  provider is filtered out when its key is absent; diagnostics never include
  key values.
- `services/api/providers/__init__.py` exports the new helpers.
- `docs/PROVIDERS.md`: added the registry/offline-fallback contract and fixed
  the stale `tests/test_iteration53.py` path to
  `tests/integration/test_iteration53.py`.

### 9.2 Deterministic catalog

- New `database/seeds/catalog.json`: 4 leagues and 8 teams with stable
  `seed-*` IDs, `source=seed`, `seed=true` and no live score/status fields.
- New `database/seed.py`: `--verify` and idempotent upsert runner over
  `CanonicalStore` (entities, source records and links). Removed the obsolete
  `database/seeds/.gitkeep`.
- New `docs/SEEDS.md`; `README.md` updated.

### 9.3 Tests

- New `tests/unit/test_phase9_seeds.py` (6 tests): catalogue labelling,
  duplicate/live-field/type rejection, provider preference, missing-key
  filtering, secret-free diagnostics and offline fallback.
- New `tests/integration/test_phase9_seeds.py` (3 tests): CLI verify/apply,
  idempotent re-application with stable counts and queryable provenance.

### Verification

```powershell
python database/seed.py --verify
python infra/ci/gates.py --group all
python -m unittest discover -s tests -v
```

Result: catalog verified; all gate groups PASS; **110/110 tests pass**
(was 101).

## 2026-11-28 — Phase 10: SEO/i18n verification

### 10.1 Machine-checkable contracts

- New `services/api/seo_verify.py`: read-only checks for the SPA shell,
  server-rendered deep pages (JSON-LD, canonical, noindex), the sitemap
  index/urlsets (namespace, ≤50,000 URLs, lastmod), `robots.txt` policy and
  the 16-locale `data-i` catalogue. `strict=True` rejects the
  `kooora.example.com` placeholder in served HTML.
- New `services/workers/check_seo.py` CLI; added as the `seo:i18n` gate in
  `infra/ci/gates.py` (and asserted in `tests/unit/test_phase7_ci.py`).
- New `docs/SEO_I18N.md`. `README.md` updated; the stale
  `docs/SEARCH_VISIBILITY_AR.md` reference in `apps/web/index.html` now points
  to the real document.

### 10.2 Regression found and fixed

- Live deep-page verification exposed a Phase 3 shadowing bug: the
  `services/api/ratings/` package hid `services/api/ratings.py`, so the
  gateway, newsroom, social worker and versioned controllers all failed with
  `AttributeError: ... has no attribute 'match_ratings'`.
- Moved the published engine to `services/api/ratings_engine.py` and
  re-exported its public symbols from `services/api/ratings/__init__.py`.
  Phase 3 domain submodules are unchanged; a unit guard prevents recurrence.

### 10.3 Tests

- New `tests/unit/test_phase10_seo.py` (16 tests): shell/page/sitemap/robots/
  i18n contracts, strict placeholder handling, CLI, project artifacts and the
  ratings re-export guard.
- New `tests/integration/test_phase10_seo.py` (5 tests): real handler with an
  isolated store — served shell, robots, sitemap index + children, real vs demo
  deep pages and the shipped locale catalogue.

### Verification

```powershell
python services/workers/check_seo.py
python -m unittest tests.unit.test_phase10_seo -v
python -m unittest tests.integration.test_phase10_seo -v
python infra/ci/gates.py --group all
python -m unittest discover -s tests -v
```

Result: SEO report PASS, all gate groups PASS; **131/131 tests pass**
(was 110).

## 2026-11-28 — Phase 11: architecture document

### 11.1 Authoritative system map

- New `ARCHITECTURE.md`: repository map, single/multi-instance topology,
  request lifecycle, data/provider layers, API and SEO surfaces, security and
  fail-fast configuration, quality gates, deployment, phase history and
  explicit non-goals (no licensed live data without a key, no real payments,
  no auto-identity merge).
- Stale notes corrected: `README.md` (seeds are shipped, not reserved),
  `services/api/README.md` (domain split is done; ratings engine location),
  `docs/CI.md` (the `seo:i18n` gate).

### Final verification

```powershell
python services/workers/check_seo.py
python database/seed.py --verify
python infra/ci/gates.py --group all
python -m unittest discover -s tests -v
```

Result: SEO report PASS; seed catalogue PASS; all 9 gate groups PASS;
**131/131 tests pass**. All phases 1–11 are staged in one changeset. The final
commit/push replaces the old `origin/main` version with this monorepo.

## 2026-11-28 — Post-phase integration: Phase 2 engine and providers

Merged the Phase-2 provider/engine documentation from `origin/main`
`18c8a83` into the monorepo docs instead of overwriting the staged
content. `docs/PROVIDERS.md` now carries the `football-json` (CC0
historical) and `football-data` (token-gated, disabled by default)
provider rows, the `FreeSportsDataEngine` section (`DomainCache`,
`ProviderHealth`, retry/backoff, stale-while-revalidate), historical
database notes and the ESPN call-budget table, all rewritten to
monorepo paths: `services/api/engine/*`, `services/api/providers/*`,
`services/workers/*`, `infra/docker/start-free.sh`,
`infra/deploy/northflank.yaml` and `docs/NORTHFLANK.md`. The single
`.github/workflows/ci.yml` gate is described honestly — no scheduled
sync workflows are claimed. `ARCHITECTURE.md` records the integration
as Phase 12 and `README.md` points to the expanded provider/engine
docs; the ported Phase-2 tests live under `tests/unit/` and
`tests/integration/`.

### Code and test integration

- New `services/api/engine/` (`__init__.py`, `cache_policy.py`, `health.py`,
  `retry.py`): `FreeSportsDataEngine` with per-domain TTLs, envelope cache,
  retry/backoff, provider health and stale-while-revalidate.
- `services/api/server.py` now routes summaries, standings and news through
  `ENGINE`, invalidates standings on provider refresh and exposes
  `engine.providers` / `engine.domains` on `/api/health`.
- New `services/api/providers/football_data.py` (token-gated, zero network
  while disabled) and `football_json.py` (CC0 historical backbone); both
  registered in `base.REGISTRY` with live providers outranking the archive.
- New workers `sync_football_data.py`, `sync_football_json.py` and
  `validate_data.py`; `infra/docker/start-free.sh` now runs the staged
  first-pass / 30-minute / 6-hourly / 7-day cadence.
- `DATA_PROVIDER=football-data` is validated against `FOOTBALL_DATA_TOKEN`
  in `services/api/env.py`; `.env.example` documents the new option.
- Workers and test modules **append** rather than prepend `services/api` to
  `sys.path` so the Phase 3 `http/` package cannot shadow stdlib `http.client`
  when a provider imports `urllib.request`.
- Ported 35 Phase-2 tests: `tests/unit/test_phase2_engine.py` (27) and
  `tests/integration/test_phase2_providers.py` (8), plus 7 real JSON fixtures.

### Verification

```powershell
python infra/ci/gates.py --group all
python -m unittest discover -s tests -v
```

Result: all 9 gate groups PASS; **166/166 tests pass** (was 131). The
single final commit now replaces the old `origin/main` version with this
monorepo.

## 2026-11-28 — Phase 13 integration: upstream intelligence layer

Ported the two upstream commits after `18c8a83` (`8d32735` gap fixes,
`190d08b` Phase 5 intelligence) into the monorepo without recreating
`integration/`, `scripts/` or `free/` (the Phase 1 layout test forbids them).

### Code and test integration

- New `services/api/elo.py` (K=20, +60 home advantage, 1500 initial) and
  `services/api/player_leaderboards.py` (one goals/assists derivation for
  `/api/stats/top-scorers` and `/api/stats/top-assists`).
- `services/api/predictions.py`: O(n) walk-forward via running prefix
  aggregates (numerically identical to the removed O(n²) re-fit) and
  `evaluate_models` comparing Poisson, Elo and two naive baselines on one
  shared test set. The Elo import stays lazy to avoid a module cycle.
- New `services/api/derived_players.py`: labelled
  `derived-from-stored-lineups` scouting fallback used by
  `/api/catalog/players` (list + detail) and `ScoutingEngine.profiles()`
  when canonical player entities are absent. Per-90/age/value stay
  honestly unavailable.
- `/api/predictions/evaluate` and `/api/predictions/compare` are cached in
  the engine's new `evaluation` domain (6 h, history-fingerprint key,
  invalidated by `note_results_changed()`); `model=elo` adds Elo to
  `/api/predictions/match`; new `/api/ratings/elo`.
- `services/workers/sync_football_json.py` now performs ONE dedup upsert
  for the whole import instead of one per file (O(files × store) → O(store)).
- `infra/docker/start-free.sh` gives the server a 20 s head start, then
  runs the CC0 history import, OpenLigaDB and the player fan-out with
  `nice -n 10`; periodic syncs are niced too. This fixes the free-instance
  health-check starvation that wiped the ephemeral store before history
  landed.
- Ported 18 tests: `tests/unit/test_gap_fixes.py` (5),
  `tests/unit/test_phase5_intelligence.py` (10) and
  `tests/integration/test_phase5_intelligence.py` (3). New doc:
  `docs/PHASE5_INTELLIGENCE.md`.

### Verification

```powershell
python infra/ci/gates.py --group all
python -m unittest discover -s tests -v
```

Result: all 9 gate groups PASS; **184/184 tests pass** (was 166). The
single final commit now replaces the old `origin/main` version with this
monorepo.

## 2026-11-28 — Phase 14: upstream redesign and owner-overhaul integration

### 14.1 Fast-forward to `origin/main` (`2fd53ae`)

Local `main` was 20 commits behind; it fast-forwarded (no monorepo history was
rewritten). The redesign mission documented in `docs/REDESIGN_AUDIT_AR.md`
(Stages 1–8) and the owner overhaul mission (Stages 1–2) now live at monorepo
paths:

- **Identity and components**: self-hosted Cairo Arabic/Latin `woff2` fonts
  with their OFL licence (no remote runtime assets), gold/green design tokens,
  shared `.btn`/`.chip`/`.tabs`/`.empty-state`/skeleton components and local
  admin fonts.
- **Lazy page modules**: `apps/web/views/{home,match,league,team,player,news,
  transfers,stats,account}.js` replace the single monolith; each is registered
  in the component manifest and measured by the performance budget.
- **Pages**: tabbed match centre with day filters, league/standings/team/player
  views, news categories with in-app articles, transfers and stats pages,
  tabbed account page, and a presentation-only admin rewrite (`admin.js` is
  byte-identical).
- **Public report body**: `GET /api/reports/{id}` (+ `/api/v1`) returns a
  published newsroom report for in-app reading.
- **Overhaul Stage 1 (boot diet)**: a shared fetch layer (`fetchShared`) and
  the existing lazy-section observer cut real-browser boot from 18 requests to
  7; directory and community payloads load on approach, not at boot.
- **Overhaul Stage 2 (identity and explainers)**: hero promise, four concrete
  value props, proof chips rendered only from already-fetched data, section
  subtitles, a rewritten About page and translated copy across all 16 locales.
- **Scheduled workflows**: keep-alive, fixture/history/metadata sync and a
  backup workflow adapted to `services/workers/` paths.
- **Carried fixes**: TDZ boot regression, SW v48 forced shell replacement,
  canonical league slugs with Arabic-slug healing, day-feed timeout, admin
  image shared modules, and `services.api.server` module launch.

### 14.2 Windows budget portability fix

- New `.gitattributes` normalizes text files to LF in every checkout and pins
  binary assets. Previously a Windows `core.autocrlf=true` checkout inflated
  every line by one byte and failed the budget that Linux CI passed.
- `services/workers/check_perf_budget.py` now measures the shipped LF artifact
  (`_artifact_bytes`) for file, gzip and initial-payload limits. On this
  checkout `index.html` drops 22,041 → 21,960 bytes and the initial web payload
  175,889 → 174,568 bytes, matching the upstream measurements.
- New unit test proves a CRLF checkout is measured as LF.

### Verification

```powershell
python infra/ci/gates.py --group all
python -m unittest discover -s tests
```

Result: all 9 gate groups PASS; unit 140 + integration 72 + e2e 3 =
**215/215 tests pass** (was 184). `docs/REDESIGN_AUDIT_AR.md` is the reference
for the redesign stages and records the remaining owner decisions (publish the
admin service, permanent database, physical push proof).
