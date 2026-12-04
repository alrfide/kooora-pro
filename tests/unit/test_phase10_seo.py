"""Phase 10 guardrails: SEO/i18n verifier and the ratings shadowing fix."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api import ratings as ratings_package  # noqa: E402
from services.api import seo_verify as verify  # noqa: E402

MIN_SHELL = ('<!doctype html><html lang="en" dir="ltr"><head>'
             '<meta charset="utf-8"><title>KOOORA PRO</title>'
             '<meta name="description" content="Football">'
             '<link rel="canonical" href="https://kooora.test/">'
             '<meta property="og:type" content="website">'
             '<meta property="og:site_name" content="KOOORA PRO">'
             '<meta property="og:title" content="KOOORA PRO">'
             '<meta property="og:description" content="Football">'
             '<meta property="og:url" content="https://kooora.test/">'
             '<meta property="og:image" content="https://kooora.test/icon.png">'
             '<meta property="og:locale" content="en_US">'
             '<meta name="twitter:card" content="summary_large_image">'
             '<meta name="google-site-verification" content="token">'
             '<link rel="manifest" href="/manifest.webmanifest">'
             '<link rel="icon" href="/icons/icon.svg" type="image/svg+xml">'
             '</head><body><script src="/app.js" defer></script></body></html>')

MIN_PAGE = ('<!DOCTYPE html><html lang="ar" dir="rtl"><head>'
            '<meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>Arsenal — KOOORA PRO</title>'
            '<meta name="description" content="Arsenal matches">'
            '<link rel="canonical" href="https://kooora.test/team/arsenal">'
            '<meta property="og:type" content="website">'
            '<meta property="og:title" content="Arsenal">'
            '<meta property="og:description" content="Arsenal matches">'
            '<meta name="twitter:card" content="summary">'
            '<script type="application/ld+json">'
            '{"@context":"https://schema.org","@type":"SportsTeam","name":"Arsenal"}'
            '</script></head><body><a class="skip-link" href="#main">Skip</a>'
            '<main id="main">Arsenal</main></body></html>')

MIN_I18N = ("const langs=['ar','en'];"
            "const names={ar:'العربية',en:'English'};"
            "const dict={en:{title:'Title',news:'News'},ar:{title:'العنوان'}};"
            "function t(key){const d=dict[currentLang]||dict.en;return d[key]??dict.en[key];}"
            "function setLang(l){document.documentElement.dir=l==='ar'?'rtl':'ltr';}")
MIN_SHELL_I18N = '<h1 data-i="title"></h1><h2 data-i="news"></h2>'


class ShellTests(unittest.TestCase):
    def test_complete_shell_passes(self):
        self.assertEqual(verify.verify_shell(MIN_SHELL), [])
        self.assertEqual(verify.verify_shell(MIN_SHELL, strict=True), [])

    def test_missing_meta_is_reported(self):
        issues = verify.verify_shell(MIN_SHELL.replace(
            '<meta name="twitter:card" content="summary_large_image">', ""))
        self.assertTrue(any("twitter:card" in issue for issue in issues))

    def test_placeholder_is_rejected_only_in_strict_mode(self):
        placeholder = MIN_SHELL.replace("https://kooora.test/", "https://kooora.example.com/")
        self.assertEqual(verify.verify_shell(placeholder), [])
        self.assertTrue(verify.verify_shell(placeholder, strict=True))


class RenderedPageTests(unittest.TestCase):
    def test_complete_page_passes(self):
        self.assertEqual(verify.verify_rendered(MIN_PAGE, strict=True,
                                                 expect_noindex=False), [])

    def test_noindex_expectations_are_enforced(self):
        demo = MIN_PAGE.replace('<meta charset="utf-8">',
                                '<meta charset="utf-8">'
                                '<meta name="robots" content="noindex,follow">')
        self.assertEqual(verify.verify_rendered(demo, expect_noindex=True), [])
        self.assertTrue(verify.verify_rendered(demo, expect_noindex=False))
        self.assertTrue(verify.verify_rendered(MIN_PAGE, expect_noindex=True))

    def test_invalid_jsonld_is_reported(self):
        broken = MIN_PAGE.replace(
            '{"@context":"https://schema.org","@type":"SportsTeam","name":"Arsenal"}',
            '{"@context":"https://schema.org",')
        issues = verify.verify_rendered(broken)
        self.assertTrue(any("JSON-LD" in issue for issue in issues))


class SitemapTests(unittest.TestCase):
    INDEX = ('<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/'
             'schemas/sitemap/0.9">'
             '<sitemap><loc>https://kooora.test/sitemap-main.xml</loc></sitemap>'
             '<sitemap><loc>https://kooora.test/sitemap-matches.xml</loc></sitemap>'
             '<sitemap><loc>https://kooora.test/sitemap-teams.xml</loc></sitemap>'
             '<sitemap><loc>https://kooora.test/sitemap-players.xml</loc></sitemap>'
             '<sitemap><loc>https://kooora.test/sitemap-leagues.xml</loc></sitemap>'
             '</sitemapindex>')
    URLSET = ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/'
              'schemas/sitemap/0.9"><url><loc>https://kooora.test/match/1</loc>'
              '<lastmod>2026-11-28</lastmod></url></urlset>')

    def test_valid_documents_pass(self):
        self.assertEqual(verify.verify_sitemap_index(self.INDEX, strict=True), [])
        self.assertEqual(verify.verify_urlset(self.URLSET, "matches", strict=True), [])

    def test_malformed_and_incomplete_documents_fail(self):
        self.assertTrue(verify.verify_sitemap_index("<sitemapindex></sitemapindex>"))
        missing = self.INDEX.replace(
            "<sitemap><loc>https://kooora.test/sitemap-leagues.xml</loc></sitemap>", "")
        self.assertTrue(any("sitemap-leagues" in issue
                            for issue in verify.verify_sitemap_index(missing)))
        bad_date = self.URLSET.replace("2026-11-28", "yesterday")
        self.assertTrue(any("lastmod" in issue for issue in verify.verify_urlset(bad_date)))

    def test_protocol_limit_is_enforced(self):
        large = self.URLSET.replace("</urlset>", "<url><loc>/x</loc></url>" * 50_000 + "</urlset>")
        self.assertTrue(any("limit" in issue for issue in verify.verify_urlset(large)))


class RobotsTests(unittest.TestCase):
    def test_policy(self):
        text = ("User-agent: *\nAllow: /\nDisallow: /api/admin/\n"
                "Disallow: /api/auth/\nDisallow: /api/account/\nDisallow: /metrics\n"
                "Sitemap: https://kooora.test/sitemap.xml\n")
        self.assertEqual(verify.verify_robots(text), [])
        self.assertTrue(verify.verify_robots(text.replace("Disallow: /api/admin/\n", "")))


class I18nTests(unittest.TestCase):
    def test_consistent_catalogue_passes(self):
        self.assertEqual(verify.verify_i18n(MIN_I18N, MIN_SHELL_I18N), [])

    def test_missing_shell_key_is_reported(self):
        issues = verify.verify_i18n(MIN_I18N, MIN_SHELL_I18N + '<b data-i="ghost"></b>')
        self.assertTrue(any("ghost" in issue for issue in issues))

    def test_missing_locale_and_rtl_are_reported(self):
        no_arabic = MIN_I18N.replace("ar:{title:'العنوان'}", "")
        self.assertTrue(any("ar" in issue for issue in verify.verify_i18n(
            no_arabic, MIN_SHELL_I18N)))
        no_rtl = MIN_I18N.replace("l==='ar'?'rtl'", "")
        self.assertTrue(any("RTL" in issue for issue in verify.verify_i18n(
            no_rtl, MIN_SHELL_I18N)))


class RegressionTests(unittest.TestCase):
    def test_ratings_package_reexports_the_engine(self):
        """Phase 3's package must not shadow the published engine again."""
        for symbol in ("VERSION", "SOURCE", "match_ratings", "season_ratings",
                       "team_of_the_week", "methodology", "position_group"):
            with self.subTest(symbol=symbol):
                self.assertTrue(hasattr(ratings_package, symbol))
        self.assertEqual(ratings_package.VERSION, "1.0")

    def test_project_artifacts_verify(self):
        report = verify.verify_project(ROOT)
        self.assertEqual(report["status"], "pass", report["issues"])
        self.assertEqual(report["languages"], 16)

    def test_cli_reports_a_clean_project(self):
        import subprocess
        result = subprocess.run([sys.executable, "services/workers/check_seo.py"],
                                cwd=ROOT, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "pass")


class LeagueSlugAliasTests(unittest.TestCase):
    def test_arabic_league_slugs_resolve_to_canonical(self):
        # The app displays Arabic league names; URLs generated from the
        # localized name (e.g. the Saudi league's Arabic slug) must heal
        # to the canonical stored-name slug instead of 404ing.
        from services.api import seo_pages
        self.assertEqual(
            seo_pages.LEAGUE_SLUG_ALIASES[seo_pages.slugify('الدوري السعودي للمحترفين')],
            'saudi-pro-league')
        self.assertEqual(
            seo_pages.LEAGUE_SLUG_ALIASES[seo_pages.slugify('الدوري الإنجليزي الممتاز')],
            'premier-league')
        self.assertEqual(
            seo_pages.LEAGUE_SLUG_ALIASES[seo_pages.slugify('دوري أبطال أوروبا')],
            'uefa-champions-league')

    def test_ascii_fold_strips_diacritics(self):
        # Cycle 156: NFKD fold used to heal ASCII spellings of league
        # names carrying non-ASCII letters.
        from services.api import seo_pages
        self.assertEqual(seo_pages.ascii_fold('Süper Lig'), 'Super Lig')
        self.assertEqual(seo_pages.ascii_fold('Brasileirão Série A'),
                         'Brasileirao Serie A')
        self.assertEqual(seo_pages.ascii_fold('Premier League'),
                         'Premier League')

    def test_ascii_folded_league_slugs_resolve_to_canonical(self):
        # Cycle 156: the two leagues whose stored names carry non-ASCII
        # letters (Süper Lig, Brasileirão Série A) 404 on their natural
        # ASCII spelling (/league/super-lig) although the sitemap's
        # canonical slug keeps the Unicode letters. The ASCII fold must
        # heal to the canonical slug, like the Arabic aliases above.
        from services.api import seo_pages
        self.assertEqual(
            seo_pages.LEAGUE_SLUG_ALIASES['super-lig'], 'süper-lig')
        self.assertEqual(
            seo_pages.LEAGUE_SLUG_ALIASES['brasileirao-serie-a'],
            'brasileirão-série-a')
        # No self-alias: a canonical slug must never be a key, and every
        # alias value must be a canonical slug (no sitemap duplicates —
        # the sitemap keeps the canonical slug only).
        canonical = {seo_pages.slugify(en)
                     for en, _ in seo_pages._LEAGUE_NAME_PAIRS}
        for key, value in seo_pages.LEAGUE_SLUG_ALIASES.items():
            self.assertNotIn(key, canonical)
            self.assertIn(value, canonical)


if __name__ == "__main__":
    unittest.main()
