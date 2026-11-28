"""Deterministic football analytics built only from supplied canonical match data.

No predictions are generated. Incomplete or non-finished fixtures are excluded
from standings and form; provenance remains attached to every report.
"""
from __future__ import annotations
from collections import defaultdict

FINISHED = {"FINISHED", "FT", "AET", "PEN"}
GOALS = {"GOAL", "PENALTY", "PENALTY_GOAL", "OWN_GOAL"}

def _score(match):
    score = match.get("score") if isinstance(match.get("score"), dict) else {}
    home = score.get("home", match.get("home_score"))
    away = score.get("away", match.get("away_score"))
    if (not isinstance(home, int) or isinstance(home, bool) or home < 0 or
        not isinstance(away, int) or isinstance(away, bool) or away < 0):
        return None
    return home, away

def analyze_matches(matches):
    """Build standings, recent form, and scorer leaderboard from normalized fixtures."""
    matches = list(matches)
    table = defaultdict(lambda: {"played":0,"won":0,"drawn":0,"lost":0,
                                 "goals_for":0,"goals_against":0,"points":0,"form":[]})
    scorers = defaultdict(lambda: {"goals":0,"matches":set(),"teams":set()})
    finished_count = 0
    skipped = 0
    for match in matches:
        if not isinstance(match, dict):
            skipped += 1
            continue
        if str(match.get("status","")).upper() not in FINISHED:
            skipped += 1
            continue
        score = _score(match)
        home = match.get("home") if isinstance(match.get("home"),dict) else {}
        away = match.get("away") if isinstance(match.get("away"),dict) else {}
        home_id, away_id = home.get("id") or home.get("name"), away.get("id") or away.get("name")
        if score is None or not home_id or not away_id or home_id == away_id:
            skipped += 1
            continue
        hs, aws = score
        finished_count += 1
        for team_id, gf, ga in ((str(home_id),hs,aws),(str(away_id),aws,hs)):
            row = table[team_id]
            row["team"] = home.get("name") if team_id == str(home_id) else away.get("name")
            row["played"] += 1; row["goals_for"] += gf; row["goals_against"] += ga
            if gf > ga: row["won"] += 1; row["points"] += 3; row["form"].append("W")
            elif gf == ga: row["drawn"] += 1; row["points"] += 1; row["form"].append("D")
            else: row["lost"] += 1; row["form"].append("L")
        match_id = str(match.get("id") or "")
        for event in match.get("events",[]) if isinstance(match.get("events"),list) else []:
            if not isinstance(event,dict) or str(event.get("type","")).upper() not in GOALS: continue
            player = event.get("player")
            if isinstance(player,dict): player = player.get("name")
            if not player: continue
            key = str(player).strip()
            scorers[key]["goals"] += 1
            if match_id: scorers[key]["matches"].add(match_id)
            if event.get("team"): scorers[key]["teams"].add(str(event["team"]))
    standings=[]
    for team_id,row in table.items():
        row["goal_difference"] = row["goals_for"] - row["goals_against"]
        row["form"] = row["form"][-5:]
        standings.append({"team_id":team_id,**row})
    standings.sort(key=lambda r:(-r["points"],-r["goal_difference"],-r["goals_for"],r["team"].casefold(),r["team_id"]))
    leaderboard=[{"player":name,"goals":v["goals"],"matches":len(v["matches"]),
                  "teams":sorted(v["teams"])} for name,v in scorers.items()]
    leaderboard.sort(key=lambda r:(-r["goals"],r["player"].casefold()))
    return {"matches_received":len(matches),"finished_matches_analyzed":finished_count,
            "matches_skipped":skipped,"standings":standings,
            "top_scorers":leaderboard,
            "methodology":{"points":"3 for a win, 1 for a draw, 0 for a loss",
                           "standings_order":["points","goal_difference","goals_for","team_name"],
                           "form":"Last five finished matches in input order",
                           "scorers":"Counts GOAL, PENALTY, PENALTY_GOAL and OWN_GOAL events with a player name",
                           "predictions":False}}
