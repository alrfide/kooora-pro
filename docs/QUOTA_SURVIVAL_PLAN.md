# Quota Survival Plan — Render hours + Supabase egress

Written 2026-12-11, while all four Render free services are suspended
(750 instance-hours/month exhausted 2026-12-10, return 2027-01-01)
and Supabase is over its free quota (grace to 2027-01-10, egress must
drop below 5.5 GB/month). Numbers marked *estimate* are not measured;
measure them in the 1–10 January window before trusting them.

## Why it broke

- Render free: **750 instance-hours/month shared by all four
  services** (gateway, admin, Football Portal, OpenMatchroom).
  A 31-day month has 744 hours, so the gateway kept awake 24/7 by
  UptimeRobot (5 min) + `keep-alive.yml` (10 min) consumed ~744 h
  alone, leaving ~6 h for the other three. Suspension was
  arithmetic, not bad luck.
- Supabase free egress: per-request full-table payload transfers
  (match centre 5,000 payloads/request, talent board 500× the
  statistics table, uncached hub/scouting snapshot reads, daily
  full `pg_dump`). Fixed in code 2026-12-11 (commits a918e7492b54,
  7e1d7d4205f2, 403008895991, e640cbd31555); live verification is
  pending the 2027-01-01 return.

## Render hour rationing (from 2027-01-01)

Budget: 750 h/month. Plan (*estimates* for the sleeping services):

| Service | Policy | Hours/month |
|---|---|---|
| Gateway (kooora-pro) | Awake 11:00–01:00 Asia/Aden (14 h/day, peak football window) | ~434 |
| Admin | Sleeps; wakes on owner visit only | ~15 |
| Football Portal | Sleeps; wakes on visit only | ~30 |
| OpenMatchroom | Sleeps; wakes on visit only | ~30 |
| **Total** | | **~509 of 750** |

Buffer ~240 h absorbs match-day overruns and deploy restarts.
Outside the window the gateway sleeps after ~15 idle minutes and
wakes on first visit (~1 min cold start) — the honest free-tier
trade, stated on the site if needed.

### Owner action (only the owner can do this)

**Pause the UptimeRobot monitor** for
`https://kooora-pro.onrender.com/api/health/ping`
(UptimeRobot dashboard → the monitor → Pause). A 5-minute ping is
what kept the gateway awake around the clock. Do not delete it;
pausing is enough, and it can resume if hosting ever moves to an
always-on plan.

### Workflow patches (apply via GitHub web UI; PAT lacks workflow scope)

1. `keep-alive.yml` — ping only inside the peak window
   (11:00–01:00 Asia/Aden = 08:00–22:00 UTC):

   ```yaml
   on:
     schedule:
       - cron: "*/10 8-21 * * *"
       - cron: "0,10,20,30,40,50 22 * * *"
   ```

2. `backup.yml` — daily full `pg_dump` is a full-database egress
   transfer every day. Weekly instead (−85%):

   ```yaml
   on:
     schedule:
       - cron: "7 2 * * 1"
   ```

   Once Neon cooperation is active (docs/DATABASE_COOPERATION.md),
   dump the Neon replica instead of Supabase: same backup, zero
   Supabase egress.

## Supabase egress budget

5.5 GB/month ≈ **183 MB/day** pace. Known recurring transfers
after the 2026-12-11 fixes (*estimates* until measured):

- Gateway reads: hub/search/scouting/talent cached 300 s, match
  centre prefiltered to one fixture's payloads. Audit probes
  every 30 min should now cost kilobytes-to-low-megabytes per
  cycle instead of megabytes per endpoint.
- sync-fixtures (every 6 h): mostly writes (ingress); dedupe
  reads are the egress part — watch the first week.
- sync-history / sync-metadata (weekly): upserts; history is
  ~7,082 matches per run.
- Backup: weekly after the patch above; measure the artifact
  size on 2027-01-01 — that is the dump's egress cost.

## 1–10 January 2027 proof window checklist

1. **Jan 1**: services return. Deploy latest `main` to the gateway
   first (Render API), verify `/api/health` shows
   `database=postgres`, then admin/portal/matchroom.
2. Confirm UptimeRobot monitor is **paused** and the two workflow
   patches above are applied before the first full day runs.
3. Check Supabase dashboard egress daily; pace must stay under
   ~183 MB/day. Record the numbers in the audit notes — estimates
   end here.
4. No bulk backfills, no venue/squad enrichment runs, no
   full-table audit probes during the window.
5. If pace is over budget by Jan 5: raise intelligence/search
   cache TTLs, pause sync-metadata for one cycle, and cut audit
   probe endpoints — in that order.
6. Jan 10: fair-use policy starts. Being under 5.5 GB with a
   measured daily pace is the pass condition; anything else risks
   restriction of the only live database.
7. Neon unfreezes Jan 1 too — start database cooperation per
   docs/DATABASE_COOPERATION.md, seeded from one compressed
   snapshot, never row-by-row reads.
