#!/usr/bin/env python3
"""Idempotent deterministic seed loader for the canonical store.

Seeds are static reference entities, never live scores or fabricated results.
Running the loader repeatedly converges on the same catalog: stable IDs,
source records and links are upserted rather than duplicated.

Usage::

    python database/seed.py --verify
    python database/seed.py
    python database/seed.py --catalog database/seeds/catalog.json --database /tmp/canonical.db
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.api.persistence.store import CanonicalStore  # noqa: E402

DEFAULT_CATALOG = ROOT / "database" / "seeds" / "catalog.json"
ALLOWED_TYPES = frozenset({"league", "team", "player", "fixture",
                           "event", "lineup", "statistics"})


class SeedError(RuntimeError):
    pass


def load_catalog(path: Path | str = DEFAULT_CATALOG) -> dict[str, Any]:
    source = Path(path)
    try:
        catalog = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SeedError(f"cannot read seed catalog: {source.name}") from exc
    return validate_catalog(catalog)


def validate_catalog(catalog: Any) -> dict[str, Any]:
    if not isinstance(catalog, dict) or catalog.get("version") != 1:
        raise SeedError("seed catalog must be a version 1 object")
    entities = catalog.get("entities")
    if not isinstance(entities, list) or not entities:
        raise SeedError("seed catalog needs a non-empty entities list")
    seen_ids: set[str] = set()
    seen_external: set[tuple[str, str, str]] = set()
    for index, entity in enumerate(entities):
        label = f"entities[{index}]"
        if not isinstance(entity, dict):
            raise SeedError(f"{label} must be an object")
        entity_id = str(entity.get("id", "")).strip()
        entity_type = str(entity.get("type", "")).strip()
        display_name = str(entity.get("display_name", "")).strip()
        if not entity_id.startswith("seed-"):
            raise SeedError(f"{label}.id must start with 'seed-'")
        if entity_id in seen_ids:
            raise SeedError(f"duplicate seed id: {entity_id}")
        seen_ids.add(entity_id)
        if entity_type not in ALLOWED_TYPES:
            raise SeedError(f"{label}.type is not supported")
        if not display_name:
            raise SeedError(f"{label}.display_name is required")
        attributes = entity.get("attributes", {})
        if not isinstance(attributes, dict):
            raise SeedError(f"{label}.attributes must be an object")
        if attributes.get("seed") is not True or attributes.get("source") != "seed":
            raise SeedError(f"{label} must be labelled seed=true and source=seed")
        for forbidden in ("home_score", "away_score", "status", "minute", "kickoff"):
            if forbidden in attributes:
                raise SeedError(f"{label} must not seed live field '{forbidden}'")
        sources = entity.get("sources", [])
        if not isinstance(sources, list):
            raise SeedError(f"{label}.sources must be a list")
        for source in sources:
            if not isinstance(source, dict) or not source.get("source") or not source.get("external_id"):
                raise SeedError(f"{label}.sources entries need source and external_id")
            key = (str(source["source"]), entity_type, str(source["external_id"]))
            if key in seen_external:
                raise SeedError(f"duplicate source identity: {source['source']}:{source['external_id']}")
            seen_external.add(key)
    return catalog


def apply_catalog(catalog: dict[str, Any], store: CanonicalStore) -> dict[str, Any]:
    """Upsert deterministic entities into a canonical store."""
    source = str(catalog.get("source", "seed"))
    counts: dict[str, int] = {}
    for entity in catalog["entities"]:
        entity_type = entity["type"]
        attributes = dict(entity.get("attributes", {}))
        attributes.setdefault("source", source)
        attributes.setdefault("seed", True)
        store.ensure_entity(entity_type, entity["display_name"],
                            attributes, entity["id"])
        counts[entity_type] = counts.get(entity_type, 0) + 1
        external_id = entity["id"].split("-", 2)[-1]
        identities = list(entity.get("sources", [])) or [
            {"source": source, "external_id": external_id}]
        for identity in identities:
            store.record_source(str(identity["source"]), entity_type,
                                str(identity["external_id"]), attributes, entity["id"])
            store.link_source(entity["id"], str(identity["source"]), entity_type,
                              str(identity["external_id"]),
                              method=str(identity.get("method", "reviewed_manual")),
                              confidence=float(identity.get("confidence", 1.0)))
            counts["source_records"] = counts.get("source_records", 0) + 1
    return {"catalog": catalog.get("name", "starter-catalog"),
            "source": source, "upserted": counts}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    parser.add_argument("--database", default=str(
        ROOT / "database" / "canonical.db"),
        help="canonical SQLite path (ignored for the postgres backend)")
    parser.add_argument("--backend", default=None,
                        help="sqlite or postgres (default: KOOORA_CANONICAL_BACKEND)")
    parser.add_argument("--dsn", default=None,
                        help="PostgreSQL DSN (default: CANONICAL_DATABASE_URL/POSTGRES_URL)")
    parser.add_argument("--verify", action="store_true",
                        help="validate the catalog only; do not write")
    args = parser.parse_args(argv)

    try:
        catalog = load_catalog(args.catalog)
        report: dict[str, Any] = {"catalog": catalog.get("name"),
                                  "entities": len(catalog["entities"]),
                                  "verified": True}
        if not args.verify:
            store = CanonicalStore(backend=args.backend, path=args.database,
                                   dsn=args.dsn)
            report.update(apply_catalog(catalog, store))
    except (SeedError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2
    report["status"] = "verified" if args.verify else "seeded"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
