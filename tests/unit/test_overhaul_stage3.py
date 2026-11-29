"""Overhaul Stage 3: global search overlay static contract."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class SearchOverlayStaticTests(unittest.TestCase):
    def test_lazy_modules_exist(self):
        self.assertTrue((ROOT / "apps/web/views/search.js").is_file())
        self.assertTrue((ROOT / "apps/web/views/search.css").is_file())
        self.assertTrue((ROOT / "apps/web/views/directory.js").is_file())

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

    def test_directory_manifest_entry_points_to_lazy_bundle(self):
        manifest = json.loads((ROOT / "packages/ui-kit/component-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["web"]["directory"]["bundle"], "views/directory.js")
        self.assertEqual(manifest["web"]["directory"]["renderer"], "loadDirectoryView")


if __name__ == "__main__":
    unittest.main()
