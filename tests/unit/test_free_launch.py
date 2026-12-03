"""Free-launch boot order: the gateway must listen before the first sync.

Cycle 100 (2026-12-01): with the initial ESPN sync running in the foreground
before the server started, a fresh container listened on $PORT only after the
whole ESPN window (~60 s, longer when ESPN is slow from the host network).
Render judged the instance unhealthy before it ever served and killed it in a
restart loop (server_failed nonZeroExit, deploy update_failed 15 s after the
build) — the site was fully down even though the same code boots fine locally.
The server must therefore start FIRST and the initial sync must run in the
background, exactly like every maintenance-loop sync. These tests pin that
order structurally in infra/docker/start-free.sh, so a future re-ordering
back to a foreground sync fails loudly here instead of taking the site down.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra" / "docker" / "start-free.sh"


def _initial_sync_is_backgrounded(text: str) -> bool:
    """True when the empty-store ESPN sync runs in a backgrounded subshell."""
    return re.search(
        r"\(\s*\n\s*if python3 services/workers/sync_espn\.py; then",
        text,
    ) is not None and re.search(
        r"\) &\s*\nelse\s*\n\s*log \"مخزن موجود",
        text,
    ) is not None


class FreeLaunchBootOrderTests(unittest.TestCase):
    def test_script_exists(self):
        self.assertTrue(SCRIPT.is_file(), "start-free.sh missing")

    def test_initial_sync_runs_in_background(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertTrue(
            _initial_sync_is_backgrounded(text),
            "initial ESPN sync must run in a backgrounded subshell so the "
            "server can listen on $PORT first (cycle 100)",
        )

    def test_no_foreground_initial_sync(self):
        text = SCRIPT.read_text(encoding="utf-8")
        # The only sync_espn.py call in the empty-store branch is the
        # backgrounded one; a foreground `if python3 ...sync_espn.py` at
        # top level (the pre-cycle-100 shape) must be gone.
        foreground = re.findall(
            r"^  if python3 services/workers/sync_espn\.py; then",
            text,
            re.MULTILINE,
        )
        self.assertEqual(foreground, [])

    def test_demo_rows_cleaned_after_successful_sync(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("DELETE FROM matches WHERE source = ?", text)
        self.assertIn("demo cleanup: real matches=", text)

    def test_server_still_starts_in_foreground_last(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("exec python3 -m services.api.server", text)
        self.assertTrue(
            text.rstrip().endswith("exec python3 -m services.api.server"),
            "the server must remain the foreground process (last line)",
        )

    def test_predicate_rejects_pre_fix_shape(self):
        old = (
            'if [ "$NON_DEMO" -eq 0 ]; then\n'
            '  log "sync…"\n'
            '  if python3 services/workers/sync_espn.py; then\n'
            '    log "done."\n'
            '  fi\n'
            'else\n'
            '  log "مخزن موجود ($NON_DEMO مباراة حقيقية) — تخطّي المزامنة الأولى."\n'
            'fi\n'
        )
        self.assertFalse(_initial_sync_is_backgrounded(old))


def _first_pass_block(text: str) -> str:
    """The boot first-pass body (sleep 20 … TICK=0) of start-free.sh."""
    m = re.search(r"sleep 20\n(.*?)\n  TICK=0", text, re.DOTALL)
    return m.group(1) if m else ""


def _six_hour_block(text: str) -> str:
    """The every-6-hours (TICK % 12) body of start-free.sh."""
    m = re.search(r"TICK % 12\)\) -eq 0 \]; then\n(.*?)\n    fi", text, re.DOTALL)
    return m.group(1) if m else ""


class FreeLaunchSevenDayWindowTests(unittest.TestCase):
    """Cycle 102 (2026-12-03): the ESPN window reaches 7 days back.

    A container restart wipes the ephemeral sqlite store, and club squads
    are derived from persisted ESPN lineups — with the old 3-day-back
    window a club that had not played in 3 days showed an empty squad
    until it played again. After the Dec-2 restart Inter and PSG (last
    matches 4+ days back) had squad 0 while Arsenal (played Dec 2) had
    21. The boot first pass and the 6 h tick must therefore fetch 7 days
    back, so the following player-enrichment pass restores every club
    that played within the last week. The hot 30-min cadence stays
    recent-only (today..tomorrow) — widening it would burn the budget.
    """

    def test_boot_first_pass_fetches_seven_day_window_before_enrichment(self):
        text = SCRIPT.read_text(encoding="utf-8")
        block = _first_pass_block(text)
        self.assertIn("services/workers/sync_espn.py --days-back 7", block,
                      "boot first pass must fetch a 7-day-back ESPN window (cycle 102)")
        self.assertLess(block.index("sync_espn.py --days-back 7"),
                        block.index("sync_player_data.py"),
                        "the 7-day fetch must run BEFORE player enrichment in the first pass")

    def test_six_hour_tick_uses_seven_day_window(self):
        text = SCRIPT.read_text(encoding="utf-8")
        block = _six_hour_block(text)
        self.assertIn("services/workers/sync_espn.py --days-back 7", block,
                      "6 h tick must fetch the full window 7 days back (cycle 102)")

    def test_thirty_min_tick_stays_recent_only(self):
        text = SCRIPT.read_text(encoding="utf-8")
        # Exactly one recent-only fetch: the hot 30-min cadence must not
        # be widened along with the cold 6 h / boot windows.
        self.assertEqual(
            text.count("services/workers/sync_espn.py --days-back 0 --days-forward 1"), 1,
            "30-min tick must stay on the recent window (today..tomorrow)")

    def test_predicates_reject_three_day_window(self):
        old_first = (
            '  sleep 20\n'
            '  if [ "$POSTGRES_MODE" -eq 0 ]; then\n'
            '    nice -n 10 python3 services/workers/sync_thesportsdb.py >/dev/null 2>&1 || true\n'
            '    nice -n 10 python3 services/workers/sync_player_data.py >/dev/null 2>&1 || true\n'
            '  fi\n'
            '  TICK=0\n'
        )
        self.assertNotIn("sync_espn.py --days-back 7", _first_pass_block(old_first))
        old_six = (
            'if [ "$POSTGRES_MODE" -eq 0 ] && [ $((TICK % 12)) -eq 0 ]; then\n'
            '      nice -n 10 python3 services/workers/sync_espn.py >/dev/null 2>&1 || true\n'
            '    fi\n'
        )
        self.assertNotIn("sync_espn.py --days-back 7", _six_hour_block(old_six))


def _thirty_min_tick_block(text: str) -> str:
    """The 30-min tick body (sleep 1800 … the 6 h block) of start-free.sh."""
    m = re.search(r"sleep 1800\n(.*?)# Every 6 h", text, re.DOTALL)
    return m.group(1) if m else ""


class FreeLaunchMetadataTopUpTests(unittest.TestCase):
    """Cycle 111: the metadata sync tops up incrementally each tick.

    Live 2026-12-03: after the 06:15Z deploy the boot metadata pass
    landed only 4 clubs and the canonical store froze at 34 entities
    (the shared free test key died partway through the all-at-once boot
    run; the next full run is the 7-day tick), so /api/hub/teams showed
    4 clubs. A small batch (3 clubs) every 30 min -- skip-existing, so
    only uncovered clubs cost quota -- converges the directory within
    ~2 days instead of waiting for the next boot or the 7-day batch,
    and a burst that small cannot trip the key the way the full run
    does. The boot first pass keeps its full (unlimited) run.
    """

    def test_thirty_min_tick_tops_up_metadata_in_small_batches(self):
        text = SCRIPT.read_text(encoding="utf-8")
        block = _thirty_min_tick_block(text)
        self.assertIn("services/workers/sync_thesportsdb.py --limit 3", block,
                      "30-min tick must top up metadata a few clubs at a time (cycle 111)")

    def test_metadata_top_up_batch_stays_small(self):
        text = SCRIPT.read_text(encoding="utf-8")
        block = _thirty_min_tick_block(text)
        m = re.search(r"sync_thesportsdb\.py --limit (\d+)", block)
        self.assertIsNotNone(m, "tick must carry an explicit --limit")
        self.assertLessEqual(int(m.group(1)), 5,
                             "top-up batch must stay small or it re-creates the boot burst")

    def test_metadata_top_up_skipped_in_postgres_mode(self):
        text = SCRIPT.read_text(encoding="utf-8")
        block = _thirty_min_tick_block(text)
        self.assertIn('POSTGRES_MODE', block,
                      "in Postgres mode Actions own the metadata sync; the tick top-up must not run there")

    def test_boot_first_pass_still_runs_full_metadata_sync(self):
        text = SCRIPT.read_text(encoding="utf-8")
        block = _first_pass_block(text)
        self.assertIn("services/workers/sync_thesportsdb.py", block,
                      "boot first pass must keep its full metadata run (cycle 111)")
        self.assertNotIn("sync_thesportsdb.py --limit", block,
                         "the boot run must not be capped -- the tick is the incremental path")

    def test_predicate_rejects_old_tick(self):
        old_tick = (
            '    sleep 1800\n'
            '    TICK=$((TICK+1))\n'
            '    nice -n 10 python3 services/workers/sync_espn.py --days-back 0 --days-forward 1 >/dev/null 2>&1 || true\n'
            '    nice -n 10 python3 services/workers/sync_player_data.py >/dev/null 2>&1 || true\n'
            '    # Every 6 h (12 ticks): full ESPN window, 7 days back (15 x 22 =\n'
        )
        self.assertNotIn("sync_thesportsdb.py --limit",
                         _thirty_min_tick_block(old_tick))


if __name__ == "__main__":
    unittest.main()
