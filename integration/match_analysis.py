"""Evidence-based advanced match analysis for canonical normalized fixtures."""
from __future__ import annotations
from collections import defaultdict

FINISHED = {"FINISHED", "FT", "AET", "PEN"}

def _score(match):
    score = match.get("score") if isinstance(match.get("score"), dict) else {}
    home = score.get("home", match.get("home_score"))
    away = score.get("away", match.get("away_score"))
    if (not isinstance(home, int) or isinstance(home, bool) or home < 0 or
        not isinstance(away, int) or isinstance(away, bool) or away < 0):
        return None
    return home, away

def _team(match, side):
    value = match.get(side)
    if not isinstance(value, dict):
        return None, None
    ident = value.get("id") or value.get("name")
    return (str(ident), str(value.get("name") or ident)) if ident else (None, None)

def _finished(matches):
    result = []
    skipped = 0
    for index, match in enumerate(matches):
        if not isinstance(match, dict) or str(match.get("status", "")).upper() not in FINISHED:
            skipped += 1
            continue
        score = _score(match)
        hid, hn = _team(match, "home")
        aid, an = _team(match, "away")
        if score is None or not hid or not aid or hid == aid:
            skipped += 1
            continue
        result.append((index, match, hid, hn, aid, an, score[0], score[1]))
    return result, skipped

def _summary(rows, team_id, window=None):
    selected = rows[-window:] if window else rows
    played = won = drawn = lost = gf = ga = clean = scored = 0
    form = []
    for _, _, hid, _, aid, _, hs, aws in selected:
        home = hid == team_id
        own, opp = (hs, aws) if home else (aws, hs)
        played += 1; gf += own; ga += opp
        if own > 0: scored += 1
        if opp == 0: clean += 1
        if own > opp: won += 1; form.append("W")
        elif own == opp: drawn += 1; form.append("D")
        else: lost += 1; form.append("L")
    return {"played":played,"won":won,"drawn":drawn,"lost":lost,
            "goals_for":gf,"goals_against":ga,"goal_difference":gf-ga,
            "points":won*3+drawn,"goals_per_match":round(gf/played,2) if played else None,
            "conceded_per_match":round(ga/played,2) if played else None,
            "scoring_matches":scored,"clean_sheets":clean,"form":form}

def analyze_matchups(matches, team_id=None):
    """Return venue splits, recent form, H2H and player contributions from finished fixtures."""
    matches = list(matches)
    rows, skipped = _finished(matches)
    teams = {}
    for row in rows:
        _, _, hid, hn, aid, an, *_ = row
        teams[hid] = hn; teams[aid] = an
    reports = {}
    for ident, name in teams.items():
        team_rows = [r for r in rows if r[2] == ident or r[4] == ident]
        home_rows = [r for r in team_rows if r[2] == ident]
        away_rows = [r for r in team_rows if r[4] == ident]
        reports[ident] = {
            "team_id":ident,"team":name,
            "overall":_summary(team_rows, ident),
            "last_5":_summary(team_rows, ident, 5),
            "last_10":_summary(team_rows, ident, 10),
            "home":_summary(home_rows, ident),
            "away":_summary(away_rows, ident),
            "indicators":{
                "attack_goals_per_match":_summary(team_rows,ident)["goals_per_match"],
                "defense_conceded_per_match":_summary(team_rows,ident)["conceded_per_match"],
                "scoring_rate_pct":round(100*_summary(team_rows,ident)["scoring_matches"]/len(team_rows),1) if team_rows else None,
                "clean_sheet_rate_pct":round(100*_summary(team_rows,ident)["clean_sheets"]/len(team_rows),1) if team_rows else None
            }
        }
    h2h = defaultdict(list)
    for row in rows:
        _, match, hid, hn, aid, an, hs, aws = row
        key = tuple(sorted((hid, aid)))
        h2h[key].append({"match_id":match.get("id"),"date":match.get("date") or match.get("utcDate"),
                         "home_team":hn,"away_team":an,"home_score":hs,"away_score":aws,
                         "winner":hid if hs > aws else aid if aws > hs else None,
                         "draw":hs == aws,"source":match.get("source")})
    pair_reports = []
    for (a,b), games in sorted(h2h.items()):
        a_wins = b_wins = draws = 0
        for game in games:
            if game["draw"]: draws += 1
            elif game["winner"] == a: a_wins += 1
            else: b_wins += 1
        pair_reports.append({"team_ids":[a,b],"matches":games,
                             "summary":{"team_a_wins":a_wins,"team_b_wins":b_wins,"draws":draws}})
    players = defaultdict(lambda:{"appearances":set(),"goals":0,"assists":0,"yellow_cards":0,"red_cards":0,"teams":set()})
    for _, match, *_ in rows:
        mid = str(match.get("id") or "")
        for event in match.get("events",[]) if isinstance(match.get("events"),list) else []:
            if not isinstance(event,dict): continue
            typ = str(event.get("type","")).upper()
            player = event.get("player")
            if isinstance(player,dict): player = player.get("name") or player.get("id")
            if not player: continue
            p = players[str(player)]
            if mid: p["appearances"].add(mid)
            if event.get("team"): p["teams"].add(str(event["team"]))
            if typ in {"GOAL","PENALTY","PENALTY_GOAL","OWN_GOAL"}: p["goals"] += 1
            elif typ in {"ASSIST"}: p["assists"] += 1
            elif typ in {"YELLOW_CARD","YELLOW"}: p["yellow_cards"] += 1
            elif typ in {"RED_CARD","RED"}: p["red_cards"] += 1
    player_rows = [{"player":name,"matches_with_events":len(p["appearances"]),"goals":p["goals"],
                    "assists":p["assists"],"yellow_cards":p["yellow_cards"],
                    "red_cards":p["red_cards"],"teams":sorted(p["teams"])}
                   for name,p in players.items()]
    player_rows.sort(key=lambda p:(-p["goals"],-p["assists"],p["player"].casefold()))
    selected = reports.get(str(team_id)) if team_id is not None else None
    return {"matches_received":len(matches),"finished_matches_analyzed":len(rows),
            "matches_skipped":skipped,"teams":reports,"head_to_head":pair_reports,
            "player_performance":player_rows,"selected_team":selected,
            "methodology":{"recent_windows":"Last 5 and 10 finished matches in input order",
                           "venue_splits":"Home and away fixtures analyzed separately",
                           "strength_indicators":"Descriptive rates from supplied finished matches; not ratings or predictions",
                           "player_metrics":"Derived only from supplied match events",
                           "own_goal_handling":"Own goals counted as goal events for the named player; source attribution should be checked",
                           "predictions":False}}
