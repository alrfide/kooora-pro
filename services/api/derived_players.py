"""Player profiles derived from stored lineups and events.

The canonical scouting path needs canonical player entities linked to
statistics records; in deployments where that import pipeline has not
run, the canonical store is empty even though the *primary* evidence —
persisted lineups and named events from match summaries — is present.
This module derives honest profiles from exactly that evidence:

- identity is (player name, team) as recorded in a stored lineup — a
  derived key, clearly labelled, NOT a canonical identity;
- appearances count only matches the player actually entered
  (starter or subbed in), never mere squad membership;
- goals/assists/cards come from the stored named events for that team
  (assists are the name recorded on the goal event);
- position is the lineup-listed position, grouped with the published
  ratings position table;
- minutes are NOT available (the source feed records substitution
  events, not exact minutes), so every per-90 field is ``None`` and
  the payload says why. Age, market value and potential are never
  inferred — the same refusal the canonical scouting code applies.
"""
from __future__ import annotations

import re
from collections import defaultdict

from services.api.ratings import position_group as _ratings_group
from services.api.scouting import position_group as _scouting_group

_GROUP_MAP = {"GK": "goalkeeper", "DEF": "defender", "MID": "midfielder",
              "FWD": "forward", "UNK": "unknown"}
GOAL_TYPES = {"goal", "penalty_goal"}


def _slug(text):
    slug = re.sub(r"[^a-z0-9]+", "-", str(text or "").casefold()).strip("-")
    return slug or "unknown"


def derived_player_id(name, team):
    return f"derived:{_slug(name)}@{_slug(team)}"


def _group(position):
    group = _scouting_group(position)
    if group != "unknown":
        return group
    return _GROUP_MAP.get(_ratings_group(position), "unknown")


def derived_player_profiles(store, source="espn", extra_events=None,
                            lineup_rows=None, event_rows=None):
    """Build scouting-shaped profiles from stored lineup/event records.

    ``lineup_rows`` / ``event_rows`` (audit cycle 247): pre-read rows
    in the shape CanonicalStore.source_records returns (row fields
    plus a parsed 'payload'); when given, the store is not re-read --
    ScoutingEngine.profiles() passes the rows from its single
    scouting_snapshot() connection instead of opening two more.
    Callers that omit them keep the old behaviour exactly.

    ``store`` is a CanonicalStore holding persisted summary records
    (``source``/``lineup`` and ``source``/``event``), the same records
    the ratings engine reads. Returns profiles in the shape
    ``services.api.scouting.player_profile`` produces, with minutes and
    per-90 fields honestly ``None``.

    ``extra_events`` (audit cycle 120): rows from the primary events
    table. Scorers known only from stored goal events (OpenLigaDB /
    football-json goals persisted by save_match) have no ESPN source
    records, so without them search and the catalog could not find the
    leaderboard's own top scorer. They are merged with the ESPN events
    and de-duplicated by (fixture, minute, type, player) so a goal
    present in both places counts once.
    """
    players = {}
    order = {}

    def slot(name, team):
        key = (name.casefold(), str(team or "").casefold())
        if key not in players:
            players[key] = {
                "player_id": derived_player_id(name, team),
                "player": name, "position": None, "position_group": "unknown",
                "team_id": None, "team": team,
                "appearances": 0, "minutes": None, "goals": 0, "assists": 0,
                "yellow_cards": 0, "red_cards": 0,
                "goal_contributions": 0,
                "contributions_per_90": None, "goals_per_90": None,
                "assists_per_90": None,
                "sources": [source], "sample_records": 0,
                "identity": "derived-from-stored-lineups",
                "_kickoff": "",
            }
            order[key] = len(order)
        return players[key]

    if lineup_rows is None:
        lineup_rows = store.source_records(source, "lineup")
    for row in lineup_rows:
        payload = row["payload"]
        if not isinstance(payload, dict):
            continue
        team = str(payload.get("team") or "")
        fixture_id = str(payload.get("fixture_id") or "")
        entries = payload.get("players") or []
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            profile = slot(name, team)
            profile["sample_records"] += 1
            if entry.get("position"):
                profile["position"] = entry.get("position")
                profile["position_group"] = _group(entry.get("position"))
            if entry.get("starter") or entry.get("subbed_in"):
                profile["appearances"] += 1
                profile["_fixtures"] = profile.get("_fixtures", set())
                profile["_fixtures"].add(fixture_id)

    _seen_events = set()
    if event_rows is None:
        event_rows = store.source_records(source, "event")
    for row in event_rows:
        payload = row["payload"]
        if not isinstance(payload, dict):
            continue
        team = str(payload.get("team") or "")
        kind = str(payload.get("type") or "").strip().lower()
        name = str(payload.get("player") or "").strip()
        _seen_events.add((str(payload.get("fixture_id")
                              or payload.get("match_id") or ""),
                          payload.get("minute"), kind, name.casefold()))
        if name:
            profile = slot(name, team)
            if kind in GOAL_TYPES:
                profile["goals"] += 1
            elif kind == "yellow_card":
                profile["yellow_cards"] += 1
            elif kind == "red_card":
                profile["red_cards"] += 1
        assist = str(payload.get("assist") or "").strip()
        if assist and kind in GOAL_TYPES:
            slot(assist, team)["assists"] += 1
    # Audit cycle 120: merge caller-supplied events-table rows (see
    # the docstring), de-duplicated against the ESPN events above.
    if extra_events:
        for payload in extra_events:
            if not isinstance(payload, dict):
                continue
            team = str(payload.get("team") or "")
            kind = str(payload.get("type") or "").strip().lower()
            name = str(payload.get("player") or "").strip()
            _sig = (str(payload.get("fixture_id")
                        or payload.get("match_id") or ""),
                    payload.get("minute"), kind, name.casefold())
            if _sig in _seen_events:
                continue
            _seen_events.add(_sig)
            if name:
                profile = slot(name, team)
                if kind in GOAL_TYPES:
                    profile["goals"] += 1
                elif kind == "yellow_card":
                    profile["yellow_cards"] += 1
                elif kind == "red_card":
                    profile["red_cards"] += 1
            assist = str(payload.get("assist") or "").strip()
            if assist and kind in GOAL_TYPES:
                slot(assist, team)["assists"] += 1

    profiles = []
    for key in sorted(players, key=lambda k: order[k]):
        profile = players[key]
        profile["goal_contributions"] = profile["goals"] + profile["assists"]
        profile["sample_score"] = round(min(1.0, profile["appearances"] / 10), 2)
        profile.pop("_fixtures", None)
        profile.pop("_kickoff", None)
        profiles.append(profile)
    profiles.sort(key=lambda p: (-p["appearances"], -p["goal_contributions"],
                                 str(p["player"]).casefold()))
    return profiles


def derivation_summary(profiles):
    return {
        "players": len(profiles),
        "appearances": sum(p["appearances"] for p in profiles),
        "source": "derived-from-stored-lineups-and-events",
        "unavailable": [
            "per-90 statistics — exact minutes played are not recorded by "
            "the source feed (only substitution events are)",
            "age, market value, potential, injuries — never inferred",
        ],
    }
