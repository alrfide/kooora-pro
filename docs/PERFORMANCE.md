# Frontend components and performance budget (Phase 6)

## Component boundaries

The public app ships as a no-build bundle, but `packages/ui-kit/component-manifest.json`
registers every top-level section with one DOM root, one renderer and one state
owner. Page renderers live in lazy modules under `apps/web/views/` (loaded on
demand by the shell); `packages/ui-kit/README.md` documents the contract and
extraction order. Pure helpers are fenced in `apps/web/app.js` between
`/*__PURE__*/` and `/*__/PURE__*/`; they contain no DOM/network access and are
the first candidates for a shared package.

New top-level UI must be registered before it is added to the shell. The budget
checker fails when a `<section id="...">` has no manifest entry.

## Budget

`packages/config/performance-budget.json` is enforced by
`services/workers/check_perf_budget.py` (standard library only, CI-friendly).

| Surface | Raw budget | Initial payload budget |
| --- | --- | --- |
| `apps/web/app.js` | 120 KB (35 KB gzip) | — |
| `apps/web/style.css` | 40 KB (10 KB gzip) | — |
| web shell total (`app.js` + `style.css` + `index.html`) | — | 175 KB |
| `apps/web/views/home.js` | 19 KB | — |
| `apps/web/views/match.js` | 24 KB | — |
| `apps/web/views/league.js` | 12 KB | — |
| `apps/web/views/team.js` | 14 KB | — |
| `apps/web/views/player.js` | 10 KB | — |
| `apps/web/views/news.js` | 12 KB | — |
| `apps/web/views/transfers.js` | 11 KB | — |
| `apps/web/views/stats.js` | 9 KB | — |
| `apps/web/views/account.js` | 26 KB | — |
| `apps/admin/admin.js` | 21 KB (7 KB gzip) | — |
| admin shell total | — | 70 KB |

Sizes are measured on the artifact that ships (LF line endings). `.gitattributes`
normalizes every checkout to LF, and the checker collapses CRLF before measuring,
so a Windows `core.autocrlf=true` tree reports the same numbers as Linux CI.

Current measured totals are reported on every run:

```powershell
python services/workers/check_perf_budget.py
```

## Delivery rules

- External scripts must be `defer`red (`/app.js` and `/admin.js`).
- No remote runtime scripts/stylesheets; metadata links (canonical/OG) are
  excluded because they are not assets.
- Static JS/CSS/browser cache lifetimes are in `docs/CACHING.md`.
- Images rendered from provider data use `loading="lazy"` and `decoding="async"`
  in the match-centre renderer.

## Verification

```powershell
python -m unittest tests.unit.test_phase6_perf -v
python services/workers/check_perf_budget.py
```

Tests cover the real repository budget, component renderer existence, the pure
fence, deferred scripts and negative cases (unregistered section, missing
`defer`) in a temporary fixture tree.
