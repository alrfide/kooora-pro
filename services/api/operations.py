"""Read-only operational diagnostics for canonical football data ingestion."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any


def canonical_source_health(path: str | Path, stale_after_seconds: int = 86_400,
                            now: int | None = None) -> dict[str, Any]:
    """Summarize source sync freshness without exposing credentials or payloads.

    A missing/empty sync history is reported as unconfigured, not as live data.
    """
    db_path = Path(path)
    if stale_after_seconds < 1:
        raise ValueError("stale_after_seconds must be positive")
    if not db_path.is_file():
        return {"ok": False, "database": "missing", "path": str(db_path),
                "source_count": 0, "sources": []}
    current = int(time.time()) if now is None else int(now)
    try:
        uri = db_path.resolve().as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=3) as db:
            db.row_factory = sqlite3.Row
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            required = {"sync_run"}
            if not required.issubset(tables):
                return {"ok": False, "database": "schema_incomplete",
                        "path": str(db_path), "source_count": 0, "sources": []}
            rows = db.execute("""
                SELECT s.source, s.status, s.started_at, s.finished_at,
                       s.fetched_count, s.inserted_count, s.updated_count,
                       s.error_count
                FROM sync_run s
                JOIN (SELECT source, MAX(started_at) AS latest
                      FROM sync_run GROUP BY source) latest
                  ON latest.source=s.source AND latest.latest=s.started_at
                ORDER BY s.source
            """).fetchall()
            sources = []
            for row in rows:
                age = max(0, current - int(row["started_at"]))
                status = str(row["status"])
                stale = age > stale_after_seconds
                sources.append({
                    "source": row["source"], "last_status": status,
                    "last_started_at": int(row["started_at"]),
                    "age_seconds": age, "stale": stale,
                    "fetched": int(row["fetched_count"]),
                    "inserted": int(row["inserted_count"]),
                    "updated": int(row["updated_count"]),
                    "errors": int(row["error_count"]),
                })
            healthy = bool(sources) and all(
                item["last_status"] == "succeeded" and not item["stale"]
                and item["errors"] == 0 for item in sources)
            return {
                "ok": healthy, "database": "ok", "path": str(db_path),
                "size_bytes": db_path.stat().st_size,
                "source_count": len(sources), "sources": sources,
                "state": "healthy" if healthy else ("unconfigured" if not sources else "degraded"),
            }
    except (sqlite3.Error, OSError) as exc:
        return {"ok": False, "database": "unavailable",
                "error": type(exc).__name__, "source_count": 0, "sources": []}
