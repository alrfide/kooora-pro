import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONT = ROOT / "apps" / "web"

class MobilePWATests(unittest.TestCase):
    def test_manifest_is_installable(self):
        manifest = json.loads((FRONT / "manifest.webmanifest").read_text())
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/?source=pwa")
        self.assertTrue(any(icon["sizes"] == "192x192" for icon in manifest["icons"]))
        self.assertTrue(any(icon["sizes"] == "512x512" for icon in manifest["icons"]))

    def test_shell_and_offline_assets_exist(self):
        for name in ("service-worker.js", "offline.html", "icons/icon.svg", "icons/icon-192.png", "icons/icon-512.png"):
            self.assertTrue((FRONT / name).is_file(), name)

    def test_service_worker_does_not_cache_private_apis(self):
        worker = (FRONT / "service-worker.js").read_text()
        self.assertIn("url.pathname==='/api/matches'", worker)
        self.assertIn("request.method!=='GET'", worker)
        self.assertIn("kooora-pro-shell-v53", worker)

    def test_mobile_account_session_persists(self):
        app = (FRONT / "app.js").read_text()
        self.assertIn("localStorage.getItem('kooora-fan-token')", app)
        self.assertIn("localStorage.setItem('kooora-fan-token',fanToken)", app)

    def test_data_saver_throttles_periodic_refresh(self):
        app = (FRONT / "app.js").read_text()
        self.assertIn("localStorage.getItem('kooora-data-saver')==='1'?120000:30000", app)

    def test_index_declares_manifest_and_mobile_dock(self):
        page = (FRONT / "index.html").read_text()
        self.assertIn('/manifest.webmanifest', page)
        self.assertIn('class="mobile-dock"', page)
        self.assertIn('id="app-settings"', page)

if __name__ == "__main__":
    unittest.main()
