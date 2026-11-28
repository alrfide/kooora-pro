# HTTP caching and CDN (Phase 4)

## Policy source

`services/api/http/cache_policy.py` is the only place that decides whether a
response may be cached. `services/api/server.py` consumes it for both JSON and
static files, so there is no second, drifting set of `Cache-Control` strings.

## Public API responses

Anonymous GETs to non-personalized endpoints (`matches`, `calendar`, `leagues`,
`teams`, `news`, `reports`, `broadcast`, `catalog`, `hub`, `scouting`, `stats`,
`ratings`, `predictions`, public config and `openapi.json`) receive:

- `Cache-Control: public, max-age=<API_HTTP_TTL>, stale-while-revalidate=<API_HTTP_STALE>`
- `CDN-Cache-Control: public, s-maxage=<CDN_TTL>, stale-while-revalidate=<CDN_STALE>`
- `Surrogate-Control` (Fastly/Common compatible)
- `Vary: Accept-Encoding, Authorization`
- `X-Cache: MISS | HIT`

Everything else is `Cache-Control: no-store`: admin, auth, community,
favorites, notifications, premium, personalized, payment, health/ready and
stream endpoints. A client `Cache-Control: no-cache` request header also
bypasses the response cache.

## Response cache

`services/api/cache/response_cache.py` stores only successful public GET
payloads, keyed by normalized method/path/query. It reuses the Redis-or-memory
`Cache` adapter, so multiple instances share entries when `REDIS_URL` is set.
`publish_stream_change()` bumps a generation key on every committed mutation;
older entries become misses immediately. Without Redis, the guarantee is
process-local, matching the single-instance deployment.

## Static assets and conditional GETs

`Handler.send_head()` computes an ETag from file mtime/size for known static
assets. Matching `If-None-Match` returns `304 Not Modified` without reading the
file body. Browser/CDN lifetimes are centralized:

| Asset | Browser / CDN lifetime |
| --- | --- |
| `/service-worker.js` | `no-cache` (always revalidate) |
| `/app.js`, `/style.css`, `/manifest.webmanifest`, `/monetization.js` | 1 hour |
| `/teams-ar.json` | 1 day |
| `/icons/*`, `/screenshots/*`, images, hashed `.txt` | 1 week, `immutable` |

Dynamic HTML (SPA shell, SEO pages, widget pages) remains `no-cache` so
canonical-URL injection and analytics configuration stay current.

## Environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `API_HTTP_TTL` | `20` | Browser TTL for public API JSON (seconds) |
| `API_HTTP_STALE` | `60` | `stale-while-revalidate` window |
| `CDN_TTL` | `120` | CDN `s-maxage` |
| `CDN_STALE` | `300` | CDN stale window |
| `REDIS_URL` | unset | Enables shared cache/session/invalidation storage |

## Verification

```powershell
python -m unittest tests.unit.test_phase4_cache -v
python -m unittest tests.integration.test_phase4_cache -v
```

Tests cover allow/deny routing, browser vs CDN headers, generation
invalidation, no-cache bypass, ETag/304 and Swagger CDN headers.
