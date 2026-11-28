# SEO and i18n verification (Phase 10)

The platform already ships server-rendered deep pages, a sitemap index, an
honest `robots.txt` and a 16-locale client catalogue. Phase 10 makes those
claims **checkable** instead of trusting them.

## Verifier

`services/api/seo_verify.py` is a dependency-free, read-only verifier. Its
checks return a list of issue strings; an empty list means pass.

| Function | Contract |
| --- | --- |
| `verify_shell(html, strict=False)` | Search Console tag, canonical/OG/Twitter metadata, manifest/icon, `lang="en" dir="ltr"`, deferred `/app.js`. |
| `verify_rendered(html, strict, expect_noindex)` | Arabic RTL document root, title/description, absolute canonical, OG/Twitter, valid JSON-LD (`@context` + `@type`), skip/main landmarks, correct `noindex` policy. |
| `verify_sitemap_index(xml, strict)` | Sitemap 0.9 namespace, all five children (`main`, `matches`, `teams`, `players`, `leagues`). |
| `verify_urlset(xml, kind, strict)` | Sitemap 0.9 namespace, ≤50,000 URLs, valid `loc`/`lastmod`; match child must contain at least one real fixture. |
| `verify_robots(text)` | Global `User-agent`, disallow admin/auth/account/metrics, advertise `/sitemap.xml`. |
| `verify_i18n(app_js, shell)` | Every advertised language has a display name and dictionary; every `data-i` hook resolves in `dict.en`; no empty translation; Arabic drives RTL and unknown keys fall back to English. |
| `verify_project(root, strict)` | Runs the shell + i18n checks against the checked-in artifacts. |

`strict=True` additionally rejects the `kooora.example.com` placeholder in
canonical/OG/sitemap URLs. The checked-in shell is a template: the gateway
rewrites that placeholder to `PUBLIC_DOMAIN` (or the request host) when serving
`/`, so strict mode is applied to the **served** HTML in integration tests,
not to the template in the repository.

## Runner and CI

```powershell
python services/workers/check_seo.py            # template-safe verification
python services/workers/check_seo.py --strict   # reject placeholders (served HTML)
python infra/ci/gates.py --group all            # includes the seo:i18n gate
```

`infra/ci/gates.py` runs `check_seo.py` in the `static` group, so the same
check runs locally and in `.github/workflows/ci.yml`.

## Live verification

`tests/integration/test_phase10_seo.py` boots the real `server.Handler` against
an isolated store with one real and one demo fixture and `PUBLIC_DOMAIN=kooora.test`:

- `/` passes strict SEO verification and contains no placeholder;
- `/robots.txt` follows the disallow/advertise policy;
- `/sitemap.xml` and all five children are well-formed and strict-clean;
- `/match/<real-id>` passes strict verification with **no** `noindex`;
- `/match/<demo-id>` passes strict verification **with** `noindex`;
- the shipped `app.js` catalogues match the shell's `data-i` hooks.

## Defect found by verification

The first live run exposed a production regression: the Phase 3 domain package
`services/api/ratings/` shadowed the legacy `services/api/ratings.py` module.
Every `from services.api import ratings` consumer (`server.py` deep pages,
`newsroom.py`, `social_pack.py` and the versioned ratings controllers) resolved
to an empty package and raised
`AttributeError: module 'services.api.ratings' has no attribute 'match_ratings'`.

Fix: the published engine now lives in `services/api/ratings_engine.py` and
`services/api/ratings/__init__.py` re-exports its public symbols. The Phase 3
submodules (`router`, `controller`, `service`, `repository`) are untouched, and
`tests/unit/test_phase10_seo.py` guards against the shadowing returning.

## Search visibility

`apps/web/index.html` carries the owner's Google Search Console HTML tag; its
comment now points here instead of a non-existent document. Operational steps
remain the owner's responsibility: verify the property in GSC, submit
`https://<PUBLIC_DOMAIN>/sitemap.xml`, and monitor indexing/coverage. No
third-party tracking script ships by default — the first-party beacon is
injected only when `ANALYTICS_ENDPOINT` is configured (see `docs/CACHING.md`).
