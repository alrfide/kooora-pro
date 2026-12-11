# Database Cooperation — Supabase primary, Neon replica

Owner instruction 2026-12-11: "sync the two databases and make them
cooperative and organized, arranged smartly." This is the design.
Nothing here runs until **2027-01-01**: Neon is quota-frozen
(probed 2026-12-11: HTTP 402, one tiny query, no retry) and reading
Supabase in bulk now would burn the egress we are dieting
(docs/QUOTA_SURVIVAL_PLAN.md).

## Roles — one writer, no split-brain

- **Supabase** (project `cpgubdkhgbvalpltlmor`, Tokyo): sole
  primary. The gateway, sync pipelines, and admin write here and
  only here.
- **Neon** (project `lively-queen-41856986`, Frankfurt): one-way
  replica/backup. It receives deltas; it never accepts application
  writes while Supabase is primary.
- **No dual-write, ever.** Two writers on free quotas is how the
  5.805 GB Neon freeze and the Supabase overrun happened; a
  replica that also writes would diverge silently and failover
  would become data loss. Cooperation means one direction,
  verified, on a budget.

## Delta sync (weekly, budgeted)

- Tables: `canonical_entity` (watermark `updated_at`),
  `source_record` (`last_seen_at`), `entity_link` and
  `hub_transfers` (`created_at`). Both watermark columns are epoch
  seconds bumped on every upsert, so "changed since last run" is
  one indexed range read per table.
- Schedule: weekly, low-traffic window (e.g. Monday 04:00 UTC,
  after sync-history), from GitHub Actions like the other syncs.
- Encoding: gzipped JSON lines with a header (table, watermark
  window, row count) and a SHA-256 checksum, verified before
  apply. Pure helpers live in
  `services/api/sync/db_cooperation.py` (unit-tested locally
  2026-12-11, no live DB touched).
- **Egress cap: 8 MB compressed per batch** (~1.1 MB/day
  amortised against the ~183 MB/day Supabase pace). A batch over
  the cap is refused and split by watermark window — cooperation
  must never re-create the quota disease.
- Apply: upsert by primary key on Neon, in watermark order, one
  transaction per table; advance the stored watermark only after
  the checksum and row count verify.
- Deletes: neither table has delete writers today (upsert-only).
  If a delete path is ever added, tombstones must ship first or
  failover resurrects deleted rows.

## First sync — 2027-01-01

1. Confirm Neon answers (quota reset) with one tiny probe.
2. Seed from **one compressed snapshot**: a single `pg_dump`
   (custom format, compressed) of Supabase, restored to Neon.
   One transfer, measured, inside the January proof window —
   never row-by-row reads. If the dump would break the daily
   egress pace, split across two nights by table.
3. Record the snapshot watermark per table (max `updated_at` /
   `last_seen_at` at dump time); weekly deltas start from there.
4. Verify: row counts per table match, spot-check hub/search
   against Neon in a throwaway gateway config, then switch the
   weekly backup to dump Neon instead of Supabase.

## Failover runbook

Trigger: Supabase unreachable or restricted (fair-use action,
outage) with the gateway down — not slowness alone.

1. Confirm with `/api/health` (`canonical_store.ready=false`)
   plus one direct probe; do not fail over on a single blip.
2. Flip the four Render database URL variables to the Neon
   strings (pattern: `audit/supabase_migration_backup.json` holds
   the previous values; keep an equivalent Neon file, secrets
   never in chat or git). Backend flags stay `postgres`.
3. Redeploy gateway; verify health `database=postgres`, hub,
   search, match centre. Announce degraded mode: data is as of
   the last weekly delta — up to 7 days stale, stated honestly.
4. While failed over, Neon becomes the writer. **Supabase must
   not accept writes** in this state, or the two diverge.
5. Failback (Supabase healthy again): reverse the delta direction
   for the failover window (Neon → Supabase, same watermark
   method), verify counts, flip variables back, resume weekly
   Supabase → Neon deltas. If the reverse delta cannot be
   verified, stay on Neon and say so — a known-stale replica
   beats a silently diverged primary.

## What this buys

- A second, independent quota: one provider's fair-use action no
  longer takes the platform down.
- Backups dump the replica: zero Supabase egress for backups.
- A rehearsed, honest failover with a stated staleness bound,
  instead of the improvised SQLite fallbacks of November.
