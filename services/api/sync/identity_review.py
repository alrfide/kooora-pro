"""Conservative identity suggestions. Suggestions never create links automatically."""
from __future__ import annotations
import re, unicodedata
from difflib import SequenceMatcher
from services.api.persistence import CanonicalStore

def _key(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    value = re.sub(r"\b(fc|cf|sc|afc|club|football|futbol)\b", " ", value)
    return " ".join(re.findall(r"[a-z0-9]+", value))

def suggest_identity_matches(store: CanonicalStore, entity_type: str, source: str, external_id: str,
                             limit: int = 5) -> list[dict]:
    """Return ranked candidates for a stored unlinked source record; no auto-merge."""
    if entity_type not in {"league", "team", "player"}: raise ValueError("unsupported entity type")
    record = store.get_source_record(source, entity_type, str(external_id))
    if not record: raise ValueError("source record not found")
    import json
    payload = json.loads(record["payload_json"]); target = _key(payload.get("name"))
    if not target: return []
    candidates = []
    with store._connect() as db:
        rows = db.execute("""SELECT e.id,e.display_name,e.attributes_json FROM canonical_entity e
          WHERE e.entity_type=? AND e.id<>? ORDER BY e.display_name LIMIT 5000""",
          (entity_type, record.get("canonical_entity_id") or "")).fetchall()
        for row in rows:
            attrs = json.loads(row["attributes_json"])
            score = SequenceMatcher(None, target, _key(row["display_name"])).ratio()
            if entity_type == "team" and payload.get("country") and attrs.get("country"):
                if _key(payload["country"]) == _key(attrs["country"]): score = min(1.0, score + .08)
            if score >= .72:
                candidates.append({"canonical_entity_id": row["id"], "display_name": row["display_name"],
                                   "score": round(score, 3), "review_required": True})
    return sorted(candidates, key=lambda x: (-x["score"], x["display_name"]))[:max(1,min(int(limit),20))]


def validate_reviewed_links(store: CanonicalStore, decisions: list[dict]) -> list[dict]:
    """Validate a reviewed mapping batch before any link is written."""
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("decisions must be a non-empty array")
    validated, seen = [], set()
    for index, item in enumerate(decisions):
        if not isinstance(item, dict):
            raise ValueError(f"decision {index} must be an object")
        required = ("source", "entity_type", "external_id", "canonical_entity_id")
        if any(not item.get(key) for key in required):
            raise ValueError(f"decision {index} is missing a required field")
        source, kind, external = str(item["source"]), str(item["entity_type"]), str(item["external_id"])
        if kind not in {"league", "team", "player", "fixture"}:
            raise ValueError(f"decision {index} has unsupported entity_type")
        key = (source, kind, external)
        if key in seen:
            raise ValueError(f"duplicate source identity in batch: {key}")
        seen.add(key)
        if not store.get_source_record(source, kind, external):
            raise ValueError(f"source record not found for decision {index}: {key}")
        canonical_id = str(item["canonical_entity_id"])
        with store._connect() as db:
            entity = db.execute("SELECT entity_type FROM canonical_entity WHERE id=?", (canonical_id,)).fetchone()
        if not entity or entity["entity_type"] != kind:
            raise ValueError(f"canonical entity missing or type mismatch in decision {index}")
        method = item.get("method", "reviewed_manual")
        confidence = float(item.get("confidence", 1.0))
        if method not in {"provider_id", "reviewed_manual"}:
            raise ValueError(f"invalid link method in decision {index}")
        if not 0 <= confidence <= 1:
            raise ValueError(f"invalid confidence in decision {index}")
        validated.append({"source": source, "entity_type": kind, "external_id": external,
                          "canonical_entity_id": canonical_id, "method": method, "confidence": confidence})
    return validated


def apply_reviewed_links(store: CanonicalStore, decisions: list[dict], dry_run: bool = False) -> dict:
    """Apply explicitly reviewed links; dry-run validates without writing."""
    validated = validate_reviewed_links(store, decisions)
    if not dry_run:
        for item in validated:
            store.link_source(item["canonical_entity_id"], item["source"], item["entity_type"],
                              item["external_id"], item["method"], item["confidence"])
    return {"validated": len(validated), "applied": 0 if dry_run else len(validated), "dry_run": dry_run}
