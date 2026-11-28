# CI gates (Phase 7)

GitHub Actions runs one definition of truth: `infra/ci/gates.py`. The same
commands can be run locally, so there is no "passes locally, fails in CI"
drift.

## Workflow

`.github/workflows/ci.yml` runs on pushes to `main` and every pull request.

| Job | Gate group | What it proves |
| --- | --- | --- |
| `static` | `--group static` | Python compiles, perf budget passes, SEO/i18n artifacts verify, both JS bundles parse, migrations have valid up/down pairs |
| `unit` | `--group unit` | Unit guardrails for layout, admin policy, migrations, API, cache, perf and CI |
| `integration` | `--group integration` | HTTP-level admin/auth, versioned API, caching, migration and query tests |
| `e2e` | `--group e2e` | Packaged public gateway and standalone admin shell smoke tests |
| `images` | after all four | Both Dockerfiles build; public gateway answers `/api/health/ready`; admin console serves its shell |

Node is installed in the `static` job for `node --check`. Locally, missing
Node is reported as `SKIP` instead of a hard failure so contributors without
Node can still run the Python gates; CI always has it.

## Run locally

```powershell
python infra/ci/gates.py --group static
python infra/ci/gates.py --group unit
python infra/ci/gates.py --group integration
python infra/ci/gates.py --group e2e
python infra/ci/gates.py --group all       # everything, in CI order
```

The runner uses `sys.executable`, so it always tests the active interpreter.
A failing command prints its last 25 output lines and the process exits with
status 1. `--root` allows testing the runner against a temporary tree.

## Gate ownership

- `services/workers/check_perf_budget.py` owns bundle/component budgets
  (`docs/PERFORMANCE.md`).
- `services/workers/check_seo.py` owns shell/i18n artifact verification
  (`docs/SEO_I18N.md`).
- `database/migrate.py verify` owns migration pair validity
  (`docs/DATABASE.md`).
- `unittest discover` owns all behavioural assertions; there is no separate
  test framework in CI.

Adding a new suite means adding it to `tests/unit`, `tests/integration` or
`tests/e2e`; discovery picks it up without workflow changes. Adding a new
*kind* of check means adding one entry to `GATES` in `infra/ci/gates.py` so
local and CI runs stay identical.
