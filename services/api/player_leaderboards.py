"""Player leaderboards derived consistently from stored match events.

One derivation path for every goals/assists surface: the locally stored
event records (the same records ``services.api.rankings.rank_players``
counts). Goals are explicit goal/penalty-goal events. Assists are the
``assist`` name recorded *on* a goal event by the source feed (the ESPN
summary parser attaches it there); the primary events table has no
assist column, so the API layer enriches primary event rows with the
assist recorded in the persisted canonical event payload for the same
event id before calling these functions — the counting rule itself is
identical for both boards and no assist is ever inferred from anything
else (a goal without a recorded assist simply has none).

Nothing here fabricates per-90 numbers: exact minutes played are not
recorded by the source feed, so no per-90 field is emitted.
"""
from __future__ import annotations

GOAL_TYPES = {"goal", "penalty_goal", "penalty"}


def _kind(event):
    return str(event.get("type") or "").strip().lower().replace(" ", "_")


def _board(rows, field, limit):
    items = []
    for row in rows.values():
        items.append({**row, "teams": sorted(row["teams"]),
                      "matches": len(row["matches"])})
    items.sort(key=lambda r: (-r[field], r["player"].casefold()))
    for position, row in enumerate(items[:limit], 1):
        row["rank"] = position
    return items[:limit]


def top_scorers(events, limit=20):
    """Goal leaderboard from stored events (goal + penalty-goal types)."""
    limit = min(100, max(1, int(limit)))
    totals = {}
    for event in events:
        if not isinstance(event, dict) or _kind(event) not in GOAL_TYPES:
            continue
        player = str(event.get("player") or "").strip()
        if not player:
            continue
        row = totals.setdefault(player, {"player": player, "goals": 0,
                                         "teams": set(), "matches": set()})
        row["goals"] += 1
        if event.get("team"):
            row["teams"].add(str(event["team"]))
        if event.get("match_id"):
            row["matches"].add(str(event["match_id"]))
    return {"items": _board(totals, "goals", limit), "metric": "goals",
            "source": "locally-recorded-events", "verified_live_feed": False}


def top_assists(events, limit=20):
    """Assist leaderboard: the ``assist`` name recorded on goal events."""
    limit = min(100, max(1, int(limit)))
    totals = {}
    for event in events:
        if not isinstance(event, dict) or _kind(event) not in GOAL_TYPES:
            continue
        player = str(event.get("assist") or "").strip()
        if not player:
            continue
        row = totals.setdefault(player, {"player": player, "assists": 0,
                                         "teams": set(), "matches": set()})
        row["assists"] += 1
        if event.get("team"):
            row["teams"].add(str(event["team"]))
        if event.get("match_id"):
            row["matches"].add(str(event["match_id"]))
    return {"items": _board(totals, "assists", limit), "metric": "assists",
            "source": "locally-recorded-events", "verified_live_feed": False,
            "note": "Assists are counted only where the source feed recorded "
                    "an assist on the goal event; goals without a recorded "
                    "assist contribute none."}
