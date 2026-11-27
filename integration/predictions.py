"""Transparent football match probabilities from stored completed fixtures.

This is a small-sample statistical baseline, not a betting model. It uses only
completed, valid historical scores and never treats demo fixtures as evidence.
"""
from __future__ import annotations

from collections import defaultdict
from math import exp, factorial, log


COMPLETED = {"FT", "AET", "PEN"}


def _valid_score(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def clean_fixtures(fixtures, league_id=None):
    """Return valid completed fixtures in chronological order."""
    cleaned = []
    for row in fixtures:
        status = str(row.get("status") or "").upper()
        if str(row.get("source") or "").casefold() == "demo" or row.get("demo") is True:
            continue
        hs, aws = row.get("home_score"), row.get("away_score")
        home, away = row.get("home_id"), row.get("away_id")
        if status not in COMPLETED or not _valid_score(hs) or not _valid_score(aws):
            continue
        if not home or not away or str(home) == str(away):
            continue
        if league_id is not None and str(row.get("league_id") or "") != str(league_id):
            continue
        item = dict(row)
        item["home_id"], item["away_id"] = str(home), str(away)
        cleaned.append(item)
    cleaned.sort(key=lambda x: (str(x.get("kickoff") or ""), str(x.get("id") or "")))
    return cleaned


def _poisson(lam, maximum=10):
    values = [exp(-lam) * lam**k / factorial(k) for k in range(maximum + 1)]
    total = sum(values)
    return [x / total for x in values]


def _fit(fixtures, home_id, away_id, prior_matches=5):
    rows = clean_fixtures(fixtures)
    if len(rows) < 6:
        raise ValueError("At least 6 valid completed matches in the selected competition are required.")
    home_mean = sum(r["home_score"] for r in rows) / len(rows)
    away_mean = sum(r["away_score"] for r in rows) / len(rows)
    if home_mean <= 0 or away_mean <= 0:
        raise ValueError("Historical scoring baseline is insufficient to estimate goal probabilities.")

    # Each team's home and away records are pooled; league means act as a
    # stabilising prior so a handful of results cannot dominate the estimate.
    team = defaultdict(lambda: {"played": 0, "gf": 0, "ga": 0})
    for r in rows:
        h, a = team[r["home_id"]], team[r["away_id"]]
        h["played"] += 1; h["gf"] += r["home_score"]; h["ga"] += r["away_score"]
        a["played"] += 1; a["gf"] += r["away_score"]; a["ga"] += r["home_score"]

    if team[str(home_id)]["played"] < 2 or team[str(away_id)]["played"] < 2:
        raise ValueError("Each selected team needs at least 2 valid historical matches in this competition.")

    league_for = (home_mean + away_mean) / 2
    def strengths(team_id):
        stats = team[str(team_id)]
        n = stats["played"]
        attack_rate = (stats["gf"] + prior_matches * league_for) / (n + prior_matches)
        concede_rate = (stats["ga"] + prior_matches * league_for) / (n + prior_matches)
        return attack_rate / league_for, concede_rate / league_for

    home_attack, home_weakness = strengths(home_id)
    away_attack, away_weakness = strengths(away_id)
    exp_home = max(0.15, min(4.5, home_mean * home_attack * away_weakness))
    exp_away = max(0.15, min(4.5, away_mean * away_attack * home_weakness))
    return rows, exp_home, exp_away, team


def predict_match(fixtures, home_id, away_id, league_id=None):
    if not home_id or not away_id or str(home_id) == str(away_id):
        raise ValueError("Distinct home_id and away_id values are required.")
    rows = clean_fixtures(fixtures, league_id)
    _, lam_home, lam_away, team_stats = _fit(rows, home_id, away_id)
    hp, ap = _poisson(lam_home), _poisson(lam_away)
    home_win = draw = away_win = 0.0
    over = {1.5: 0.0, 2.5: 0.0, 3.5: 0.0}
    btts = 0.0
    for h, ph in enumerate(hp):
        for a, pa in enumerate(ap):
            probability = ph * pa
            if h > a: home_win += probability
            elif h == a: draw += probability
            else: away_win += probability
            if h + a > 1: over[1.5] += probability
            if h + a > 2: over[2.5] += probability
            if h + a > 3: over[3.5] += probability
            if h > 0 and a > 0: btts += probability
    total = home_win + draw + away_win
    home_win, draw, away_win = (x / total for x in (home_win, draw, away_win))
    sample = len(rows)
    home_n, away_n = team_stats[str(home_id)]["played"], team_stats[str(away_id)]["played"]
    confidence = "high" if sample >= 60 and min(home_n, away_n) >= 10 else (
        "medium" if sample >= 25 and min(home_n, away_n) >= 5 else "low")
    pct = lambda value: round(value * 100, 2)
    return {
        "fixture": {"home_id": str(home_id), "away_id": str(away_id), "league_id": league_id},
        "probabilities": {
            "home_win": pct(home_win), "draw": pct(draw), "away_win": pct(away_win),
            "over_1_5_goals": pct(over[1.5]), "over_2_5_goals": pct(over[2.5]),
            "over_3_5_goals": pct(over[3.5]), "both_teams_to_score": pct(btts),
        },
        "expected_goals": {"home": round(lam_home, 3), "away": round(lam_away, 3),
                           "total": round(lam_home + lam_away, 3)},
        "evidence": {"completed_matches": sample, "home_team_matches": home_n,
                     "away_team_matches": away_n, "confidence": confidence,
                     "competition_filter": league_id},
        "methodology": "Independent Poisson goal model with competition home/away scoring baselines and team attack/defence rates shrunk toward the competition mean. Probabilities are estimates, not facts or betting advice.",
        "limitations": ["Uses only locally stored completed scores.", "Does not model lineups, injuries, suspensions, weather, odds or tactical changes.",
                        "Small samples produce low confidence; demo records are excluded by the API data query."],
    }


def evaluate_walk_forward(fixtures, league_id=None, minimum_training_matches=12):
    """Chronological holdout: each test prediction uses only earlier fixtures."""
    minimum_training_matches = max(6, min(int(minimum_training_matches), 5000))
    rows = clean_fixtures(fixtures, league_id)
    outcomes = []
    skipped = 0
    for index in range(minimum_training_matches, len(rows)):
        historical, target = rows[:index], rows[index]
        try:
            result = predict_match(historical, target["home_id"], target["away_id"])
        except ValueError:
            skipped += 1
            continue
        actual = ("home_win" if target["home_score"] > target["away_score"] else
                  "away_win" if target["home_score"] < target["away_score"] else "draw")
        probs = result["probabilities"]
        vector = [probs["home_win"] / 100, probs["draw"] / 100, probs["away_win"] / 100]
        actual_index = {"home_win": 0, "draw": 1, "away_win": 2}[actual]
        brier = sum((v - (1.0 if i == actual_index else 0.0)) ** 2 for i, v in enumerate(vector))
        logloss = -log(max(1e-12, vector[actual_index]))
        predicted = ("home_win" if vector[0] >= max(vector[1:]) else
                     "draw" if vector[1] >= vector[2] else "away_win")
        outcomes.append({"brier": brier, "log_loss": logloss, "correct": predicted == actual})
    n = len(outcomes)
    return {
        "evaluation": "chronological_walk_forward",
        "league_id": league_id,
        "training_minimum": minimum_training_matches,
        "test_predictions": n,
        "skipped_predictions": skipped,
        "metrics": ({"multiclass_brier_score": round(sum(x["brier"] for x in outcomes) / n, 4),
                     "log_loss": round(sum(x["log_loss"] for x in outcomes) / n, 4),
                     "accuracy": round(sum(x["correct"] for x in outcomes) / n * 100, 2)}
                    if n else None),
        "methodology": "Each historical test fixture is predicted using only fixtures earlier in chronological order; no future results are included in its training set.",
        "warning": "Metrics are meaningful only with a sufficiently large, representative, non-demo history. They are not a guarantee of future performance.",
    }
