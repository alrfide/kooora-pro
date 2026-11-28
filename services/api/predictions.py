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


def _prefix_probabilities(count, sum_home, sum_away, home_stats, away_stats):
    """1X2 percentages for a target match from prefix aggregates.

    Reproduces, in O(1), exactly the numbers ``predict_match`` produces
    for the same historical prefix: ``_fit`` over the prefix derives
    league means from the prefix sums and team attack/defence rates from
    the prefix per-team played/GF/GA totals (all integers, so the
    aggregates are exact), then the independent-Poisson grid is
    normalised and rounded to percentages the same way. Raises
    ValueError under the same conditions ``_fit`` does (insufficient
    scoring baseline, or either team below 2 played matches).
    """
    if count < 6:
        raise ValueError("At least 6 valid completed matches in the selected competition are required.")
    home_mean = sum_home / count
    away_mean = sum_away / count
    if home_mean <= 0 or away_mean <= 0:
        raise ValueError("Historical scoring baseline is insufficient to estimate goal probabilities.")
    if home_stats[0] < 2 or away_stats[0] < 2:
        raise ValueError("Each selected team needs at least 2 valid historical matches in this competition.")
    league_for = (home_mean + away_mean) / 2
    prior_matches = 5

    def strengths(stats):
        n = stats[0]
        attack_rate = (stats[1] + prior_matches * league_for) / (n + prior_matches)
        concede_rate = (stats[2] + prior_matches * league_for) / (n + prior_matches)
        return attack_rate / league_for, concede_rate / league_for

    home_attack, home_weakness = strengths(home_stats)
    away_attack, away_weakness = strengths(away_stats)
    lam_home = max(0.15, min(4.5, home_mean * home_attack * away_weakness))
    lam_away = max(0.15, min(4.5, away_mean * away_attack * home_weakness))
    hp, ap = _poisson(lam_home), _poisson(lam_away)
    home_win = draw = away_win = 0.0
    for h, ph in enumerate(hp):
        for a, pa in enumerate(ap):
            probability = ph * pa
            if h > a: home_win += probability
            elif h == a: draw += probability
            else: away_win += probability
    total = home_win + draw + away_win
    pct = lambda value: round(value / total * 100, 2)
    return {"home_win": pct(home_win), "draw": pct(draw), "away_win": pct(away_win)}


def evaluate_walk_forward(fixtures, league_id=None, minimum_training_matches=12):
    """Chronological holdout: each test prediction uses only earlier fixtures.

    Runs in O(n): the historical prefix each test prediction is allowed
    to see is maintained as running aggregates (league score sums and
    per-team played/GF/GA) instead of re-fitting the model from scratch
    for every test fixture, which made the evaluation O(n^2) and — once
    seasons of history were imported — slower than any HTTP timeout.
    The metrics are numerically identical to the re-fit version (the
    test suite pins them against a reference implementation).
    """
    minimum_training_matches = max(6, min(int(minimum_training_matches), 5000))
    rows = clean_fixtures(fixtures, league_id)
    outcomes = []
    skipped = 0
    # Aggregates over rows[:index]: league score sums + per-team totals.
    team = defaultdict(lambda: [0, 0, 0])  # id -> [played, gf, ga]
    sum_home = sum_away = 0

    def absorb(row):
        nonlocal sum_home, sum_away
        sum_home += row["home_score"]; sum_away += row["away_score"]
        home, away = team[row["home_id"]], team[row["away_id"]]
        home[0] += 1; home[1] += row["home_score"]; home[2] += row["away_score"]
        away[0] += 1; away[1] += row["away_score"]; away[2] += row["home_score"]

    for row in rows[:minimum_training_matches]:
        absorb(row)
    for index in range(minimum_training_matches, len(rows)):
        target = rows[index]
        try:
            probs = _prefix_probabilities(
                index, sum_home, sum_away,
                team[target["home_id"]], team[target["away_id"]])
        except ValueError:
            skipped += 1
            absorb(target)
            continue
        actual = ("home_win" if target["home_score"] > target["away_score"] else
                  "away_win" if target["home_score"] < target["away_score"] else "draw")
        vector = [probs["home_win"] / 100, probs["draw"] / 100, probs["away_win"] / 100]
        actual_index = {"home_win": 0, "draw": 1, "away_win": 2}[actual]
        brier = sum((v - (1.0 if i == actual_index else 0.0)) ** 2 for i, v in enumerate(vector))
        logloss = -log(max(1e-12, vector[actual_index]))
        predicted = ("home_win" if vector[0] >= max(vector[1:]) else
                     "draw" if vector[1] >= vector[2] else "away_win")
        outcomes.append({"brier": brier, "log_loss": logloss, "correct": predicted == actual})
        absorb(target)
    n = len(outcomes)
    return {
        "evaluation": "chronological_walk_forward",
        "league_id": league_id,
        "training_minimum": minimum_training_matches,
        "test_predictions": n,
        "skipped_predictions": skipped,
        "metrics": _summarise(outcomes),
        "methodology": "Each historical test fixture is predicted using only fixtures earlier in chronological order; no future results are included in its training set.",
        "warning": "Metrics are meaningful only with a sufficiently large, representative, non-demo history. They are not a guarantee of future performance.",
    }


def _summarise(outcomes):
    n = len(outcomes)
    if not n:
        return None
    return {"multiclass_brier_score": round(sum(x["brier"] for x in outcomes) / n, 4),
            "log_loss": round(sum(x["log_loss"] for x in outcomes) / n, 4),
            "accuracy": round(sum(x["correct"] for x in outcomes) / n * 100, 2)}


def _score(vector, actual_index):
    brier = sum((v - (1.0 if i == actual_index else 0.0)) ** 2
                for i, v in enumerate(vector))
    logloss = -log(max(1e-12, vector[actual_index]))
    predicted = max(range(3), key=lambda i: vector[i])
    return {"brier": brier, "log_loss": logloss,
            "correct": predicted == actual_index}


def evaluate_models(fixtures, league_id=None, minimum_training_matches=12):
    """Walk-forward comparison: Poisson vs Elo vs two naive baselines.

    Every model is scored on exactly the same test fixtures — those the
    Poisson model can legally predict from their chronological prefix
    (the strictest gate) — and every model's state is updated only
    *after* it has predicted a fixture, so no model sees the future.
    The baselines are deliberately naive reference points:

    - ``league_frequency``: the prefix's own outcome frequencies
      (add-one smoothed);
    - ``home_win_prior``: the prefix's home-win frequency assigned to
      the home team, the remaining probability split evenly between
      draw and away win.

    All four are reported side by side with identical metrics; the
    numbers are whatever they are — a model that loses, loses here.
    """
    from services.api.elo import (INITIAL_RATING, elo_probabilities,
                                 expected_score, K_FACTOR, HOME_ADVANTAGE)
    minimum_training_matches = max(6, min(int(minimum_training_matches), 5000))
    rows = clean_fixtures(fixtures, league_id)
    models = ("poisson", "elo", "league_frequency", "home_win_prior")
    outcomes = {name: [] for name in models}
    skipped = 0
    team = defaultdict(lambda: [0, 0, 0])
    sum_home = sum_away = 0
    elo_ratings = {}
    outcome_counts = [0, 0, 0]  # home, draw, away over the prefix

    def absorb(row):
        nonlocal sum_home, sum_away
        sum_home += row["home_score"]; sum_away += row["away_score"]
        home, away = team[row["home_id"]], team[row["away_id"]]
        home[0] += 1; home[1] += row["home_score"]; home[2] += row["away_score"]
        away[0] += 1; away[1] += row["away_score"]; away[2] += row["home_score"]
        rating_home = elo_ratings.setdefault(row["home_id"], INITIAL_RATING)
        rating_away = elo_ratings.setdefault(row["away_id"], INITIAL_RATING)
        expected = expected_score(rating_home, rating_away, HOME_ADVANTAGE)
        actual = (1.0 if row["home_score"] > row["away_score"] else
                  0.5 if row["home_score"] == row["away_score"] else 0.0)
        delta = K_FACTOR * (actual - expected)
        elo_ratings[row["home_id"]] = rating_home + delta
        elo_ratings[row["away_id"]] = rating_away - delta
        outcome_counts[0 if actual == 1.0 else 1 if actual == 0.5 else 2] += 1

    for row in rows[:minimum_training_matches]:
        absorb(row)
    for index in range(minimum_training_matches, len(rows)):
        target = rows[index]
        try:
            poisson = _prefix_probabilities(
                index, sum_home, sum_away,
                team[target["home_id"]], team[target["away_id"]])
        except ValueError:
            skipped += 1
            absorb(target)
            continue
        actual_index = (0 if target["home_score"] > target["away_score"] else
                        2 if target["home_score"] < target["away_score"] else 1)
        prefix_draw_rate = outcome_counts[1] / index if index else 0.0
        elo = elo_probabilities(
            elo_ratings.get(target["home_id"], INITIAL_RATING),
            elo_ratings.get(target["away_id"], INITIAL_RATING),
            prefix_draw_rate)
        smoothed = [(count + 1) / (index + 3) for count in outcome_counts]
        home_prior_home = smoothed[0]
        vectors = {
            "poisson": [poisson["home_win"] / 100, poisson["draw"] / 100,
                        poisson["away_win"] / 100],
            "elo": [elo["home_win"], elo["draw"], elo["away_win"]],
            "league_frequency": smoothed,
            "home_win_prior": [home_prior_home, (1 - home_prior_home) / 2,
                               (1 - home_prior_home) / 2],
        }
        for name in models:
            outcomes[name].append(_score(vectors[name], actual_index))
        absorb(target)
    n = len(outcomes["poisson"])
    return {
        "evaluation": "chronological_walk_forward_model_comparison",
        "league_id": league_id,
        "training_minimum": minimum_training_matches,
        "test_predictions": n,
        "skipped_predictions": skipped,
        "test_set": "identical for every model: fixtures the Poisson model "
                    "could predict from their chronological prefix",
        "models": {
            "poisson": {"metrics": _summarise(outcomes["poisson"]),
                        "description": "Independent Poisson goal model (attack/defence strengths shrunk to league means)."},
            "elo": {"metrics": _summarise(outcomes["elo"]),
                    "description": "Elo expected score (K=20, home advantage +60) split around the prefix draw frequency."},
            "league_frequency": {"metrics": _summarise(outcomes["league_frequency"]),
                                 "description": "Naive baseline: the prefix's own outcome frequencies, add-one smoothed."},
            "home_win_prior": {"metrics": _summarise(outcomes["home_win_prior"]),
                               "description": "Naive baseline: prefix home-win frequency on the home team, remainder split evenly."},
        },
        "metrics": _summarise(outcomes["poisson"]),
        "methodology": "Each test fixture is predicted by every model using only fixtures earlier in chronological order; model state updates happen after prediction. Same fixtures, same metrics, no selective reporting.",
        "warning": "Metrics are meaningful only with a sufficiently large, representative, non-demo history. They are not a guarantee of future performance.",
    }
