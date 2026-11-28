"""Idempotent catalog ingestion for leagues, teams and players."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any, Callable
from services.api.adapters.canonical import normalize_source_entity
from services.api.persistence import CanonicalStore

@dataclass
class CatalogSyncReport:
    run_id: str
    source: str
    entity_type: str
    status: str
    fetched: int
    inserted: int
    updated: int
    unchanged: int
    errors: int
    def as_dict(self) -> dict[str, Any]: return asdict(self)

class CatalogSyncEngine:
    def __init__(self, store: CanonicalStore, source: str, entity_type: str,
                 normalizer: Callable = normalize_source_entity):
        if entity_type not in {"league", "team", "player"}: raise ValueError("unsupported catalog type")
        if source not in {"open-matchroom", "football-portal", "api-football"}: raise ValueError("unsupported source")
        self.store, self.source, self.entity_type, self.normalizer = store, source, entity_type, normalizer

    def run_records(self, records: list[dict[str, Any]]) -> CatalogSyncReport:
        run_id = self.store.start_sync(self.source, self.entity_type)
        inserted = updated = unchanged = errors = 0
        for raw in records:
            external_id = None
            try:
                normalized = self.normalizer(raw, self.source, self.entity_type)
                external_id = normalized["external_id"]
                previous = self.store.get_source_record(self.source, self.entity_type, external_id)
                canonical_id = previous.get("canonical_entity_id") if previous else None
                if not canonical_id:
                    canonical_id = f"{self.entity_type}:{self.source}:{external_id}"
                    self.store.ensure_entity(self.entity_type, normalized["name"],
                        {"source": self.source, "external_id": external_id}, canonical_id)
                self.store.record_source(self.source, self.entity_type, external_id, normalized, canonical_id)
                if previous is None: inserted += 1
                elif previous["payload_hash"] == self.store.payload_hash(normalized): unchanged += 1
                else: updated += 1
            except Exception as exc:
                errors += 1
                self.store.add_sync_error(run_id, self.source, str(exc), str(external_id) if external_id else None,
                    error_code="catalog_record_failed", payload=raw if isinstance(raw, dict) else None)
        status = "failed" if errors and not (inserted or updated or unchanged) else "partial" if errors else "succeeded"
        self.store.finish_sync(run_id, status, fetched=len(records), inserted=inserted, updated=updated,
            summary={"unchanged": unchanged, "entity_type": self.entity_type})
        return CatalogSyncReport(run_id, self.source, self.entity_type, status, len(records), inserted, updated, unchanged, errors)
