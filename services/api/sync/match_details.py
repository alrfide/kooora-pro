"""Idempotent ingestion of match events, lineups and team statistics."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any
import hashlib
import json

from services.api.adapters.canonical import normalize_event
from services.api.persistence import CanonicalStore

SUPPORTED_SOURCES = {"open-matchroom", "football-portal", "api-football"}


def _team_info(raw: dict[str, Any]) -> tuple[str, str]:
    team = raw.get("team") if isinstance(raw.get("team"), dict) else {}
    external = team.get("id", team.get("pid", team.get("external_id")))
    name = team.get("name") or raw.get("team_name") or (f"Team {external}" if external is not None else None)
    if not name:
        raise ValueError("match detail record requires team identity")
    return str(external if external is not None else name.strip().casefold().replace(" ", "-")), str(name).strip()


def normalize_match_detail(raw: dict[str, Any], source: str, entity_type: str,
                           fixture_id: str, ordinal: int = 0) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("match detail must be a JSON object")
    if entity_type == "event":
        item = normalize_event(raw, source, fixture_id)
        external = item["id"].split(":", 1)[-1]
        return {**item, "external_id": external, "fixture_id": fixture_id}

    team_id, team_name = _team_info(raw)
    if entity_type == "lineup":
        supplied = raw.get("id", raw.get("pid", raw.get("external_id")))
        external = str(supplied) if supplied is not None else f"{fixture_id}:{team_id}"
        players = raw.get("players")
        if not isinstance(players, list):
            players = []
            for section in ("startXI", "substitutes", "starting", "bench"):
                values = raw.get(section, [])
                if isinstance(values, list):
                    for value in values:
                        if isinstance(value, dict):
                            entry = value.get("player") if isinstance(value.get("player"), dict) else value
                            players.append({**entry, "role": "starter" if section in {"startXI", "starting"} else "substitute"})
        normalized_players = []
        for index, player in enumerate(players):
            if not isinstance(player, dict):
                continue
            nested = player.get("player") if isinstance(player.get("player"), dict) else player
            pid = nested.get("id", nested.get("pid"))
            pname = nested.get("name") or nested.get("player_name")
            if pid is None and not pname:
                continue
            normalized_players.append({
                "id": str(pid) if pid is not None else None,
                "name": str(pname) if pname else None,
                "number": player.get("number", nested.get("number")),
                "position": player.get("pos", player.get("position", nested.get("position"))),
                "grid": player.get("grid"),
                "role": player.get("role", "unknown"),
                "order": index,
            })
        return {"id": f"{source}:{external}", "external_id": external, "source": source,
                "entity_type": "lineup", "fixture_id": fixture_id, "team_id": team_id,
                "team": team_name, "formation": raw.get("formation"), "coach": raw.get("coach"),
                "players": normalized_players}

    if entity_type == "statistics":
        supplied = raw.get("id", raw.get("pid", raw.get("external_id")))
        external = str(supplied) if supplied is not None else f"{fixture_id}:{team_id}"
        stats = raw.get("statistics", raw.get("stats", []))
        if isinstance(stats, dict):
            stats = [{"type": key, "value": value} for key, value in stats.items()]
        if not isinstance(stats, list):
            raise ValueError("statistics must be an array or object")
        normalized_stats = []
        for stat in stats:
            if isinstance(stat, dict):
                key = stat.get("type", stat.get("name", stat.get("key")))
                if key is not None:
                    normalized_stats.append({"type": str(key), "value": stat.get("value")})
        return {"id": f"{source}:{external}", "external_id": external, "source": source,
                "entity_type": "statistics", "fixture_id": fixture_id, "team_id": team_id,
                "team": team_name, "statistics": normalized_stats}
    raise ValueError("unsupported match detail type")


@dataclass
class DetailSyncReport:
    source: str
    fixture_id: str
    reports: dict[str, dict[str, Any]]
    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class MatchDetailSyncEngine:
    """Persist one fixture's events, team lineups and statistics independently."""
    def __init__(self, store: CanonicalStore, source: str):
        if source not in SUPPORTED_SOURCES:
            raise ValueError("unsupported source")
        self.store, self.source = store, source

    def run_payload(self, fixture_id: str, payload: dict[str, Any]) -> DetailSyncReport:
        if not fixture_id or not isinstance(payload, dict):
            raise ValueError("fixture_id and object payload are required")
        reports: dict[str, dict[str, Any]] = {}
        for entity_type in ("event", "lineup", "statistics"):
            rows = payload.get({"event": "events", "lineup": "lineups", "statistics": "statistics"}[entity_type], [])
            if not isinstance(rows, list):
                rows = [rows] if isinstance(rows, dict) else []
            run_id = self.store.start_sync(self.source, entity_type, cursor=fixture_id)
            inserted = updated = unchanged = errors = 0
            for index, raw in enumerate(rows):
                external = None
                try:
                    normalized = normalize_match_detail(raw, self.source, entity_type, str(fixture_id), index)
                    external = str(normalized["external_id"])
                    previous = self.store.get_source_record(self.source, entity_type, external)
                    canonical_id = previous.get("canonical_entity_id") if previous else None
                    if not canonical_id:
                        canonical_id = f"{entity_type}:{self.source}:{external}"
                        label = (normalized.get("type") or normalized.get("team") or f"{entity_type.title()} {external}")
                        self.store.ensure_entity(entity_type, str(label),
                            {"source": self.source, "external_id": external, "fixture_id": str(fixture_id)}, canonical_id)
                    self.store.record_source(self.source, entity_type, external, normalized, canonical_id)
                    digest = self.store.payload_hash(normalized)
                    if previous is None: inserted += 1
                    elif previous["payload_hash"] == digest: unchanged += 1
                    else: updated += 1
                except Exception as exc:
                    errors += 1
                    self.store.add_sync_error(run_id, self.source, str(exc), str(external) if external else None,
                        error_code=f"{entity_type}_record_failed", payload=raw if isinstance(raw, dict) else None)
            status = "failed" if errors and not (inserted or updated or unchanged) else "partial" if errors else "succeeded"
            self.store.finish_sync(run_id, status, fetched=len(rows), inserted=inserted, updated=updated,
                summary={"unchanged": unchanged, "fixture_id": str(fixture_id), "entity_type": entity_type})
            reports[entity_type] = {"run_id": run_id, "status": status, "fetched": len(rows),
                "inserted": inserted, "updated": updated, "unchanged": unchanged, "errors": errors}
        return DetailSyncReport(self.source, str(fixture_id), reports)
