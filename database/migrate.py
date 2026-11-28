#!/usr/bin/env python3
"""Numbered PostgreSQL migration runner for KOOORA PRO.

Migrations live in ``database/migrations`` as ``NNN_name.up.sql`` /
``NNN_name.down.sql`` pairs. Every applied version is recorded in
``kooora_schema_migrations`` under component ``schema``. Each migration runs in
a single transaction; a downgrade rolls back the target version and every
higher applied version, in reverse order.

Usage (from repository root)::

    python database/migrate.py status
    python database/migrate.py up
    python database/migrate.py up 3
    python database/migrate.py down 1

Connection string comes from ``PRIMARY_DATABASE_URL`` or ``POSTGRES_URL``
(or ``--dsn``). Requires psycopg 3: ``pip install -r requirements-postgres.txt``.
The legacy ``002_fan_accounts_legacy.sql`` file has no up/down pair and is
deliberately ignored.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / 'migrations'
UP_PATTERN = re.compile(r'^(\d{3})_([a-z0-9_]+)\.up\.sql$')
TX_CONTROL = re.compile(r'^\s*(BEGIN|COMMIT|ROLLBACK)\s*;?\s*$', re.IGNORECASE)
COMPONENT = 'schema'


class MigrationError(RuntimeError):
    pass


def discover(directory: Path = MIGRATIONS_DIR) -> list[dict]:
    """Return validated, ordered migration pairs; fail if a down is missing."""
    found = []
    for up in sorted(directory.glob('*.up.sql')):
        match = UP_PATTERN.match(up.name)
        if not match:
            continue
        down = up.with_name(up.name.replace('.up.sql', '.down.sql'))
        if not down.is_file():
            raise MigrationError(f'missing down migration for {up.name}')
        found.append({'version': int(match.group(1)), 'name': match.group(2),
                      'up': up, 'down': down})
    versions = [item['version'] for item in found]
    if len(versions) != len(set(versions)):
        raise MigrationError('duplicate migration version numbers')
    return found


def migration_sql(path: Path) -> str:
    """Read a migration, dropping explicit transaction control statements."""
    text = path.read_text(encoding='utf-8')
    return '\n'.join(line for line in text.splitlines() if not TX_CONTROL.match(line))


def connection_dsn(explicit: str | None = None) -> str:
    return (explicit or os.getenv('PRIMARY_DATABASE_URL') or os.getenv('POSTGRES_URL') or '').strip()


def connect(dsn: str):
    if not dsn:
        raise MigrationError('set PRIMARY_DATABASE_URL or POSTGRES_URL (or pass --dsn)')
    try:
        import psycopg
    except ImportError as exc:
        raise MigrationError('psycopg 3 is required: pip install -r requirements-postgres.txt') from exc
    return psycopg.connect(dsn)


def applied_versions(conn) -> set[int]:
    conn.execute('''CREATE TABLE IF NOT EXISTS kooora_schema_migrations (
        component TEXT NOT NULL,
        version INTEGER NOT NULL,
        applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (component, version)
    )''')
    rows = conn.execute('SELECT version FROM kooora_schema_migrations WHERE component=%s ORDER BY version',
                        (COMPONENT,)).fetchall()
    return {int(row[0]) for row in rows}


def apply_one(conn, item: dict, direction: str) -> None:
    path = item[direction]
    conn.execute(migration_sql(path))
    if direction == 'up':
        conn.execute('''INSERT INTO kooora_schema_migrations(component, version)
                        VALUES (%s, %s) ON CONFLICT (component, version) DO NOTHING''',
                     (COMPONENT, item['version']))
    else:
        conn.execute('DELETE FROM kooora_schema_migrations WHERE component=%s AND version=%s',
                     (COMPONENT, item['version']))


def run(dsn: str, command: str, target: int | None) -> int:
    migrations = discover()
    if command == 'verify':
        for item in migrations:
            print(f"{item['version']:03d} {item['name']}: up+down OK")
        return 0
    with connect(dsn) as conn:
        applied = applied_versions(conn)
        if command == 'status':
            for item in migrations:
                state = 'applied' if item['version'] in applied else 'pending'
                print(f"{item['version']:03d} {item['name']}: {state}")
            return 0
        if command == 'up':
            pending = [item for item in migrations if item['version'] not in applied]
            if target is not None:
                pending = [item for item in pending if item['version'] <= target]
            if not pending:
                print('nothing to apply')
                return 0
            for item in pending:
                apply_one(conn, item, 'up')
                print(f"applied {item['version']:03d} {item['name']}")
            return 0
        if command == 'down':
            if target is None:
                raise MigrationError('down requires a target version')
            rollback = [item for item in reversed(migrations)
                        if item['version'] in applied and item['version'] >= target]
            if not rollback:
                print(f'nothing applied at or above version {target}')
                return 0
            for item in rollback:
                apply_one(conn, item, 'down')
                print(f"rolled back {item['version']:03d} {item['name']}")
            return 0
    raise MigrationError(f'unknown command: {command}')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('status', 'up', 'down', 'verify'))
    parser.add_argument('version', nargs='?', type=int, help='stop-at (up) or rollback target (down)')
    parser.add_argument('--dsn', help='PostgreSQL DSN (overrides env)')
    args = parser.parse_args(argv)
    try:
        if args.command in ('status', 'up', 'down'):
            return run(connection_dsn(args.dsn), args.command, args.version)
        return run('', args.command, args.version)
    except MigrationError as exc:
        print(f'migration error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
