# Deterministic seeds (Phase 9)

`database/seeds/catalog.json` is a static starter catalog for offline
development, tests and genuinely cold stores. It contains only reference
leagues and teams with stable `seed-*` IDs and provenance
(`source: "seed"`, `seed: true`). It never seeds scores, fixture status,
live state, users or payments.

## Runner

```powershell
python database/seed.py --verify                         # validate only
python database/seed.py                                  # seed the canonical SQLite store
python database/seed.py --database /tmp/canonical.db     # explicit target
python database/seed.py --backend postgres --dsn <url>   # optional production backend
```

`database/seed.py` validates the catalog before writing, then uses
`CanonicalStore.ensure_entity`, `record_source` and `link_source`. Every write
is an upsert on a stable identity, so re-running converges rather than
duplicating: 4 leagues, 8 teams, 12 source records and 12 links.

Verification failures are returned as JSON with exit code 2; no database is
opened when `--verify` is used.

## Relationship to providers

Seeds are the **offline fallback** in
`services/api/providers/registry.py::fallback`. They are not a competing live
source: provider syncs still own scores, standings and metadata, and every
provider record is de-duplicated through `identity.py` +
`sync/multi_provider.py`. Seed entities simply give a cold installation a
stable, honestly-labelled directory before the first successful sync.

## Tests

```powershell
python -m unittest tests.unit.test_phase9_seeds -v
python -m unittest tests.integration.test_phase9_seeds -v
```

Coverage: catalogue labels and absence of live fields, duplicate/type
rejection, provider selection and secret-free diagnostics, CLI verify/apply,
idempotent re-application and queryable provenance.
