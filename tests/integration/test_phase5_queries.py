"""HTTP smoke tests for the Phase 5 batched community queries."""
import importlib
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-phase5-http.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-phase5-http-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

server = importlib.import_module("server")
db = importlib.import_module("services.api.db")


class BatchedHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

        db_path = Path(os.environ["DATABASE_PATH"])
        if db_path.exists():
            db_path.unlink()
        with sqlite3.connect(db_path) as conn:
            conn.executescript(db.SQLITE_SCHEMA_SQL)
            conn.execute("INSERT INTO users(id,username,email,password_hash,created_at) VALUES('user:1','fan1','fan1@example.com','x',1)")
            conn.execute("INSERT INTO community_polls(id,user_id,question,options_json,created_at) VALUES('poll:1','user:1','Winner?','[\"A\",\"B\"]',1)")
            conn.executemany(
                "INSERT INTO community_votes(poll_id,user_id,option_index,created_at) VALUES('poll:1',?,?,1)",
                [("user:1", 0), ("user:2", 0), ("user:3", 1)])
            conn.execute("INSERT INTO community_posts(id,user_id,content,created_at) VALUES('post:1','user:1','Hello',1)")
            conn.executemany(
                "INSERT INTO community_reactions(post_id,user_id,reaction,created_at) VALUES('post:1',?,?,1)",
                [("user:1", "love"), ("user:2", "fire"), ("user:3", "love")])

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as response:
            return json.loads(response.read())

    def test_polls_endpoint_returns_batched_vote_counts(self):
        payload = self._get("/api/community/polls")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["items"][0]["counts"], [2, 1])
        self.assertEqual(payload["items"][0]["total_votes"], 3)

    def test_posts_endpoint_returns_batched_reaction_counts(self):
        payload = self._get("/api/community/posts")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["items"][0]["reactions"], {"love": 2, "fire": 1})


if __name__ == "__main__":
    unittest.main()
