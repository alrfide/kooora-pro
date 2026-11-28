# Admin console deployment (Phase 2)

The admin workspace is a **separate app and a separate deployment**:

| Artifact | Public web | Admin console |
| --- | --- | --- |
| Source | `apps/web/` | `apps/admin/` |
| Image | `infra/docker/Dockerfile.free` | `infra/docker/Dockerfile.admin` |
| Blueprint | `infra/deploy/render.yaml` | `infra/deploy/render-admin.yaml` |
| Default port | 8080 | 8081 |

The public bundle now contains **no** admin markup, admin JavaScript or admin
CSS. `/api/admin/*` calls from the console are proxied by
`services/api/admin/app.py` to `API_UPSTREAM`, so they remain same-origin from
the browser's point of view and need no permissive CORS policy.

## Security boundary

- `services/api/admin/auth.py` is the single role policy. `Handler.enforce_admin_auth()`
  applies it to **every** GET and POST under `/api/admin/*` before a handler runs.
- `POST /api/admin/login` is the only public admin path. Missing/invalid session
  tokens return `401`; recognized but insufficient roles return `403`.
- Roles are read from server-side `ADMIN_ACCOUNTS_JSON` / `ADMIN_PASSWORD_PBKDF2`,
  never from the browser. `admin > editor > reviewer > analyst`.
- Destructive `*/delete` actions are admin-only; identity linking is reviewer+;
  match/event writes are editor+; self-service `me`/`logout` work for all staff.
- The proxy refuses obviously unauthenticated admin calls as defence in depth,
  but it is **not** the authorization authority — the gateway is.
- Admin pages send `noindex,nofollow,nosnippet` and `Referrer-Policy: no-referrer`.

## Run/deploy

```powershell
# local console (gateway must already be listening on :8080)
python services/api/admin/app.py             # http://127.0.0.1:8081

# container
docker build -f infra/docker/Dockerfile.admin -t kooora-pro-admin .
docker run --rm -p 8081:8081 -e API_UPSTREAM=https://kooora-pro.onrender.com kooora-pro-admin
```

On Render, deploy `infra/deploy/render-admin.yaml` after the API service and set
`API_UPSTREAM` to the API service URL. Admin credentials stay on the API service.
