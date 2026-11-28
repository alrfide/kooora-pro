"""Phase 7 E2E smoke: the packaged gateway serves a usable application."""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-phase7-e2e.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-phase7-e2e-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402


class PackagedApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for env_name in ("DATABASE_PATH", "CANONICAL_DATABASE_PATH"):
            with sqlite3.connect(os.environ[env_name]) as connection:
                connection.executescript(primary_db.SQLITE_SCHEMA_SQL)
        cls.public = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.public_port = cls.public.server_address[1]
        threading.Thread(target=cls.public.serve_forever, daemon=True).start()

        # Launch the admin image's real entry point in a separate process. This
        # exercises the packaged app and avoids mutating a shared module-level
        # API_UPSTREAM that other suites configure for their own gateway.
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.admin_port = probe.getsockname()[1]
        env = os.environ.copy()
        env.update({"PORT": str(cls.admin_port),
                    "API_UPSTREAM": f"http://127.0.0.1:{cls.public_port}",
                    "PYTHONUNBUFFERED": "1"})
        cls.admin_process = subprocess.Popen(
            [sys.executable, "services/api/admin/app.py"], cwd=ROOT, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        for _ in range(40):
            if cls.admin_process.poll() is not None:
                break
            try:
                status, _body, _headers = cls._get(cls.admin_port, "/")
                if status == 200:
                    break
            except OSError:
                time.sleep(0.1)
        else:
            cls.admin_process.terminate()
            raise RuntimeError("admin console did not start within 4 seconds")

    @classmethod
    def tearDownClass(cls):
        cls.admin_process.terminate()
        cls.admin_process.wait(timeout=5)
        cls.public.shutdown()
        cls.public.server_close()

    @staticmethod
    def _get(port, path):
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read(), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)

    def test_public_gateway_serves_shell_health_and_openapi(self):
        status, body, _ = self._get(self.public_port, "/")
        self.assertEqual(status, 200)
        self.assertIn(b"KOOORA PRO", body)

        status, body, _ = self._get(self.public_port, "/api/health/ready")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ready"])

        status, body, _ = self._get(self.public_port, "/api/v1/openapi.json")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["openapi"], "3.1.0")

    def test_admin_bundle_is_not_served_by_public_gateway(self):
        status, _body, _ = self._get(self.public_port, "/admin.js")
        self.assertEqual(status, 404)
        status, _body, headers = self._get(self.public_port, "/app.js")
        self.assertEqual(status, 200)
        self.assertIn("max-age=3600", headers["Cache-Control"])

    def test_admin_console_serves_its_own_shell(self):
        status, body, headers = self._get(self.admin_port, "/")
        self.assertEqual(status, 200)
        self.assertIn(b"KOOORA", body)
        self.assertEqual(headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()
