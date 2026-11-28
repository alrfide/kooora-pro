"""Canonical data adapters for the two preserved upstream applications."""
from .canonical import (
    SOURCE_AUTHORITY,
    normalize_event,
    normalize_fixture,
    normalize_team,
    merge_fixture,
)

__all__ = [
    "SOURCE_AUTHORITY",
    "normalize_event",
    "normalize_fixture",
    "normalize_team",
    "merge_fixture",
]
