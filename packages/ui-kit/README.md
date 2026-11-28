# UI kit / component boundaries (Phase 6)

The public app intentionally ships as a no-build bundle (`apps/web/app.js`), but
it is organized as components rather than one undifferentiated script:

- `component-manifest.json` is the registry. Every visible section has one
  owning renderer and one state key. New top-level UI must be registered here
  before it is added to `index.html`.
- Page renderers live in `apps/web/views/` (`home`, `match`, `league`, `team`,
  `player`, `news`, `transfers`, `stats`, `account`) and are loaded on demand by
  the shell. Each module owns its page root; the shell keeps routing and shared
  state.
- Pure helpers are fenced in `app.js` between `/*__PURE__*/` markers. They take
  data, return values and never touch `document`, `fetch` or `localStorage`.
  They are the first candidates for extraction into this package.
- Renderers own exactly one DOM root from the manifest. Cross-component updates
  go through `rerenderDynamic()`; components do not reach into each other's
  roots.
- Admin UI stays in `apps/admin` and is never imported by the web bundle.

`services/workers/check_perf_budget.py` enforces the byte/gzip budgets in
`packages/config/performance-budget.json` (shell and every lazy view module),
verifies that external scripts are deferred and confirms that every section root
in the web shell is registered.

## Extraction order

1. `match-utils` — the pure fence (filtering, grouping, statuses, league names).
2. `card-kit` — match card, news card, standings row shared by the view modules.
3. `overlay-kit` — match centre tabs and settings drawer.
4. `community-kit` — posts, polls and reaction controls.

Extraction keeps the no-build entry point: modules are served as separate files
and loaded on demand, so runtime behaviour and the shell contract are unchanged.
