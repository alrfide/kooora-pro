"""PostgreSQL sessions must raise statement_timeout (Supabase migration).

Regression (2026-12-06): after the primary/canonical stores moved to
Supabase, every GitHub Actions sync (runs 47594539437, 47594541410,
47594553058) died in server.init_db() with
``psycopg.errors.QueryCanceled: canceling statement due to statement
timeout``. Supabase's pooler caps sessions at ~60s; init_db's schema DDL
waits behind writer locks (the site container and sibling syncs write
continuously) and was canceled mid-script. Neon never imposed the cap,
so the same code had run green for weeks. The fix sets
``statement_timeout = '600s'`` on every PostgreSQL session the primary
store and the canonical store open. These tests pin that behaviour with
a fake psycopg — no live database needed.
"""
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SET_STMT = "SET statement_timeout = '600s'"


class _FakeCursor:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, statement, params=()):
        self._conn.statements.append(str(statement))
        return self

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return []

    def close(self):
        pass


class _FakeConn:
    def __init__(self, dsn):
        self.dsn = dsn
        self.statements = []

    def execute(self, statement, params=()):
        self.statements.append(str(statement))
        return _FakeCursor(self)

    def cursor(self):
        return _FakeCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakePsycopg:
    """Module stand-in recording every connection it hands out."""

    def __init__(self):
        self.connections = []

    def connect(self, dsn, **kwargs):
        conn = _FakeConn(dsn)
        self.connections.append(conn)
        return conn


class StatementTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.fake = _FakePsycopg()
        fake_module = types.ModuleType("psycopg")
        fake_module.connect = self.fake.connect
        rows_module = types.ModuleType("psycopg.rows")
        rows_module.dict_row = object()
        fake_module.rows = rows_module
        self._saved = {name: sys.modules.get(name)
                       for name in ("psycopg", "psycopg.rows")}
        sys.modules["psycopg"] = fake_module
        sys.modules["psycopg.rows"] = rows_module

    def tearDown(self):
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def test_primary_store_session_sets_statement_timeout_first(self):
        from services.api.db import PrimaryStore
        store = PrimaryStore(backend="postgres",
                             dsn="postgresql://fake/primary-timeout")
        with store.connect():
            pass
        self.assertEqual(len(self.fake.connections), 1)
        statements = self.fake.connections[0].statements
        self.assertTrue(statements, "no statements recorded on connect")
        self.assertEqual(statements[0], SET_STMT)

    def test_canonical_init_sets_timeout_before_advisory_lock(self):
        from services.api.persistence.store import CanonicalStore
        CanonicalStore(backend="postgres",
                       dsn="postgresql://fake/canonical-init-timeout")
        init_conn = self.fake.connections[0]
        self.assertEqual(init_conn.statements[0], SET_STMT)
        self.assertIn("pg_advisory_xact_lock", init_conn.statements[1])

    def test_canonical_session_sets_statement_timeout_first(self):
        from services.api.persistence.store import CanonicalStore
        store = CanonicalStore(backend="postgres",
                               dsn="postgresql://fake/canonical-conn-timeout")
        before = len(self.fake.connections)
        with store._connect():
            pass
        self.assertEqual(len(self.fake.connections), before + 1)
        statements = self.fake.connections[-1].statements
        self.assertTrue(statements, "no statements recorded on _connect")
        self.assertEqual(statements[0], SET_STMT)


if __name__ == "__main__":
    unittest.main()
