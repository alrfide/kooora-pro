"""Evidence-based football rankings from locally stored finished matches and events."""
from __future__ import annotations

FINAL_STATUSES = {"FT", "AET", "PEN"}


def _valid_score(match):
    home, away = match.get("home_score"), match.get("away_score")
    return (isinstance(home, int) and not isinstance(home, bool) and home >= 0 and
            isinstance(away, int) and not isinstance(away, bool) and away >= 0)


def rank_teams(matches, metric="points"):
    """Rank teams using valid final scores only; ties use GD, goals for, then name."""
    if metric not in {"points", "goals", "attack", "defense"}:
        raise ValueError("metric must be points, goals, attack or defense")
    table = {}
    skipped = 0
    for match in matches:
        if (not isinstance(match, dict) or str(match.get("status", "")).upper() not in FINAL_STATUSES
                or not _valid_score(match) or not match.get("home_id") or not match.get("away_id")
                or match.get("home_id") == match.get("away_id")):
            skipped += 1
            continue
        for side, opponent in (("home", "away"), ("away", "home")):
            tid = str(match[f"{side}_id"])
            name = str(match.get(side) or tid)
            gf, ga = match[f"{side}_score"], match[f"{opponent}_score"]
            row = table.setdefault(tid, {"team_id": tid, "team": name, "played": 0,
                "won": 0, "drawn": 0, "lost": 0, "goals_for": 0, "goals_against": 0,
                "goal_difference": 0, "points": 0, "clean_sheets": 0, "scoring_matches": 0})
            row["played"] += 1
            row["goals_for"] += gf
            row["goals_against"] += ga
            row["clean_sheets"] += int(ga == 0)
            row["scoring_matches"] += int(gf > 0)
            if gf > ga: row["won"] += 1; row["points"] += 3
            elif gf == ga: row["drawn"] += 1; row["points"] += 1
            else: row["lost"] += 1
    rows = list(table.values())
    for row in rows:
        row["goal_difference"] = row["goals_for"] - row["goals_against"]
        played = row["played"]
        row["goals_per_match"] = round(row["goals_for"] / played, 2) if played else None
        row["conceded_per_match"] = round(row["goals_against"] / played, 2) if played else None
        row["clean_sheet_rate_pct"] = round(100 * row["clean_sheets"] / played, 1) if played else None
        row["scoring_rate_pct"] = round(100 * row["scoring_matches"] / played, 1) if played else None
    key = {
        "points": lambda r: (-r["points"], -r["goal_difference"], -r["goals_for"], r["team"].casefold()),
        "goals": lambda r: (-r["goals_for"], -r["points"], r["team"].casefold()),
        "attack": lambda r: (-(r["goals_per_match"] or 0), -r["goals_for"], r["team"].casefold()),
        "defense": lambda r: ((r["conceded_per_match"] if r["conceded_per_match"] is not None else float("inf")), -r["points"], r["team"].casefold()),
    }[metric]
    rows.sort(key=key)
    for position, row in enumerate(rows, 1):
        row["rank"] = position
    return {"items": rows, "metric": metric, "matches_counted": sum(r["played"] for r in rows) // 2,
            "matches_skipped": skipped, "source": "locally-recorded-final-results", "verified_live_feed": False}


def rank_players(events, metric="goals", limit=50):
    """Rank players from explicit recorded events; missing event types are not inferred."""
    fields = {"goals": {"goal", "penalty_goal", "penalty"}, "assists": {"assist"},
              "yellow_cards": {"yellow", "yellow_card"},
              "red_cards": {"red", "red_card", "second_yellow_red"}}
    if metric not in fields:
        raise ValueError("metric must be goals, assists, yellow_cards or red_cards")
    try: limit = min(100, max(1, int(limit)))
    except (TypeError, ValueError): raise ValueError("limit must be an integer")
    totals = {}
    for event in events:
        if not isinstance(event, dict): continue
        player = str(event.get("player") or "").strip()
        kind = str(event.get("type") or "").strip().lower().replace(" ", "_")
        if not player or kind not in fields[metric]: continue
        row = totals.setdefault(player, {"player": player, metric: 0, "teams": set(), "matches": set()})
        row[metric] += 1
        if event.get("team"): row["teams"].add(str(event["team"]))
        if event.get("match_id"): row["matches"].add(str(event["match_id"]))
    items = []
    for row in totals.values():
        items.append({**row, "teams": sorted(row["teams"]), "matches": len(row["matches"])})
    items.sort(key=lambda r: (-r[metric], r["player"].casefold()))
    for position, row in enumerate(items[:limit], 1): row["rank"] = position
    return {"items": items[:limit], "metric": metric, "source": "locally-recorded-events",
            "verified_live_feed": False}
