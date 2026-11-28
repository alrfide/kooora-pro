# KOOORA PRO

Arabic-first football centre: live fixtures, club hubs, ratings, scouting,
community and an editorial newsroom.

## Repository map (Phase 1)

| Path | Contents |
| --- | --- |
| `apps/web/` | Public SPA + PWA assets (served by the API gateway today). |
| `apps/admin/` | Standalone admin console (separate image/deployment). |
| `services/api/` | Python gateway; domain routers/controllers/services/repositories; `http/` versioning, validation and OpenAPI; providers, sync and persistence. |
| `services/workers/` | CLI/scheduled jobs (provider sync, push, reports). |
| `packages/{shared-types,ui-kit,config}/` | Reserved shared packages. |
| `database/migrations/` | Numbered up/down PostgreSQL migrations; `database/migrate.py` runner. |
| `database/seeds/` | Deterministic offline catalog; loader at `database/seed.py` (Phase 9). |
| `infra/docker/`, `infra/deploy/`, `infra/ci/` | Images, deployment blueprints, CI. |
| `docs/`, `tests/{unit,integration,e2e}/` | Documentation and test suites. |

## Run locally

```powershell
python -m unittest discover -s tests -v
python -m services.api.server            # http://127.0.0.1:8080
```

Launch the gateway as a module, not by file path: `services/api/http/` would
otherwise shadow the standard library `http` package on `sys.path`.

Run the separate admin console with `python services/api/admin/app.py`
(:8081, proxied to the gateway via `API_UPSTREAM`). The free single-container
launcher is `infra/docker/start-free.sh`. Deployment notes are in
`docs/FREE-LAUNCH_AR.md`, `docs/NORTHFLANK.md`, `docs/RENDER.md` and
`docs/ADMIN_DEPLOYMENT.md`. Database migrations, covering indexes, the no-N+1
query paths and Redis-backed sessions are documented in `docs/DATABASE.md`.
The versioned API (`/api/v1/...`), its declarative request schemas and the
generated OpenAPI/Swagger document are described in `docs/API.md`. Browser/CDN
caching, ETags and shared invalidation are described in `docs/CACHING.md`;
component boundaries and the enforced size budget are in
`docs/PERFORMANCE.md`. CI jobs and the local gate runner are in `docs/CI.md`;
typed environment validation and production fail-fast rules are in
`docs/ENVIRONMENT.md`. Provider contracts and capability selection are in
`docs/PROVIDERS.md`; deterministic offline catalogs are in `docs/SEEDS.md`.
See `docs/PROVIDERS.md` for the integrated engine facade, domain cache,
provider health and the football.json/football-data sources. Elo ratings,
honest model comparison, unified leaderboards and the labelled scouting
fallback live in `services/api/{elo,predictions,player_leaderboards,derived_players}.py`
and are documented in `docs/PHASE5_INTELLIGENCE.md`.
SEO/i18n contracts and verification are in `docs/SEO_I18N.md`.
The product redesign map, honest feature constraints and its stage record are
in `docs/REDESIGN_AUDIT_AR.md`. The full system map is `ARCHITECTURE.md`;
refactoring history is in `CHANGELOG.md`.
