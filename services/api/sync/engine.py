"""Bounded, auditable fixture ingestion into the canonical reference store.

Each upstream fixture is persisted under a source-qualified canonical identity.
Cross-source identity matching is intentionally NOT automatic; it requires an
explicit entity_link review/provider mapping before records can be unified.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Callable

from services.api.adapters.canonical import normalize_fixture
from services.api.connectors.rest import JsonRestClient
from services.api.persistence import CanonicalStore


@dataclass
class SyncReport:
    run_id: str
    source: str
    status: str
    fetched: int
    inserted: int
    updated: int
    unchanged: int
    errors: int
    cursor: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class SyncEngine:
    """Synchronize one source's fixture collection; safe to rerun."""

    def __init__(self, store: CanonicalStore, client: JsonRestClient,
                 source: str, normalizer: Callable = normalize_fixture):
        if source not in {"open-matchroom", "football-portal", "api-football"}:
            raise ValueError("unsupported source")
        self.store, self.client, self.source, self.normalizer = store, client, source, normalizer

    def run(self) -> SyncReport:
        run_id = self.store.start_sync(self.source, "fixture")
        fetched = inserted = updated = unchanged = errors = 0
        try:
            records = self.client.fetch_all()
            fetched = len(records)
        except Exception as exc:
            self.store.add_sync_error(run_id, self.source, str(exc), error_code="fetch_failed")
            self.store.finish_sync(run_id, "failed", fetched=0, summary={"stage": "fetch"})
            return SyncReport(run_id, self.source, "failed", 0, 0, 0, 0, 1)

        for index, raw in enumerate(records):
            external_id = None
            try:
                if isinstance(raw, dict):
                    fixture_obj = raw.get("fixture") if isinstance(raw.get("fixture"), dict) else raw
                    external_id = fixture_obj.get("id", fixture_obj.get("pid"))
                normalized = self.normalizer(raw, self.source)
                external_id = normalized["external_id"]
                payload = normalized
                previous = self.store.get_source_record(self.source, "fixture", external_id)
                canonical_id = previous.get("canonical_entity_id") if previous else None
                if not canonical_id:
                    canonical_id = f"fixture:{self.source}:{external_id}"
                    self.store.ensure_entity("fixture", normalized.get("competition") or "Fixture " + str(external_id),
                                             {"source": self.source, "external_id": str(external_id)}, canonical_id)
                self.store.record_source(self.source, "fixture", str(external_id), payload, canonical_id)
                if previous is None:
                    inserted += 1
                elif previous["payload_hash"] == self.store.payload_hash(payload):
                    unchanged += 1
                else:
                    updated += 1
            except Exception as exc:
                errors += 1
                self.store.add_sync_error(run_id, self.source, str(exc),
                                          str(external_id) if external_id is not None else None,
                                          error_code="normalize_or_persist_failed",
                                          payload=raw if isinstance(raw, dict) else {"record_type": type(raw).__name__})

        status = "failed" if errors and not (inserted or updated or unchanged) else "partial" if errors else "succeeded"
        self.store.finish_sync(run_id, status, fetched=fetched, inserted=inserted, updated=updated,
                               summary={"unchanged": unchanged, "source": self.source})
        return SyncReport(run_id, self.source, status, fetched, inserted, updated, unchanged, errors)
