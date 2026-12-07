"""Audit cycle 274: periodic live refresher + stuck-refresh watchdog.

The live list is demand-driven only: at low-traffic hours no request
arrives to trigger the stale-while-revalidate refresh, so
/api/matches?status=live froze at 62' while the match centre (fresh
per request) showed 90' (observed live 2026-12-07 ~02:57Z, self-healed
~03:00Z when probing requests triggered the refresh). A daemon loop
now re-checks the ESPN cache on a fixed cadence; a refresh flagged
for >10 min is presumed hung and its guard is released.
"""
import os
import sys
import tempfile
import time
import unittest
import urllib.request  # noqa: F401  (must load stdlib http.* before services/api shadows `http`)
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("DATABASE_PATH", str(Path(tempfile.gettempdir()) / "kooora-live-refresh-test.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(Path(tempfile.gettempdir()) / "kooora-live-refresh-test-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "services" / "api"))

import server


class SpawnRefreshTests(unittest.TestCase):
    def setUp(self):
        self._orig_refreshing = dict(server.REFRESHING)
        self._orig_started = dict(server.REFRESH_STARTED)
        server.REFRESHING.update({"espn": False, "api-football": False})
        server.REFRESH_STARTED.update({"espn": 0.0, "api-football": 0.0})

    def tearDown(self):
        for _ in range(50):
            if not any(server.REFRESHING.values()):
                break
            time.sleep(0.1)
        server.REFRESHING.update(self._orig_refreshing)
        server.REFRESH_STARTED.update(self._orig_started)

    def test_second_spawn_is_blocked_while_refresh_runs(self):
        ran = []

        def work():
            ran.append(1)
            time.sleep(0.05)

        self.assertTrue(server._spawn_refresh("espn", work))
        self.assertFalse(server._spawn_refresh("espn", work))
        time.sleep(0.3)
        self.assertEqual(ran, [1])

    def test_stuck_guard_older_than_threshold_is_released(self):
        server.REFRESHING["espn"] = True
        server.REFRESH_STARTED["espn"] = time.time() - server.REFRESH_STUCK_SECONDS - 1
        ran = []
        self.assertTrue(server._spawn_refresh("espn", lambda: ran.append(1)))
        time.sleep(0.3)
        self.assertEqual(ran, [1])

    def test_fresh_guard_is_not_released(self):
        server.REFRESHING["espn"] = True
        server.REFRESH_STARTED["espn"] = time.time()
        self.assertFalse(server._spawn_refresh("espn", lambda: None))


class MaybeRefreshLiveTests(unittest.TestCase):
    def setUp(self):
        self._orig_cache = dict(server.ESPN_CACHE)
        self._orig_enabled = server.espn_enabled
        server.espn_enabled = lambda: True

    def tearDown(self):
        server.ESPN_CACHE.update(self._orig_cache)
        server.espn_enabled = self._orig_enabled

    def test_fresh_cache_is_a_noop(self):
        server.ESPN_CACHE.update({"items": [{"id": "x"}], "at": time.time() - 10})
        with mock.patch.object(server, "_spawn_refresh") as spawn:
            self.assertFalse(server._maybe_refresh_live())
            spawn.assert_not_called()

    def test_stale_cache_spawns_espn_refresh(self):
        server.ESPN_CACHE.update(
            {"items": [{"id": "x"}], "at": time.time() - server.LIVE_REFRESH_INTERVAL - 1})
        with mock.patch.object(server, "_spawn_refresh", return_value=True) as spawn:
            self.assertTrue(server._maybe_refresh_live())
            spawn.assert_called_once_with("espn", server._refresh_espn_cache)

    def test_cold_cache_spawns_espn_refresh(self):
        server.ESPN_CACHE.update({"items": None, "at": 0})
        with mock.patch.object(server, "_spawn_refresh", return_value=True) as spawn:
            self.assertTrue(server._maybe_refresh_live())
            spawn.assert_called_once_with("espn", server._refresh_espn_cache)

    def test_disabled_espn_mode_never_spawns(self):
        server.espn_enabled = lambda: False
        server.ESPN_CACHE.update({"items": None, "at": 0})
        with mock.patch.object(server, "_spawn_refresh") as spawn:
            self.assertFalse(server._maybe_refresh_live())
            spawn.assert_not_called()


class LiveRefreshWiringTests(unittest.TestCase):
    def test_main_starts_the_live_refresh_loop(self):
        src = (ROOT / "services" / "api" / "server.py").read_text(encoding="utf-8")
        self.assertIn("init_db();_start_live_refresh_loop();", src)

    def test_start_loop_is_idempotent(self):
        # Only the flag is exercised here: starting the real daemon
        # thread inside the shared test process would keep ticking
        # _maybe_refresh_live for the rest of the suite run.
        server.LIVE_REFRESH_LOOP["started"] = True
        try:
            self.assertFalse(server._start_live_refresh_loop())
        finally:
            server.LIVE_REFRESH_LOOP["started"] = False


if __name__ == "__main__":
    unittest.main()
