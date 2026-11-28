"""Normalize OpenMatchroom, Football Portal and API-Football data.

The adapter deliberately does not connect to either upstream service itself.
It converts their documented payload shapes into a stable KOOORA contract,
retaining source IDs and provenance so a later sync worker can be idempotent.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

SOURCE_AUTHORITY = {
    "teams": {"football-portal": 100, "open-matchroom": 80, "api-football": 100},
    "players": {"football-portal": 100, "open-matchroom": 90, "api-football": 100},
    "leagues": {"football-portal": 100, "api-football": 100, "open-matchroom": 60},
    # Matchroom owns editorial/live-console fields; provider owns official score/status.
    "fixtures": {"football-portal": 100, "api-football": 100, "open-matchroom": 90},
    "events": {"football-portal": 100, "api-football": 100, "open-matchroom": 90},
    "lineups": {"open-matchroom": 100, "football-portal": 80, "api-football": 70},
    "statistics": {"football-portal": 100, "api-football": 100, "open-matchroom": 90},
}

STATUS_MAP = {
    "NS": "SCHEDULED", "TBD": "SCHEDULED", "SCHEDULED": "SCHEDULED",
    "1H": "LIVE", "2H": "LIVE", "ET": "LIVE", "P": "LIVE", "LIVE": "LIVE",
    "HT": "HALFTIME", "BT": "HALFTIME", "HALFTIME": "HALFTIME",
    "FT": "FINISHED", "AET": "FINISHED", "PEN": "FINISHED", "AWD": "FINISHED", "WO": "FINISHED", "FINISHED": "FINISHED",
    "PST": "POSTPONED", "SUSP": "POSTPONED", "INT": "POSTPONED", "POSTPONED": "POSTPONED",
    "CANC": "CANCELLED", "ABD": "CANCELLED", "CANCELLED": "CANCELLED",
}

EVENT_MAP = {
    "GOAL": "GOAL", "PENALTY": "PENALTY", "YELLOW": "YELLOW_CARD",
    "YELLOW_CARD": "YELLOW_CARD", "RED": "RED_CARD", "RED_CARD": "RED_CARD",
    "SUB": "SUBSTITUTION", "SUBSTITUTION": "SUBSTITUTION", "VAR": "VAR",
    "CORNER": "CORNER", "FOUL": "FOUL", "WHISTLE": "WHISTLE",
    "CHANCE": "CHANCE", "CARD": "CARD",
}


def _first(*values: Any) -> Any:
    return next((v for v in values if v is not None and v != ""), None)


def _external_id(source: str, value: Any) -> str:
    if value is None or str(value).strip() == "":
        raise ValueError("source record is missing an external id")
    return f"{source}:{value}"


def _iso(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"invalid ISO-8601 datetime: {value}") from exc
    if dt.tzinfo is None:
        # Upstream timestamps without timezone are treated as UTC explicitly,
        # rather than silently depending on the server's local timezone.
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_team(raw: dict[str, Any], source: str) -> dict[str, Any]:
    """Accept a Django Team, Football Portal Team DTO or API-Football team."""
    team = raw.get("team") if isinstance(raw.get("team"), dict) else raw
    external = _first(team.get("id"), team.get("pid"), team.get("external_id"))
    name = _first(team.get("name"), team.get("short_name"), team.get("shortName"))
    if not name:
        raise ValueError("team is missing a name")
    return {
        "id": _external_id(source, external if external is not None else name.casefold().replace(" ", "-")),
        "source": source,
        "external_id": str(external) if external is not None else None,
        "name": str(name).strip(),
        "short_name": _first(team.get("short_name"), team.get("shortName"), team.get("code")),
        "country": _first(team.get("country"), team.get("city")),
        "logo": _first(team.get("logo"), team.get("crest")),
        "venue": _first(team.get("venue"), (raw.get("venue") or {}).get("name") if isinstance(raw.get("venue"), dict) else None),
    }


def normalize_event(raw: dict[str, Any], source: str, match_id: str) -> dict[str, Any]:
    """Normalize a matchroom event or API-Football timeline event."""
    raw_type = str(_first(raw.get("type"), raw.get("detail"), "UNKNOWN")).upper().replace(" ", "_")
    raw_detail = str(raw.get("detail") or "").upper().replace(" ", "_")
    if raw_type == "CARD" and ("RED" in raw_detail):
        event_type = "RED_CARD"
    elif raw_type == "CARD" and ("YELLOW" in raw_detail):
        event_type = "YELLOW_CARD"
    else:
        event_type = EVENT_MAP.get(raw_type, raw_type)
    player = raw.get("player")
    if isinstance(player, dict):
        player = player.get("name")
    if player is None and isinstance(raw.get("primary_player"), dict):
        player = raw["primary_player"].get("name")
    team = raw.get("team")
    if isinstance(team, dict):
        team = team.get("name")
    side = str(raw.get("side") or "").upper() or None
    if side not in (None, "HOME", "AWAY"):
        side = None
    return {
        "id": _external_id(source, _first(raw.get("id"), raw.get("pid"), f"{match_id}-{raw.get('minute', 0)}-{event_type}")),
        "source": source,
        "external_id": str(_first(raw.get("id"), raw.get("pid"))) if _first(raw.get("id"), raw.get("pid")) is not None else None,
        "match_id": match_id,
        "minute": _first(raw.get("minute"), raw.get("time", {}).get("elapsed") if isinstance(raw.get("time"), dict) else None, 0),
        "type": event_type,
        "detail": _first(raw.get("text"), raw.get("detail"), raw.get("comments")),
        "team": team,
        "side": side,
        "player": player,
        "assist": (raw.get("assist") or {}).get("name") if isinstance(raw.get("assist"), dict) else None,
        "x": _first(raw.get("x"), (raw.get("coordinates") or {}).get("x") if isinstance(raw.get("coordinates"), dict) else None),
        "y": _first(raw.get("y"), (raw.get("coordinates") or {}).get("y") if isinstance(raw.get("coordinates"), dict) else None),
        "is_major": bool(raw.get("is_major", event_type in {"GOAL", "PENALTY", "RED_CARD", "WHISTLE"})),
    }


def normalize_fixture(raw: dict[str, Any], source: str) -> dict[str, Any]:
    """Accept OpenMatchroom Match, Football Portal Fixture DTO, or raw API-Football.

    IDs are source-qualified; this prevents collisions between local Django PIDs
    and numeric provider IDs. A separate identity/linking step can associate them.
    """
    # API-Football raw v3 response
    if isinstance(raw.get("fixture"), dict):
        fixture, league, teams, goals = raw["fixture"], raw.get("league", {}), raw.get("teams", {}), raw.get("goals", {})
        home_raw, away_raw = teams.get("home", {}), teams.get("away", {})
        ext_id = fixture.get("id")
        date = fixture.get("date")
        status_raw = (fixture.get("status") or {}).get("short")
        elapsed = (fixture.get("status") or {}).get("elapsed")
        home_score, away_score = goals.get("home"), goals.get("away")
        league_name = league.get("name")
        venue = (fixture.get("venue") or {}).get("name")
        raw_events = raw.get("events") or []
    # Football Portal DTO produced by mapFixture()
    elif isinstance(raw.get("home"), dict) and "team" in raw.get("home", {}):
        ext_id = raw.get("id")
        date = raw.get("date")
        status_raw = raw.get("status")
        elapsed = raw.get("elapsedMinutes")
        home_raw, away_raw = raw["home"].get("team", {}), raw.get("away", {}).get("team", {})
        home_score, away_score = raw["home"].get("goals"), raw.get("away", {}).get("goals")
        league_name = (raw.get("league") or {}).get("name") if isinstance(raw.get("league"), dict) else raw.get("league")
        venue = raw.get("venue")
        raw_events = raw.get("events") or []
    else:  # OpenMatchroom Django model serialization / canonical local payload
        ext_id = _first(raw.get("pid"), raw.get("id"))
        date = _first(raw.get("kickoff_at"), raw.get("kickoff"))
        status_raw = raw.get("status")
        elapsed = raw.get("current_minute", raw.get("minute"))
        home_raw = raw.get("home_team") or raw.get("home") or {}
        away_raw = raw.get("away_team") or raw.get("away") or {}
        home_score, away_score = raw.get("home_score"), raw.get("away_score")
        league_name = _first(raw.get("competition"), raw.get("league"))
        venue = raw.get("venue")
        raw_events = raw.get("events") or []
    if not isinstance(home_raw, dict) or not isinstance(away_raw, dict):
        raise ValueError("fixture must include home and away team objects")
    home, away = normalize_team(home_raw, source), normalize_team(away_raw, source)
    canonical_id = _external_id(source, ext_id)
    status_key = str(status_raw or "NS").upper()
    status = STATUS_MAP.get(status_key)
    if status is None:
        raise ValueError(f"unsupported fixture status: {status_key}")
    events = [normalize_event(e, source, canonical_id) for e in raw_events if isinstance(e, dict)]
    return {
        "id": canonical_id,
        "source": source,
        "external_id": str(ext_id),
        "kickoff": _iso(date),
        "status": status,
        "minute": elapsed,
        "competition": league_name,
        "venue": venue,
        "home": home,
        "away": away,
        "score": {"home": home_score, "away": away_score},
        "events": events,
        "provenance": {"source": source, "raw_status": status_key},
    }


def merge_fixture(current: dict[str, Any] | None, incoming: dict[str, Any]) -> dict[str, Any]:
    """Field-level merge using declared authority; never replace known values with null.

    Same-source updates are accepted. Across sources, score/status/minute use the
    fixture authority ranking while descriptive editorial fields use the same
    fixture rank. Distinct events are unioned by source-qualified event ID.
    """
    if current is None:
        return deepcopy(incoming)
    result = deepcopy(current)
    entity = "fixtures"
    old_source = result.get("source", "")
    new_source = incoming.get("source", "")
    authority = SOURCE_AUTHORITY[entity]
    old_rank, new_rank = authority.get(old_source, 0), authority.get(new_source, 0)
    for field in ("kickoff", "status", "minute", "competition", "venue", "score", "home", "away"):
        value = incoming.get(field)
        if value is not None and (new_source == old_source or new_rank >= old_rank or result.get(field) is None):
            if isinstance(value, dict) and isinstance(result.get(field), dict):
                merged = dict(result[field])
                merged.update({k: v for k, v in value.items() if v is not None})
                result[field] = merged
            else:
                result[field] = deepcopy(value)
    known = {e.get("id"): e for e in result.get("events", [])}
    for event in incoming.get("events", []):
        if event.get("id") not in known:
            known[event.get("id")] = deepcopy(event)
    result["events"] = sorted(known.values(), key=lambda e: (e.get("minute") or 0, e.get("id") or ""))
    result.setdefault("source_history", [])
    if new_source and new_source not in result["source_history"]:
        result["source_history"].append(new_source)
    return result


def normalize_league(raw: dict[str, Any], source: str) -> dict[str, Any]:
    """Normalize league/competition records from common provider DTO shapes."""
    item = raw.get("league") if isinstance(raw.get("league"), dict) else raw
    external = _first(item.get("id"), item.get("pid"), item.get("external_id"))
    name = _first(item.get("name"), item.get("title"), item.get("competition"))
    if external is None or not name:
        raise ValueError("league requires an external id and name")
    country = item.get("country")
    if isinstance(country, dict): country = country.get("name")
    return {"id": _external_id(source, external), "source": source, "external_id": str(external),
            "name": str(name).strip(), "country": country,
            "logo": _first(item.get("logo"), item.get("crest")),
            "season": _first(item.get("season"), raw.get("season"))}


def normalize_player(raw: dict[str, Any], source: str) -> dict[str, Any]:
    """Normalize player records without guessing identity from a name."""
    item = raw.get("player") if isinstance(raw.get("player"), dict) else raw
    external = _first(item.get("id"), item.get("pid"), item.get("external_id"))
    name = _first(item.get("name"), item.get("full_name"), item.get("fullName"))
    if external is None or not name:
        raise ValueError("player requires an external id and name")
    nationality = item.get("nationality")
    if isinstance(nationality, dict): nationality = nationality.get("name")
    birth = item.get("birth") if isinstance(item.get("birth"), dict) else {}
    return {"id": _external_id(source, external), "source": source, "external_id": str(external),
            "name": str(name).strip(), "firstname": item.get("firstname"), "lastname": item.get("lastname"),
            "nationality": nationality, "date_of_birth": _first(item.get("date_of_birth"), birth.get("date")),
            "position": item.get("position"), "photo": _first(item.get("photo"), item.get("image"))}


def normalize_source_entity(raw: dict[str, Any], source: str, entity_type: str) -> dict[str, Any]:
    """Dispatch the supported catalog normalizers."""
    if entity_type == "team": return normalize_team(raw, source)
    if entity_type == "league": return normalize_league(raw, source)
    if entity_type == "player": return normalize_player(raw, source)
    raise ValueError(f"unsupported catalog entity type: {entity_type}")
