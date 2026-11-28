# Environment configuration and fail-fast (Phase 8)

`services/api/env.py` is the single source of truth for environment parsing.
Every entry point that can serve traffic (`services/api/server.py`,
`services/api/admin/app.py`, `services/workers/push_worker.py`) calls
`env_config.validate()` before binding a socket or doing work.

## Typed getters

| Getter | Rejects | Example error |
| --- | --- | --- |
| `boolean()` | Anything outside `1/true/yes/on` and `0/false/no/off` | `SESSION_STORE_REQUIRE_REDIS must be one of: ...` |
| `integer()` | Non-integers and values outside min/max | `PORT must be an integer`, `PORT must be <= 65535` |
| `number()` | Non-numbers, non-positive timeouts | `OPENMATCHROOM_TIMEOUT must be >= 0.001` |
| `choice()` | Unknown enum values | `APP_TOPOLOGY must be one of: single, multi, ...` |
| `json_object()` | Invalid JSON or non-object JSON | `ADMIN_ACCOUNTS_JSON must be a JSON object` |

Error messages name the variable and the accepted form. They never include
the secret value that caused the problem.

## Always-validated dependencies

These fail in every mode because they are structural contradictions:

- `DATA_PROVIDER=api-football` without `APIFOOTBALL_KEY`.
- A Redis enforcement flag without `REDIS_URL`.
- A `postgres` backend without its DSN.
- Only one half of the VAPID keypair.
- Malformed `ADMIN_ACCOUNTS_JSON` entries (each needs an allowed role and a
  password hash).
- Configured REST connectors with invalid timeout/retry/page settings.

## Strict / production mode

Strict mode is enabled by `KOOORA_ENV=production` or
`KOOORA_STRICT_ENV=true`. It additionally requires:

- a real `PUBLIC_DOMAIN` (the `kooora.example.com` placeholder is rejected);
- `ADMIN_PASSWORD_PBKDF2` or at least one valid `ADMIN_ACCOUNTS_JSON` account;
- for multi-instance topology: PostgreSQL primary store, `REDIS_URL`,
  `SESSION_STORE_REQUIRE_REDIS=true` and `STREAM_EVENTS_REQUIRE_REDIS=true`;
- no `MONETIZATION_MODE=live` (no real payment provider ships yet; use `off`
  or `test`).

This matches `/api/health/ready`: a production process now refuses to start
with an incomplete topology instead of serving traffic while reporting
`ready: false`.

## Templates and dependencies

- `.env.example` lists every validated variable with safe defaults.
- `requirements-postgres.txt` contains the optional psycopg 3 driver used by
  PostgreSQL backends and `database/migrate.py`. The SQLite/free image still
  installs nothing.

## Verification

```powershell
python -m unittest tests.unit.test_phase8_env -v
python infra/ci/gates.py --group all
```

Tests cover typed getters, combined error reporting without secret leakage,
production and multi-instance requirements, provider/VAPID dependencies,
admin-account roles, entry-point wiring and the `.env.example` inventory.
