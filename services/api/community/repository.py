"""community repository layer.

Data access for this domain is consolidated here so services remain backend
agnostic (SQLite today, PostgreSQL through services.api.db in production).
"""
from __future__ import annotations

import os
from pathlib import Path

from services.api.db import PrimaryStore

ROOT = Path(__file__).resolve().parents[3]
SOURCE = "services.api.db.PrimaryStore"

def connection():
    """Yield the configured primary-store connection for this domain."""
    store = PrimaryStore(Path(os.getenv("DATABASE_PATH", ROOT / "database" / "kooora.db")))
    return store.connect()
