"""Overhaul Stage 3: global search overlay static contract."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class SearchOverlayStaticTests(unittest.TestCase):
    def test_lazy_modules_exist(self):
        self.assertTrue((ROOT / "apps/web/views/search.js").is_file())
        self.assertTrue((ROOT / "apps/web/views/search.css").is_file())

    def test_search_module_exposes_controller(self):
        source = (ROOT / "apps/web/views/search.js").read_text(encoding="utf-8")
        for needle in ("window.KoooraSearch", "function searchOpen", "function searchClose",
                       "/api/search", "localStorage", "aria-modal"):
            self.assertIn(needle, source)

    def test_app_wires_entry_point_and_shortcut(self):
        source = (ROOT / "apps/web/app.js").read_text(encoding="utf-8")
        for needle in ("function openSearch", "data-search-open", "metaKey", "openTeamHub",
                       "window.KoooraTeamOpen"):
            self.assertIn(needle, source)

    def test_manifest_registers_overlay(self):
        manifest = json.loads((ROOT / "packages/ui-kit/component-manifest.json").read_text(encoding="utf-8"))
        self.assertIn("global-search", manifest.get("overlays", {}))
        self.assertEqual(manifest["overlays"]["global-search"]["bundle"], "views/search.js")

    def test_directory_is_lazy_module(self):
        # Daily audit 2026-11-29: the inline directory implementation lived in
        # app.js while views/directory.js sat unloaded (dead file), and the
        # search overlay called openCatalogProfile(), which only directory.js
        # defines -- a ReferenceError on every player-result click. The
        # directory now loads lazily from app.js and search goes through a
        # guarded opener that loads the module on demand.
        manifest = json.loads((ROOT / "packages/ui-kit/component-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["web"]["directory"]["bundle"], "views/directory.js")
        self.assertEqual(manifest["web"]["directory"]["renderer"], "loadDirectorySection")
        app = (ROOT / "apps/web/app.js").read_text(encoding="utf-8")
        self.assertNotIn("async function searchDirectory", app)
        self.assertIn("loadView('/views/directory.js'", app)
        self.assertIn("window.KoooraDirectory", app)

    def test_search_never_calls_undefined_open_catalog_profile(self):
        search = (ROOT / "apps/web/views/search.js").read_text(encoding="utf-8")
        self.assertIn("function searchOpenProfile", search)
        self.assertIn("typeof openCatalogProfile", search)
        self.assertNotIn("else openCatalogProfile(", search)
        # every remaining openCatalogProfile mention must sit inside the
        # guarded helper (defined above searchOpenItem), never in searchOpenItem
        body = search.split("function searchOpenItem", 1)[1]
        self.assertNotIn("openCatalogProfile", body)


if __name__ == "__main__":
    unittest.main()
