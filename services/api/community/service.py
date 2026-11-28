"""community domain service layer.

Versioned controllers are being migrated from the gateway compat adapter into
these services. Services own validation-independent business rules and call
only the domain repository below; they never parse HTTP requests.
"""
from __future__ import annotations

from services.api.community import repository as repo


def describe() -> dict:
    """Domain descriptor used by the OpenAPI tags and diagnostics."""
    return {"domain": 'community', "repository": repo.SOURCE}
