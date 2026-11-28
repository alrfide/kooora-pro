"""Phase 4 cache-policy guardrails."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api.cache.redis_cache import Cache
from services.api.cache.response_cache import ResponseCache
from services.api.http import cache_policy


class CachePolicyTests(unittest.TestCase):
    def test_public_api_gets_are_allowlisted_and_private_routes_are_not(self):
        for path in ("/api/matches", "/api/v1/matches?limit=2", "/api/news",
                     "/api/broadcast/guide", "/api/v1/openapi.json"):
            with self.subTest(path=path):
                self.assertTrue(cache_policy.is_cacheable_api_get(path))
        for path in ("/api/admin/summary", "/api/v1/admin/summary", "/api/auth/login",
                     "/api/community/polls", "/api/favorites", "/api/notifications",
                     "/api/premium/status", "/api/health/ready", "/api/pay/test/x/confirm"):
            with self.subTest(path=path):
                self.assertFalse(cache_policy.is_cacheable_api_get(path))
        self.assertFalse(cache_policy.is_cacheable_api_get("/api/matches", method="POST"))

    def test_headers_distinguish_browser_cdn_and_private(self):
        public = cache_policy.headers_for("/api/matches", 200, "GET")
        self.assertIn("public", public["Cache-Control"])
        self.assertIn("s-maxage", public["CDN-Cache-Control"])
        self.assertIn("stale-while-revalidate", public["Surrogate-Control"])
        self.assertIn("Authorization", public["Vary"])
        self.assertEqual(cache_policy.headers_for("/api/favorites", 200, "GET"),
                         {"Cache-Control": "no-store"})
        self.assertEqual(cache_policy.headers_for("/api/matches", 500, "GET"),
                         {"Cache-Control": "no-store"})
        static = cache_policy.static_headers("/app.js")
        self.assertEqual(static["X-Cache-Policy"], "static")
        self.assertIn("max-age=3600", static["CDN-Cache-Control"])
        self.assertIn("no-cache", cache_policy.static_headers("/service-worker.js")["Cache-Control"])

    def test_etag_tracks_file_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "asset.js"
            target.write_text("v1", encoding="utf-8")
            first = cache_policy.file_etag(target)
            self.assertEqual(first, cache_policy.file_etag(target))
            target.write_text("v2-longer", encoding="utf-8")
            self.assertNotEqual(first, cache_policy.file_etag(target))

    def test_cache_key_ignores_query_order(self):
        self.assertEqual(
            cache_policy.normalize_key("GET", "/api/matches", "b=2&a=1"),
            cache_policy.normalize_key("GET", "/api/matches", "a=1&b=2"))


class ResponseCacheTests(unittest.TestCase):
    def setUp(self):
        backend = Cache(url="", prefix=f"kooora:test:{time.time_ns()}:", default_ttl=60)
        self.cache = ResponseCache(backend=backend)

    def test_entry_is_served_until_generation_changes(self):
        key = self.cache.key("GET", "/api/matches", "limit=2")
        self.cache.set(key, {"items": [1]}, 200)
        self.assertEqual(self.cache.get(key),
                         {"generation": self.cache.get(key)["generation"],
                          "payload": {"items": [1]}, "status": 200})
        self.cache.invalidate_all()
        self.assertIsNone(self.cache.get(key))
        self.cache.set(key, {"items": [2]}, 200)
        self.assertEqual(self.cache.get(key)["payload"], {"items": [2]})

    def test_empty_backend_does_not_break_cache(self):
        self.assertIsNone(self.cache.get("missing"))
        self.assertIsInstance(self.cache.backend, str)


if __name__ == "__main__":
    unittest.main()
