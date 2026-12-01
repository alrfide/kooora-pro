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


if __name__ == "__main__":
    unittest.main()
