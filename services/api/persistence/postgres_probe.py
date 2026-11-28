"""Optional PostgreSQL connectivity probe; SQLite remains the active application store."""
from __future__ import annotations
import os

def probe(url=None, timeout=2):
    dsn=(url if url is not None else os.getenv('POSTGRES_URL','')).strip()
    if not dsn:
        return {'configured':False,'connected':False,'driver_available':False,'role':'migration_target_only'}
    try:
        import psycopg
    except Exception:
        return {'configured':True,'connected':False,'driver_available':False,'role':'migration_target_only',
                'error':'Install psycopg[binary] to run the optional connectivity probe.'}
    try:
        with psycopg.connect(dsn,connect_timeout=max(1,int(timeout))) as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT 1')
                cur.fetchone()
        return {'configured':True,'connected':True,'driver_available':True,'role':'migration_target_only'}
    except Exception as exc:
        return {'configured':True,'connected':False,'driver_available':True,'role':'migration_target_only',
                'error':type(exc).__name__}
