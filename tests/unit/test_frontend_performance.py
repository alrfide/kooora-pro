from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class FrontendPerformanceTests(unittest.TestCase):
    def test_public_match_cache_is_bounded_and_resilient(self):
        app = (ROOT / "apps" / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("kooora-public-matches-v1", app)
        self.assertIn("MATCH_CACHE_MAX_AGE", app)
        self.assertIn("new AbortController()", app)
        self.assertIn("Request timed out", app)
        self.assertIn("Showing saved matches", app)
        self.assertIn("navigator.onLine", app)

    def test_data_saver_reduces_background_refresh(self):
        app = (ROOT / "apps" / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("return saver?120000:30000", app)
        self.assertIn("scheduleMatchRefresh()", app)
        self.assertIn("visibilityState==='visible'", app)

    def test_retry_registry_declared_before_use(self):
        # Regression guard for the Stage 4 TDZ freeze: assigning
        # retryActions.dayFeed before `const retryActions={}` threw a
        # ReferenceError during initial evaluation and killed the whole
        # boot for every visitor (site rendered headings only, no data).
        app = (ROOT / "apps" / "web" / "app.js").read_text(encoding="utf-8")
        declared = app.index("const retryActions={}")
        first_use = app.index("retryActions.")
        self.assertLess(declared, first_use,
                        "retryActions must be declared before its first assignment")

    def test_service_worker_cache_version_was_bumped(self):
        worker = (ROOT / "apps" / "web" / "service-worker.js").read_text(encoding="utf-8")
        self.assertIn("kooora-pro-shell-v47", worker)
        self.assertNotIn("kooora-pro-shell-v32", worker)

    def test_accessibility_and_mobile_targets(self):
        css = (ROOT / "apps" / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("min-height: 44px", css)


if __name__ == "__main__":
    unittest.main()
