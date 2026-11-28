"""Phase 5 guardrails: versioned migrations, batched queries, Redis sessions."""
import importlib.util
import os
import sqlite3
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def load_migrate():
    path = ROOT / "database" / "migrate.py"
    spec = importlib.util.spec_from_file_location("kooora_migrate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.migrate = load_migrate()

    def test_numbered_up_down_pairs_are_discovered_in_order(self):
        found = self.migrate.discover()
        self.assertEqual([item["version"] for item in found], [1, 3, 4])
        self.assertTrue(all(item["up"].is_file() and item["down"].is_file()
                            for item in found))
        self.assertNotIn("legacy", " ".join(item["name"] for item in found))

    def test_missing_down_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "007_partial.up.sql").write_text("SELECT 1;", encoding="utf-8")
            with self.assertRaises(self.migrate.MigrationError):
                self.migrate.discover(directory)

    def test_transaction_control_is_owned_by_the_runner(self):
        for item in self.migrate.discover():
            for direction in ("up", "down"):
                sql = self.migrate.migration_sql(item[direction])
                self.assertNotIn("BEGIN", sql.upper())
                self.assertNotIn("COMMIT", sql.upper())

    def test_covering_indexes_have_a_matching_rollback(self):
        up = (ROOT / "database" / "migrations" / "004_query_indexes.up.sql").read_text(encoding="utf-8")
        down = (ROOT / "database" / "migrations" / "004_query_indexes.down.sql").read_text(encoding="utf-8")
        for name in ("idx_favorites_entity_user", "idx_community_reactions_post_reaction",
                     "idx_community_votes_poll_option", "idx_matches_source_kickoff",
                     "idx_users_active"):
            self.assertIn(name, up)
            self.assertIn(name, down)

    def test_verify_command_succeeds_offline(self):
        self.assertEqual(self.migrate.main(["verify"]), 0)

    def test_runtime_postgres_schema_comes_from_the_migration(self):
        from services.api import db
        expected = (ROOT / "database" / "migrations" / "003_primary_store.up.sql").read_text(encoding="utf-8")
        self.assertEqual(db.postgres_schema_sql(), expected)


class BatchedQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_PATH", str(Path(tempfile.gettempdir()) / "kooora-phase5.db"))
        os.environ.setdefault("CANONICAL_DATABASE_PATH", str(Path(tempfile.gettempdir()) / "kooora-phase5-canonical.db"))
        sys.path.insert(0, str(ROOT / "services" / "api"))
        cls.server = importlib.import_module("server")
        cls.db = importlib.import_module("services.api.db")

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(self.db.SQLITE_SCHEMA_SQL)
        self.conn.executemany(
            "INSERT INTO users(id,username,email,password_hash,created_at) VALUES(?,?,?,?,?)",
            [(f"user:{i}", f"fan{i}", f"fan{i}@example.com", "x", 1) for i in range(1, 4)])
        self.conn.executemany(
            "INSERT INTO notification_preferences(user_id,goals,kickoff,full_time,red_cards) VALUES(?,?,?,?,?)",
            [("user:1", 1, 1, 1, 1), ("user:2", 0, 1, 0, 0), ("user:3", 1, 0, 1, 1)])
        self.conn.executemany(
            "INSERT INTO favorites(id,user_id,entity_type,entity_id,created_at) VALUES(?,?,?,?,?)",
            [(1, "user:1", "team", "team:alpha", 1), (2, "user:2", "team", "team:alpha", 1),
             (3, "user:3", "league", "league:x", 1)])

    def tearDown(self):
        self.conn.close()

    def test_notification_fanout_uses_one_statement_and_respects_preferences(self):
        class Counting:
            def __init__(self, conn):
                self.conn, self.calls = conn, 0

            def execute(self, sql, params=()):
                self.calls += 1
                return self.conn.execute(sql, params)

        spy = Counting(self.conn)
        created = self.server.notify_followers(
            spy, {("team", "team:alpha"), ("league", "league:x")},
            "goals", "Goal", "Alice scored", "match:1", "event:1")
        self.assertEqual(spy.calls, 1)
        self.assertEqual(created, 2)
        rows = self.conn.execute("SELECT user_id,id FROM notifications ORDER BY user_id").fetchall()
        self.assertEqual([r["user_id"] for r in rows], ["user:1", "user:3"])
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        # Replaying the same event is a no-op thanks to (user_id, event_id).
        self.assertEqual(self.server.notify_followers(
            self.conn, {("team", "team:alpha")}, "goals", "Goal", "Alice scored",
            "match:1", "event:1"), 0)

    def test_invalid_notification_category_is_rejected(self):
        with self.assertRaises(ValueError):
            self.server.notify_followers(self.conn, {("team", "t")}, "DROP TABLE users", "x", "x", "m", "e")

    def test_poll_results_are_aggregated_with_two_queries(self):
        self.conn.execute("INSERT INTO community_polls(id,user_id,question,options_json,created_at) VALUES(?,?,?,?,?)",
                          ("poll:1", "user:1", "Winner?", '["A","B"]', 1))
        self.conn.execute("INSERT INTO community_polls(id,user_id,question,options_json,created_at) VALUES(?,?,?,?,?)",
                          ("poll:2", "user:2", "Next?", '["X","Y"]', 2))
        self.conn.executemany(
            "INSERT INTO community_votes(poll_id,user_id,option_index,created_at) VALUES(?,?,?,?)",
            [("poll:1", "user:1", 0, 1), ("poll:1", "user:2", 0, 1),
             ("poll:1", "user:3", 1, 1), ("poll:2", "user:2", 1, 1)])
        polls = [dict(r) for r in self.conn.execute("SELECT * FROM community_polls ORDER BY id")]
        for poll in polls:
            poll["username"] = "fan1"  # the handler supplies this via JOIN users

        class Counting:
            def __init__(self, conn):
                self.conn, self.calls = conn, 0

            def execute(self, sql, params=()):
                self.calls += 1
                return self.conn.execute(sql, params)

        spy = Counting(self.conn)
        result = self.server.poll_results(spy, polls, {"id": "user:2"})
        self.assertEqual(spy.calls, 2)
        self.assertEqual(result[0]["counts"], [2, 1])
        self.assertEqual(result[0]["my_vote"], 0)
        self.assertEqual(result[1]["counts"], [0, 1])
        self.assertEqual(result[1]["my_vote"], 1)


class FakeRedis:
    instances = []

    def __init__(self, fail=False):
        self.values = {}
        self.ttls = {}
        self.fail = fail
        FakeRedis.instances.append(self)

    @classmethod
    def from_url(cls, url, **kwargs):
        return cls(fail="fail" in url)

    def ping(self):
        if self.fail:
            raise OSError("redis unavailable")
        return True

    def get(self, name):
        return self.values.get(name)

    def setex(self, name, ttl, payload):
        self.values[name] = payload
        self.ttls[name] = ttl

    def delete(self, name):
        return 1 if self.values.pop(name, None) is not None else 0

    def scan_iter(self, match):
        return (key for key in self.values if key.startswith(match.rstrip("*")))


class RedisSessionTests(unittest.TestCase):
    def setUp(self):
        FakeRedis.instances.clear()
        self.fake_module = types.SimpleNamespace(Redis=FakeRedis)

    def test_redis_url_selects_shared_session_backend_with_ttl(self):
        from services.api.auth.session_store import SessionStore
        with patch.dict(sys.modules, {"redis": self.fake_module}), patch.dict(
                os.environ, {"REDIS_URL": "redis://cache:6379/0"}):
            store = SessionStore("kooora:test:sessions:")
            self.assertEqual(store.backend, "redis")
            store["token"] = {"role": "admin", "expires_at": time.time() + 120}
            self.assertEqual(store["token"]["role"], "admin")
            client = FakeRedis.instances[0]
            self.assertGreater(client.ttls["kooora:test:sessions:token"], 100)
            self.assertEqual(store.backend, "redis")
            del store["token"]
            with self.assertRaises(KeyError):
                store["token"]

    def test_redis_failure_falls_back_to_memory(self):
        from services.api.auth.session_store import SessionStore
        with patch.dict(sys.modules, {"redis": self.fake_module}):
            store = SessionStore("kooora:test:sessions:", redis_url="redis://fail", default_ttl=60)
            store["token"] = {"role": "editor"}
            self.assertEqual(store.backend, "memory")
            self.assertEqual(store["token"]["role"], "editor")

    def test_required_redis_fails_closed(self):
        from services.api.auth.session_store import SessionStore
        with patch.dict(sys.modules, {"redis": self.fake_module}):
            store = SessionStore("kooora:test:sessions:", redis_url="redis://fail", require_redis=True)
            with self.assertRaises(RuntimeError):
                store["token"] = {"role": "admin"}

    def test_server_sessions_are_env_driven(self):
        source = (ROOT / "services" / "api" / "server.py").read_text(encoding="utf-8")
        self.assertIn('TOKENS=SessionStore("kooora:admin:sessions:", require_redis=REQUIRE_SHARED_SESSIONS)', source)
        self.assertIn('USER_TOKENS=SessionStore("kooora:user:sessions:", require_redis=REQUIRE_SHARED_SESSIONS)', source)
        self.assertIn("REDIS_URL", (ROOT / "services" / "api" / "auth" / "session_store.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
