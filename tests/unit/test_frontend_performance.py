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

    def test_day_feed_fetch_has_a_timeout(self):
        # A hung day-feed fetch (e.g. during a cold start) used to leave
        # feedDayCache stuck on 'loading' forever: the Today/Yesterday/
        # Tomorrow views rendered the empty text all session while the tab
        # badge counted matches from the main window. The fetch must carry
        # the same AbortController timeout pattern as the main feed fetch,
        # so a stall resolves to the retryable 'error' state instead.
        app = (ROOT / "apps" / "web" / "app.js").read_text(encoding="utf-8")
        start = app.index("async function ensureDayFeed")
        body = app[start:start + 900]
        self.assertIn("AbortController", body)
        self.assertIn("controller.abort()", body)

    def test_league_page_links_use_stored_name_not_localized(self):
        # League page URLs must be built from the raw stored (English)
        # league name: the server's league directory is keyed by it.
        # Slugifying the LOCALIZED display name produced Arabic slugs
        # that 404'd (owner screenshot: the Saudi league page).
        for rel in ("apps/web/app.js", "apps/web/views/home.js"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("leagueSlugFor(leagueName(", src,
                             f"{rel} must not slugify the localized league name")

    def test_service_worker_cache_version_was_bumped(self):
        worker = (ROOT / "apps" / "web" / "service-worker.js").read_text(encoding="utf-8")
        self.assertIn("kooora-pro-shell-v54", worker)
        self.assertNotIn("kooora-pro-shell-v32", worker)

    def test_accessibility_and_mobile_targets(self):
        css = (ROOT / "apps" / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("min-height: 44px", css)

    def test_no_python_casefold_in_frontend_js(self):
        # Regression guard (daily audit 2026-11-29): league.js called
        # String.prototype.casefold() — a Python method that does not
        # exist in JavaScript — inside lgLoadScorers(). The try/catch
        # swallowed the TypeError and set scorersErr, so the league
        # page's scorers tab showed "Something went wrong" for EVERY
        # league in every browser, while the other tabs worked fine.
        # Frontend JS must use toLowerCase(), never casefold().
        for path in sorted((ROOT / "apps" / "web").rglob("*.js")):
            src = path.read_text(encoding="utf-8")
            self.assertNotIn(".casefold(", src,
                             f"{path.relative_to(ROOT)} must not call "
                             "casefold(): it is not a JavaScript method")
        league = (ROOT / "apps" / "web" / "views" / "league.js").read_text(encoding="utf-8")
        start = league.index("async function lgLoadScorers")
        body = league[start:start + 700]
        self.assertIn(".toLowerCase()", body,
                      "lgLoadScorers must fold club names with toLowerCase()")


if __name__ == "__main__":
    unittest.main()
