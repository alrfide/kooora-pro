"""Transactional, idempotent canonical persistence (SQLite reference backend).

PostgreSQL production DDL is maintained in database/migrations. Source payloads
are retained verbatim; linking records to canonical entities is always explicit.
"""
from __future__ import annotations
import json, os, re, sqlite3, time, uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from services.api.textutil import fold_accents, fold_search, search_match

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS canonical_entity (
 id TEXT PRIMARY KEY, entity_type TEXT NOT NULL CHECK(entity_type IN ('league','team','player','fixture','event','lineup','statistics')),
 display_name TEXT NOT NULL, attributes_json TEXT NOT NULL DEFAULT '{}', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_canonical_entity_type ON canonical_entity(entity_type);
CREATE TABLE IF NOT EXISTS source_record (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, entity_type TEXT NOT NULL, external_id TEXT NOT NULL,
 canonical_entity_id TEXT, payload_json TEXT NOT NULL, payload_hash TEXT NOT NULL, first_seen_at INTEGER NOT NULL, last_seen_at INTEGER NOT NULL,
 UNIQUE(source, entity_type, external_id),
 FOREIGN KEY(canonical_entity_id) REFERENCES canonical_entity(id)
);
CREATE INDEX IF NOT EXISTS idx_source_record_canonical ON source_record(canonical_entity_id);
CREATE TABLE IF NOT EXISTS entity_link (
 id TEXT PRIMARY KEY, canonical_entity_id TEXT NOT NULL, source TEXT NOT NULL, entity_type TEXT NOT NULL,
 external_id TEXT NOT NULL, link_method TEXT NOT NULL CHECK(link_method IN ('provider_id','reviewed_manual')),
 confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1), created_at INTEGER NOT NULL,
 UNIQUE(source, entity_type, external_id),
 FOREIGN KEY(canonical_entity_id) REFERENCES canonical_entity(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS sync_run (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, entity_type TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('running','succeeded','partial','failed')),
 started_at INTEGER NOT NULL, finished_at INTEGER, fetched_count INTEGER NOT NULL DEFAULT 0,
 inserted_count INTEGER NOT NULL DEFAULT 0, updated_count INTEGER NOT NULL DEFAULT 0, error_count INTEGER NOT NULL DEFAULT 0,
 cursor TEXT, summary_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_sync_run_source_started ON sync_run(source, started_at DESC);
CREATE TABLE IF NOT EXISTS sync_error (
 id TEXT PRIMARY KEY, sync_run_id TEXT NOT NULL, source TEXT NOT NULL, external_id TEXT,
 error_code TEXT NOT NULL, message TEXT NOT NULL, payload_json TEXT, created_at INTEGER NOT NULL,
 FOREIGN KEY(sync_run_id) REFERENCES sync_run(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sync_error_run ON sync_error(sync_run_id);
CREATE TABLE IF NOT EXISTS hub_transfers (
 id TEXT PRIMARY KEY, player_id TEXT NOT NULL, from_team_id TEXT, to_team_id TEXT,
 effective_date TEXT NOT NULL, transfer_type TEXT NOT NULL, source TEXT NOT NULL,
 source_reference TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', league_id TEXT,
 created_at INTEGER NOT NULL, UNIQUE(source, source_reference),
 FOREIGN KEY(player_id) REFERENCES canonical_entity(id),
 FOREIGN KEY(from_team_id) REFERENCES canonical_entity(id),
 FOREIGN KEY(to_team_id) REFERENCES canonical_entity(id),
 FOREIGN KEY(league_id) REFERENCES canonical_entity(id)
);
CREATE INDEX IF NOT EXISTS idx_hub_transfers_player_date ON hub_transfers(player_id,effective_date);
CREATE INDEX IF NOT EXISTS idx_hub_transfers_teams ON hub_transfers(from_team_id,to_team_id);
CREATE INDEX IF NOT EXISTS idx_hub_transfers_league ON hub_transfers(league_id);
'''

class PersistenceError(RuntimeError): pass

def _qmark_to_format(statement: str) -> str:
    """Translate DB-API qmark placeholders without touching SQL literals/comments.

    The canonical repository uses positional ``?`` parameters. A plain string
    replace corrupts valid SQL containing question marks in text, identifiers,
    comments, or PostgreSQL dollar-quoted bodies.
    """
    out = []
    i = 0
    state = "normal"
    block_depth = 0
    dollar_tag = None
    while i < len(statement):
        ch = statement[i]
        nxt = statement[i + 1] if i + 1 < len(statement) else ""
        if state == "normal":
            if ch == "'":
                state = "single"
                out.append(ch); i += 1; continue
            if ch == '"':
                state = "double"
                out.append(ch); i += 1; continue
            if ch == "-" and nxt == "-":
                state = "line_comment"
                out.append("--"); i += 2; continue
            if ch == "/" and nxt == "*":
                state = "block_comment"; block_depth = 1
                out.append("/*"); i += 2; continue
            if ch == "$":
                match = re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", statement[i:])
                if match:
                    dollar_tag = match.group(0)
                    state = "dollar"
                    out.append(dollar_tag); i += len(dollar_tag); continue
            if ch == "?":
                out.append("%s")
            else:
                out.append(ch)
            i += 1
            continue
        if state == "single":
            out.append(ch); i += 1
            if ch == "'":
                if i < len(statement) and statement[i] == "'":
                    out.append("'"); i += 1
                else:
                    state = "normal"
            continue
        if state == "double":
            out.append(ch); i += 1
            if ch == '"':
                if i < len(statement) and statement[i] == '"':
                    out.append('"'); i += 1
                else:
                    state = "normal"
            continue
        if state == "line_comment":
            out.append(ch); i += 1
            if ch in "\r\n":
                state = "normal"
            continue
        if state == "block_comment":
            if ch == "/" and nxt == "*":
                block_depth += 1; out.append("/*"); i += 2; continue
            if ch == "*" and nxt == "/":
                block_depth -= 1; out.append("*/"); i += 2
                if block_depth == 0:
                    state = "normal"
                continue
            out.append(ch); i += 1; continue
        if state == "dollar":
            if statement.startswith(dollar_tag, i):
                out.append(dollar_tag); i += len(dollar_tag); state = "normal"
            else:
                out.append(ch); i += 1
            continue
    return "".join(out)


class _PostgresCompat:
    """DB-API compatibility shim for the canonical-store SQL subset."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, params=()):
        return self.connection.execute(_qmark_to_format(statement), params)

def _loads_object(raw):
    """Parse a stored JSON blob that must decode to an object.

    Audit cycle 21: one unreadable canonical row (truncated JSON, or a
    JSON value that is not an object) crashed every endpoint that scans
    the store -- top-assists, player profiles, season ratings, team of
    the week, match centre -- with a 502 and an empty body, because the
    readers called ``json.loads`` / ``.get`` unguarded. A single bad row
    must never take down a whole board: callers skip ``None`` rows.
    """
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _parsed_source_rows(rows):
    """Attach the parsed payload to source_record rows, skipping bad rows.

    Same shape as CanonicalStore.source_records returns (row fields plus
    a 'payload' dict); unreadable rows are dropped, never fatal -- the
    cycle-21 rule. Used by scouting_snapshot so the snapshot matches
    the separate reads exactly.
    """
    out = []
    for row in rows:
        payload = _loads_object(row["payload_json"])
        if payload is None:
            continue
        out.append({**dict(row), "payload": payload})
    return out


class CanonicalStore:
    _postgres_init_lock = __import__("threading").RLock()
    _postgres_initialized: set[str] = set()

    def __init__(self, path: str | Path | None = None, *, backend: str | None = None,
                 dsn: str | None = None):
        configured = (backend or os.getenv("KOOORA_CANONICAL_BACKEND", "sqlite")).strip().lower()
        self.backend = "postgres" if configured in {"postgres", "postgresql", "pg"} else configured
        if self.backend not in {"sqlite", "postgres"}:
            raise PersistenceError("canonical backend must be sqlite or postgres")
        self.dsn = dsn or os.getenv("CANONICAL_DATABASE_URL") or os.getenv("POSTGRES_URL", "")
        if self.backend == "postgres" and not self.dsn:
            raise PersistenceError("PostgreSQL backend requires CANONICAL_DATABASE_URL or POSTGRES_URL")
        self.path = Path(path or os.getenv("CANONICAL_DATABASE_PATH", "database/canonical.db")) if self.backend == "sqlite" else None
        if self.backend == "sqlite":
            self.path.parent.mkdir(parents=True,exist_ok=True)
            # Upgrade the previous transfer-table shape before creating its league index.
            # Close explicitly: sqlite3's context manager commits but does not
            # close, which keeps a file handle open on Windows and breaks
            # subsequent test cleanup / redeploys.
            existing = sqlite3.connect(self.path)
            try:
                with existing:
                    found=existing.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hub_transfers'").fetchone()
                    if found:
                        columns={row[1] for row in existing.execute('PRAGMA table_info(hub_transfers)')}
                        if 'league_id' not in columns:
                            existing.execute('ALTER TABLE hub_transfers ADD COLUMN league_id TEXT')
            finally:
                existing.close()
            with self._connect() as db: db.executescript(SCHEMA)
        else:
            self._initialize_postgres()

    def _initialize_postgres(self):
        key = self.dsn
        with self._postgres_init_lock:
            if key in self._postgres_initialized:
                return
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise PersistenceError("PostgreSQL backend requires psycopg; install requirements-postgres.txt") from exc
            # Serialize concurrent app starts and record the canonical schema version.
            # psycopg's connection context commits the whole DDL batch atomically.
            with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
                conn.execute("SET statement_timeout = '600s'")
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",
                             ("kooora:canonical-schema",))
                conn.execute("""CREATE TABLE IF NOT EXISTS kooora_schema_migrations (
                    component TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY(component, version)
                )""")
                for statement in SCHEMA.split(";"):
                    statement = statement.strip()
                    if not statement or statement.upper().startswith("PRAGMA"):
                        continue
                    if statement.startswith("CREATE INDEX IF NOT EXISTS idx_hub_transfers_league"):
                        conn.execute("ALTER TABLE hub_transfers ADD COLUMN IF NOT EXISTS league_id TEXT")
                    conn.execute(statement)
                conn.execute("""INSERT INTO kooora_schema_migrations(component, version)
                    VALUES (%s, %s) ON CONFLICT(component, version) DO NOTHING""",
                    ("canonical_store", 1))
            self._postgres_initialized.add(key)

    @contextmanager
    def _connect(self):
        """Yield a connection and always commit/rollback and close it."""
        if self.backend == "postgres":
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise PersistenceError("PostgreSQL backend requires psycopg; install requirements-postgres.txt") from exc
            conn = psycopg.connect(self.dsn, row_factory=dict_row)
            conn.execute("SET statement_timeout = '600s'")
            db = _PostgresCompat(conn)
            try:
                yield db
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            return
        db=sqlite3.connect(self.path, timeout=15)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA journal_mode=WAL')
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',',':'))

    def create_entity(self, entity_type: str, display_name: str, attributes: dict | None=None, entity_id: str | None=None) -> str:
        if entity_type not in {'league','team','player','fixture','event','lineup','statistics'}: raise PersistenceError('unsupported entity type')
        if not display_name or not display_name.strip(): raise PersistenceError('display_name is required')
        now=int(time.time()); entity_id=entity_id or str(uuid.uuid4())
        with self._connect() as db:
            db.execute('INSERT INTO canonical_entity VALUES(?,?,?,?,?,?)',(entity_id,entity_type,display_name.strip(),self._json(attributes or {}),now,now))
        return entity_id

    def ensure_entity(self, entity_type: str, display_name: str, attributes: dict | None=None, entity_id: str | None=None) -> str:
        """Create a stable source-scoped entity if absent; never cross-link sources."""
        return self.ensure_entities([(entity_type, display_name, attributes, entity_id)])[0]

    def ensure_entities(self, items) -> list[str]:
        """Upsert several stable entities in ONE connection.

        Audit cycle 247: _ensure_league_entities seeded the 21 leagues
        by calling ensure_entity per league -- one fresh Supabase
        pooler connection (~3s of TCP+TLS+SCRAM) each -- so
        /api/hub/leagues?limit=100 answered in ~60s for 21 rows (the
        live smoke's 60s curl timeout tripped on it). Same validation,
        same type-conflict guard and same upsert per row as
        ensure_entity; only the connection count changes. A type
        conflict anywhere rolls the whole batch back (one transaction).
        """
        rows = [(t, n, a, i) for (t, n, a, i) in items]
        for entity_type, display_name, attributes, entity_id in rows:
            if entity_type not in {'league','team','player','fixture','event','lineup','statistics'}:
                raise PersistenceError('unsupported entity type')
            if not entity_id or not display_name or not display_name.strip():
                raise PersistenceError('entity_id and display_name are required')
        if not rows:
            return []
        now = int(time.time())
        with self._connect() as db:
            for entity_type, display_name, attributes, entity_id in rows:
                row = db.execute('SELECT entity_type FROM canonical_entity WHERE id=?', (entity_id,)).fetchone()
                if row and row['entity_type'] != entity_type:
                    raise PersistenceError('stable entity id already exists with another type')
                db.execute("""INSERT INTO canonical_entity VALUES(?,?,?,?,?,?)
                  ON CONFLICT(id) DO UPDATE SET display_name=excluded.display_name,
                  attributes_json=excluded.attributes_json,updated_at=excluded.updated_at""",
                  (entity_id, entity_type, display_name.strip(), self._json(attributes or {}), now, now))
        return [entity_id for (_, _, _, entity_id) in rows]

    @staticmethod
    def payload_hash(payload: dict) -> str:
        import hashlib
        return hashlib.sha256(CanonicalStore._json(payload).encode()).hexdigest()

    def get_source_record(self, source: str, entity_type: str, external_id: str) -> dict | None:
        with self._connect() as db:
            row=db.execute('SELECT * FROM source_record WHERE source=? AND entity_type=? AND external_id=?',
                           (source,entity_type,str(external_id))).fetchone()
            return dict(row) if row else None

    def record_source(self, source: str, entity_type: str, external_id: str, payload: dict, canonical_entity_id: str | None=None) -> str:
        if not all((source,entity_type,external_id)): raise PersistenceError('source, entity_type and external_id are required')
        if not isinstance(payload,dict): raise PersistenceError('payload must be an object')
        raw=self._json(payload); import hashlib
        digest=hashlib.sha256(raw.encode()).hexdigest(); now=int(time.time())
        rid=f'{source}:{entity_type}:{external_id}'
        with self._connect() as db:
            if canonical_entity_id and not db.execute('SELECT 1 FROM canonical_entity WHERE id=? AND entity_type=?',(canonical_entity_id,entity_type)).fetchone():
                raise PersistenceError('canonical entity does not exist or has a different type')
            db.execute('''INSERT INTO source_record(id,source,entity_type,external_id,canonical_entity_id,payload_json,payload_hash,first_seen_at,last_seen_at)
              VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(source,entity_type,external_id) DO UPDATE SET
              canonical_entity_id=COALESCE(source_record.canonical_entity_id,excluded.canonical_entity_id),
              payload_json=excluded.payload_json,payload_hash=excluded.payload_hash,last_seen_at=excluded.last_seen_at''',
              (rid,source,entity_type,external_id,canonical_entity_id,raw,digest,now,now))
        return rid

    def link_source(self, canonical_entity_id: str, source: str, entity_type: str, external_id: str,
                    method: str='reviewed_manual', confidence: float=1.0) -> str:
        if method not in {'provider_id','reviewed_manual'}: raise PersistenceError('link method must be provider_id or reviewed_manual')
        if not 0 <= confidence <= 1: raise PersistenceError('confidence must be between 0 and 1')
        now=int(time.time()); link_id=str(uuid.uuid4())
        with self._connect() as db:
            entity=db.execute('SELECT entity_type FROM canonical_entity WHERE id=?',(canonical_entity_id,)).fetchone()
            if not entity or entity['entity_type'] != entity_type: raise PersistenceError('canonical entity missing or type mismatch')
            existing=db.execute('SELECT canonical_entity_id FROM entity_link WHERE source=? AND entity_type=? AND external_id=?',(source,entity_type,external_id)).fetchone()
            if existing and existing['canonical_entity_id'] != canonical_entity_id:
                raise PersistenceError('source identity is already linked to another canonical entity')
            db.execute('''INSERT INTO entity_link VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(source,entity_type,external_id) DO UPDATE SET
              link_method=excluded.link_method,confidence=excluded.confidence''',
              (link_id,canonical_entity_id,source,entity_type,external_id,method,confidence,now))
            db.execute('UPDATE source_record SET canonical_entity_id=? WHERE source=? AND entity_type=? AND external_id=?',(canonical_entity_id,source,entity_type,external_id))
        return link_id

    def start_sync(self, source: str, entity_type: str, cursor: str | None=None) -> str:
        run_id=str(uuid.uuid4())
        with self._connect() as db: db.execute('INSERT INTO sync_run(id,source,entity_type,status,started_at,cursor) VALUES(?,?,? ,\'running\',?,?)',(run_id,source,entity_type,int(time.time()),cursor))
        return run_id

    def add_sync_error(self, run_id: str, source: str, message: str, external_id: str | None=None,
                       error_code: str='record_error', payload: dict | None=None) -> str:
        error_id=str(uuid.uuid4())
        with self._connect() as db:
            if not db.execute('SELECT 1 FROM sync_run WHERE id=? AND status=\'running\'',(run_id,)).fetchone(): raise PersistenceError('sync run is not active')
            db.execute('INSERT INTO sync_error VALUES(?,?,?,?,?,?,?,?)',(error_id,run_id,source,external_id,error_code,message,self._json(payload) if payload is not None else None,int(time.time())))
            db.execute('UPDATE sync_run SET error_count=error_count+1 WHERE id=?',(run_id,))
        return error_id

    def finish_sync(self, run_id: str, status: str, fetched: int=0, inserted: int=0, updated: int=0,
                    cursor: str | None=None, summary: dict | None=None) -> None:
        if status not in {'succeeded','partial','failed'}: raise PersistenceError('invalid terminal sync status')
        with self._connect() as db:
            cur=db.execute('''UPDATE sync_run SET status=?,finished_at=?,fetched_count=?,inserted_count=?,updated_count=?,cursor=?,summary_json=?
              WHERE id=? AND status='running' ''',(status,int(time.time()),fetched,inserted,updated,cursor,self._json(summary or {}),run_id))
            if cur.rowcount != 1: raise PersistenceError('sync run not found or already finished')

    def get_sync_run(self, run_id: str) -> dict | None:
        with self._connect() as db:
            row=db.execute('SELECT * FROM sync_run WHERE id=?',(run_id,)).fetchone()
            if not row:return None
            result=dict(row); result['summary']=json.loads(result.pop('summary_json')); return result

    def recent_sync_runs(self, limit: int=20) -> list[dict]:
        limit=max(1,min(int(limit),100))
        with self._connect() as db:
            rows=db.execute('SELECT * FROM sync_run ORDER BY started_at DESC LIMIT ?',(limit,)).fetchall()
            out=[]
            for row in rows:
                item=dict(row); item['summary']=json.loads(item.pop('summary_json')); out.append(item)
            return out


    def pending_source_records(self, source: str | None=None, entity_type: str | None=None, limit: int=100) -> list[dict]:
        """List source records that have not received an explicit identity review link."""
        limit=max(1,min(int(limit),200))
        clauses=[]; params=[]
        if source:
            clauses.append('sr.source=?'); params.append(source)
        if entity_type:
            clauses.append('sr.entity_type=?'); params.append(entity_type)
        where=('WHERE '+' AND '.join(clauses)+' AND el.id IS NULL') if clauses else 'WHERE el.id IS NULL'
        sql=("SELECT sr.source,sr.entity_type,sr.external_id,sr.canonical_entity_id,"
             "sr.payload_json,sr.last_seen_at,e.display_name AS source_entity_name "
             "FROM source_record sr LEFT JOIN entity_link el ON el.source=sr.source "
             "AND el.entity_type=sr.entity_type AND el.external_id=sr.external_id "
             "LEFT JOIN canonical_entity e ON e.id=sr.canonical_entity_id "+where+
             " ORDER BY sr.last_seen_at DESC LIMIT ?")
        params.append(limit)
        with self._connect() as db:
            rows=db.execute(sql,params).fetchall()
            out=[]
            for row in rows:
                payload=_loads_object(row['payload_json'])
                if payload is None:
                    continue
                out.append({**dict(row), 'payload':payload})
            return out

    def list_entities(self, entity_type: str, limit: int=200) -> list[dict]:
        if entity_type not in {'league','team','player','fixture','event','lineup','statistics'}:
            raise PersistenceError('unsupported entity type')
        limit=max(1,min(int(limit),500))
        with self._connect() as db:
            rows=db.execute('SELECT id,entity_type,display_name,attributes_json,updated_at FROM canonical_entity WHERE entity_type=? ORDER BY display_name LIMIT ?', (entity_type,limit)).fetchall()
            return [{**dict(row),'attributes':_loads_object(row['attributes_json']) or {}} for row in rows]

    def list_all_entities(self, entity_type: str) -> list[dict]:
        """Return EVERY entity of a type in a single connection.

        Audit cycle 245 (2026-12-06): the team hub paged the whole
        player catalogue through ``search_entities`` (100 rows/page)
        to work around its per-page clamp. On SQLite that was 31
        cheap local opens; on Supabase every page is a fresh
        psycopg connection to the Tokyo pooler from Frankfurt
        (~3s of TCP+TLS+SCRAM each), so one Arsenal hub cost
        ~104s — 31 pages plus a handful of other opens. One
        unpaged SELECT in one connection returns the same rows;
        callers filter in Python, exactly as the paging loop did.
        No LIMIT: the catalogue is ~3k rows and the query is a
        single indexed scan (``canonical_entity`` by entity_type).
        """
        if entity_type not in {'league','team','player','fixture','event','lineup','statistics'}:
            raise PersistenceError('unsupported entity type')
        with self._connect() as db:
            rows=db.execute('SELECT id,entity_type,display_name,attributes_json,updated_at FROM canonical_entity WHERE entity_type=? ORDER BY display_name', (entity_type,)).fetchall()
            return [{**dict(row),'attributes':_loads_object(row['attributes_json']) or {}} for row in rows]

    def get_entity(self, entity_type: str, entity_id: str) -> dict | None:
        """Return a canonical entity and non-sensitive source provenance."""
        if entity_type not in {'league','team','player'}:
            raise PersistenceError('unsupported public entity type')
        with self._connect() as db:
            row=db.execute("""SELECT id,entity_type,display_name,attributes_json,updated_at
                FROM canonical_entity WHERE entity_type=? AND id=?""",(entity_type,entity_id)).fetchone()
            if not row:
                return None
            sources=db.execute("""SELECT source,external_id,last_seen_at
                FROM source_record WHERE canonical_entity_id=? AND entity_type=?
                ORDER BY source,external_id""",(entity_id,entity_type)).fetchall()
            result=dict(row)
            result['attributes']=_loads_object(result.pop('attributes_json')) or {}
            result['sources']=[dict(item) for item in sources]
            return result

    def search_entities(self, entity_type: str, query: str='', limit: int=50, offset: int=0) -> tuple[list[dict],int]:
        """Search canonical public catalogue without exposing raw provider payloads."""
        if entity_type not in {'league','team','player'}:
            raise PersistenceError('unsupported public entity type')
        limit=max(1,min(int(limit),100)); offset=max(0,int(offset))
        with self._connect() as db:
            operator = "ILIKE" if self.backend == "postgres" else "LIKE"

            def _sql_page(term):
                needle=f'%{term}%'
                total=db.execute(f'SELECT COUNT(*) AS count FROM canonical_entity WHERE entity_type=? AND display_name {operator} ?',(entity_type,needle)).fetchone()['count']
                rows=db.execute(f"""SELECT id,entity_type,display_name,attributes_json,updated_at
                    FROM canonical_entity WHERE entity_type=? AND display_name {operator} ?
                    ORDER BY display_name LIMIT ? OFFSET ?""",(entity_type,needle,limit,offset)).fetchall()
                return rows,total

            rows,total=_sql_page(query.strip())
            if total == 0:
                # Hyphen/underscore variant (audit defect 2026-12-11):
                # 'real-madrid' must find 'Real Madrid' in SQL before
                # any full scan is considered.
                variant=re.sub(r'[-_]+',' ',query.strip())
                variant=' '.join(variant.split())
                if variant and variant != query.strip():
                    rows,total=_sql_page(variant)
            if total == 0:
                # Accent-insensitive fallback (daily audit cycle 81): SQL
                # LIKE/ILIKE cannot fold accents portably, so when the
                # exact match finds nothing, scan the entity list in
                # Python with folded comparison. 'Mbappe' finds
                # 'Mbappé'; 'Atletico' finds 'Atlético-MG'; 'debruyne'
                # finds 'De Bruyne' (search_match, 2026-12-11). Runs
                # only on zero exact hits, so exact-match behaviour is
                # unchanged. Egress guard: the scan reads id+name
                # only; full rows are fetched for the matched page.
                if fold_search(query.strip()):
                    index=db.execute("""SELECT id,display_name
                        FROM canonical_entity WHERE entity_type=? ORDER BY display_name""",(entity_type,)).fetchall()
                    matched=[row for row in index if search_match(row['display_name'],query.strip())]
                    total=len(matched)
                    page=matched[offset:offset+limit]
                    rows=[]
                    if page:
                        marks=','.join('?' for _ in page)
                        full=db.execute(f"""SELECT id,entity_type,display_name,attributes_json,updated_at
                            FROM canonical_entity WHERE id IN ({marks})""",
                            tuple(row['id'] for row in page)).fetchall()
                        by_id={row['id']:row for row in full}
                        rows=[by_id[row['id']] for row in page if row['id'] in by_id]
            return ([{**dict(row),'attributes':_loads_object(row['attributes_json']) or {}} for row in rows],total)

    def list_match_details(self, fixture_id: str, limit: int=300) -> list[dict]:
        """Return stored event/lineup/statistics payloads for one source fixture ID.

        Egress guard (2026-12-11, Supabase quota): this used to pull
        the ``limit*5`` most recent payload rows (5,000 at the match
        centre's limit) across the wire and filter by fixture in
        Python -- megabytes of payload_json per centre request, and
        details older than that window silently vanished. The LIKE
        prefilter (pattern as a bound parameter, wildcards escaped)
        returns only payloads mentioning this fixture; the exact
        Python check below is unchanged, so results are identical
        or better (no recency window)."""
        limit=max(1,min(int(limit),1000))
        needle='%' + str(fixture_id).replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%'
        with self._connect() as db:
            rows=db.execute("SELECT source,entity_type,external_id,payload_json,last_seen_at "
                "FROM source_record WHERE entity_type IN ('event','lineup','statistics') "
                "AND payload_json LIKE ? ESCAPE '\\' "
                "ORDER BY last_seen_at DESC LIMIT ?",(needle,limit*5)).fetchall()
        items=[]
        for row in rows:
            payload=_loads_object(row['payload_json'])
            if payload is None:
                continue
            if str(payload.get('fixture_id','')) == str(fixture_id):
                items.append({'source':row['source'],'entity_type':row['entity_type'],
                    'external_id':row['external_id'],'last_seen_at':row['last_seen_at'],'payload':payload})
                if len(items)>=limit: break
        return items

    def counts(self) -> dict[str,int]:
        with self._connect() as db:
            return {table:db.execute(f'SELECT COUNT(*) AS count FROM {table}').fetchone()['count'] for table in ('canonical_entity','source_record','entity_link','sync_run','sync_error')}
    def statistics_source_records(self, mention: str | None=None) -> list[dict]:
        """Return statistics source records in stable order for player analytics.

        Egress guard (2026-12-11): with ``mention`` set, only payloads
        containing that string cross the wire (bound-parameter LIKE,
        wildcards escaped); callers keep their exact Python filter,
        so results are unchanged. Without it the whole table is
        returned, as before, for bulk aggregation."""
        with self._connect() as db:
            if mention:
                needle='%' + str(mention).replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%'
                rows=db.execute("SELECT source,external_id,payload_json FROM source_record "
                    "WHERE entity_type='statistics' AND payload_json LIKE ? ESCAPE '\\' "
                    "ORDER BY last_seen_at",(needle,)).fetchall()
            else:
                rows=db.execute("SELECT source,external_id,payload_json FROM source_record WHERE entity_type='statistics' ORDER BY last_seen_at").fetchall()
            return [dict(row) for row in rows]

    def source_records_fingerprint(self, source: str, entity_types) -> tuple[int, int]:
        """(count, max last_seen_at) of one source's records of given types.

        Audit cycle 130: the search fallback caches the derived-player
        list; this fingerprint keys that cache, so any new or refreshed
        lineup/event record invalidates it -- in this process and in any
        other process writing the same store (sync workers run as
        separate processes). ``record_source`` always bumps last_seen_at
        on upsert, so the max catches payload updates too, not just
        inserts. Served by the UNIQUE (source, entity_type, external_id)
        index, so the aggregate is cheap.
        """
        types = tuple(entity_types)
        marks = ",".join("?" for _ in types)
        with self._connect() as db:
            row = db.execute(
                "SELECT COUNT(*) AS n, COALESCE(MAX(last_seen_at),0) AS latest "
                f"FROM source_record WHERE source=? AND entity_type IN ({marks})",
                (source, *types)).fetchone()
        return (int(row["n"]), int(row["latest"]))

    def catalogue_fingerprint(self) -> tuple[int, int, int, int]:
        """Cheap change detector for catalogue-wide derived views.

        (entity count, max entity updated_at, source-record count,
        max last_seen_at) in one aggregate query -- a few dozen
        bytes across the wire, versus the megabytes a full snapshot
        costs. Any catalogue or source-record write moves it."""
        with self._connect() as db:
            row = db.execute(
                "SELECT (SELECT COUNT(*) FROM canonical_entity) AS entities,"
                " (SELECT COALESCE(MAX(updated_at),0) FROM canonical_entity) AS entity_latest,"
                " (SELECT COUNT(*) FROM source_record) AS records,"
                " (SELECT COALESCE(MAX(last_seen_at),0) FROM source_record) AS record_latest"
            ).fetchone()
        return (int(row["entities"]), int(row["entity_latest"]),
                int(row["records"]), int(row["record_latest"]))

    def source_records(self, source: str, entity_type: str, limit: int = 20000) -> list[dict]:
        """Return parsed payloads of one source + entity type (Phase 2:
        player-data aggregation reads espn event/lineup records)."""
        limit=max(1,min(int(limit),50000))
        with self._connect() as db:
            rows=db.execute("SELECT external_id,payload_json,last_seen_at FROM source_record "
                "WHERE source=? AND entity_type=? ORDER BY last_seen_at LIMIT ?",
                (source,entity_type,limit)).fetchall()
            out=[]
            for row in rows:
                payload=_loads_object(row['payload_json'])
                if payload is None:
                    continue
                out.append({**dict(row), 'payload': payload})
            return out

    def search_transfer_player_ids(self, team_id=None, league_id=None) -> set[str]:
        clauses=[]; params=[]
        if team_id:
            clauses.append("(from_team_id=? OR to_team_id=?)"); params.extend([str(team_id),str(team_id)])
        if league_id:
            clauses.append("league_id=?"); params.append(str(league_id))
        if not clauses: return set()
        with self._connect() as db:
            rows=db.execute("SELECT DISTINCT player_id FROM hub_transfers WHERE "+" AND ".join(clauses),params).fetchall()
            return {row['player_id'] for row in rows}

    def upsert_transfer(self, record: dict) -> str:
        source=str(record['source']); reference=str(record['source_reference'])
        transfer_id='transfer:'+str(uuid.uuid5(uuid.NAMESPACE_URL,source+':'+reference))
        values=(transfer_id,str(record['player_id']),record.get('from_team_id'),record.get('to_team_id'),
            record['effective_date'],record['transfer_type'],source,reference,
            str(record.get('notes') or '')[:1000],record.get('league_id'),int(record['created_at']))
        with self._connect() as db:
            db.execute("""INSERT INTO hub_transfers
              (id,player_id,from_team_id,to_team_id,effective_date,transfer_type,source,source_reference,notes,league_id,created_at)
              VALUES(?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(source,source_reference) DO UPDATE SET player_id=excluded.player_id,
              from_team_id=excluded.from_team_id,to_team_id=excluded.to_team_id,
              effective_date=excluded.effective_date,transfer_type=excluded.transfer_type,
              notes=excluded.notes,league_id=excluded.league_id""",values)
        return transfer_id

    def list_transfers(self, player_id=None, limit=50, team_id=None, league_id=None, transfer_type=None) -> list[dict]:
        clauses=[]; params=[]
        if player_id: clauses.append('t.player_id=?'); params.append(str(player_id))
        if team_id:
            clauses.append('(t.from_team_id=? OR t.to_team_id=?)'); params.extend([str(team_id),str(team_id)])
        if league_id: clauses.append('t.league_id=?'); params.append(str(league_id))
        if transfer_type: clauses.append('t.transfer_type=?'); params.append(transfer_type)
        where=(' WHERE '+' AND '.join(clauses)) if clauses else ''
        params.append(max(1,min(int(limit),100)))
        query="""SELECT t.*,p.display_name AS player_name,ft.display_name AS from_team,
          tt.display_name AS to_team,lg.display_name AS league_name FROM hub_transfers t
          JOIN canonical_entity p ON p.id=t.player_id
          LEFT JOIN canonical_entity ft ON ft.id=t.from_team_id
          LEFT JOIN canonical_entity tt ON tt.id=t.to_team_id
          LEFT JOIN canonical_entity lg ON lg.id=t.league_id"""+where+" ORDER BY t.effective_date DESC,t.created_at DESC LIMIT ?"
        with self._connect() as db:
            return [dict(row) for row in db.execute(query,params).fetchall()]

    def transfer_stats(self, team_id: str) -> dict:
        with self._connect() as db:
            row=db.execute("""SELECT
              SUM(CASE WHEN to_team_id=? THEN 1 ELSE 0 END) AS incoming,
              SUM(CASE WHEN from_team_id=? THEN 1 ELSE 0 END) AS outgoing,
              SUM(CASE WHEN to_team_id=? AND transfer_type='loan' THEN 1 ELSE 0 END) AS loans_in,
              SUM(CASE WHEN from_team_id=? AND transfer_type='loan' THEN 1 ELSE 0 END) AS loans_out,
              SUM(CASE WHEN to_team_id=? AND transfer_type='permanent' THEN 1 ELSE 0 END) AS permanent_in,
              SUM(CASE WHEN from_team_id=? AND transfer_type='permanent' THEN 1 ELSE 0 END) AS permanent_out
              FROM hub_transfers WHERE from_team_id=? OR to_team_id=?""",
              (team_id,team_id,team_id,team_id,team_id,team_id,team_id,team_id)).fetchone()
            return {key:int(row[key] or 0) for key in ('incoming','outgoing','loans_in','loans_out','permanent_in','permanent_out')}

    def scouting_catalogue(self) -> tuple[list[dict], list[dict]]:
        """Return player catalogue and statistics payloads for scouting reports."""
        with self._connect() as db:
            players=db.execute("SELECT id,display_name,attributes_json FROM canonical_entity WHERE entity_type='player' ORDER BY display_name LIMIT 10000").fetchall()
            records=db.execute("SELECT source,external_id,payload_json FROM source_record WHERE entity_type='statistics'").fetchall()
        return ([dict(row) for row in players], [dict(row) for row in records])

    def scouting_snapshot(self) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
        """One-connection read of everything ScoutingEngine.profiles() needs.

        Audit cycle 247: profiles() opened three fresh connections
        (scouting_catalogue + lineup + event source_records); each
        fresh psycopg connection to the Supabase pooler costs ~3s of
        TCP+TLS+SCRAM, so a cold /api/scouting/players call paid ~9s
        of connection setup alone (measured 12.4-14.4s cold, five
        cycles). Same rows, same order, same limits as the three
        separate reads -- only the connection count changes.
        """
        with self._connect() as db:
            players=db.execute("SELECT id,display_name,attributes_json FROM canonical_entity WHERE entity_type='player' ORDER BY display_name LIMIT 10000").fetchall()
            statistics=db.execute("SELECT source,external_id,payload_json FROM source_record WHERE entity_type='statistics'").fetchall()
            lineups=db.execute("SELECT external_id,payload_json,last_seen_at FROM source_record WHERE source=? AND entity_type=? ORDER BY last_seen_at LIMIT ?",
                ("espn","lineup",20000)).fetchall()
            events=db.execute("SELECT external_id,payload_json,last_seen_at FROM source_record WHERE source=? AND entity_type=? ORDER BY last_seen_at LIMIT ?",
                ("espn","event",20000)).fetchall()
        return ([dict(row) for row in players],
                [dict(row) for row in statistics],
                _parsed_source_rows(lineups),
                _parsed_source_rows(events))

    def team_hub_snapshot(self) -> tuple[list[dict], list[dict], list[dict]]:
        """One-connection read of everything build_team_hub needs.

        Audit cycle 248: build_team_hub opened a fresh connection for
        every canonical read -- source_records('espn','lineup') for the
        lineup squad, list_all_entities('player') for the roster, and
        get_entity('team', ...) per variant for metadata -- on top of
        three primary-store opens, so one Arsenal hub paid ~6 fresh
        psycopg connections to the Supabase pooler (~3s of TCP+TLS+
        SCRAM each) and answered in ~21s (measured 20.6s live,
        2026-12-06). Same rows, same order, same limits as the three
        separate reads -- only the connection count changes. The team
        rows carry the same 'sources' provenance get_entity returns
        (grouped from source_record in the same connection).
        """
        with self._connect() as db:
            players = db.execute(
                "SELECT id,entity_type,display_name,attributes_json,updated_at "
                "FROM canonical_entity WHERE entity_type=? ORDER BY display_name",
                ("player",)).fetchall()
            teams = db.execute(
                "SELECT id,entity_type,display_name,attributes_json,updated_at "
                "FROM canonical_entity WHERE entity_type=? ORDER BY display_name",
                ("team",)).fetchall()
            team_ids = [row["id"] for row in teams]
            sources = []
            if team_ids:
                marks = ",".join("?" for _ in team_ids)
                sources = db.execute(
                    "SELECT source,external_id,last_seen_at,canonical_entity_id "
                    "FROM source_record WHERE canonical_entity_id IN (" + marks + ") "
                    "AND entity_type=? ORDER BY source,external_id",
                    (*team_ids, "team")).fetchall()
            lineups = db.execute(
                "SELECT external_id,payload_json,last_seen_at FROM source_record "
                "WHERE source=? AND entity_type=? ORDER BY last_seen_at LIMIT ?",
                ("espn", "lineup", 20000)).fetchall()
        by_team: dict[str, list[dict]] = {}
        for row in sources:
            by_team.setdefault(row["canonical_entity_id"], []).append(
                {"source": row["source"], "external_id": row["external_id"],
                 "last_seen_at": row["last_seen_at"]})
        return (
            [{**dict(row), "attributes": _loads_object(row["attributes_json"]) or {}}
             for row in players],
            [{**dict(row), "attributes": _loads_object(row["attributes_json"]) or {},
              "sources": by_team.get(row["id"], [])} for row in teams],
            _parsed_source_rows(lineups),
        )
