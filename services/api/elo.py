"""Chronological Elo ratings from stored completed fixtures.

Pure-stdlib implementation in the style of ``services.api.predictions``:
ratings are computed only from completed, non-demo fixtures already in
the local store (``predictions.clean_fixtures`` applies the same
exclusions), processed strictly in chronological order. Nothing is
inferred and nothing external is fetched.

Model (all parameters published in the payload):
- every team starts at ``INITIAL_RATING`` (1500);
- expected score for the home team is
  ``1 / (1 + 10 ** (-(rating_home - rating_away + HOME_ADVANTAGE) / 400))``
  with ``HOME_ADVANTAGE`` expressed in Elo points;
- after each match both ratings move by ``K_FACTOR * (actual - expected)``
  with actual 1 / 0.5 / 0 for win / draw / loss.

1X2 probabilities preserve the Elo expected score exactly: the draw
probability is the historical draw frequency of the supplied history,
shrunk toward zero as the expected score moves away from 0.5, and the
remaining probability mass is split so that
``P(home win) + P(draw) / 2 == expected score``.
"""
from __future__ import annotations

from collections import defaultdict

from services.api.predictions import clean_fixtures

INITIAL_RATING = 1500.0
K_FACTOR = 20.0
HOME_ADVANTAGE = 60.0
SCALE = 400.0

METHODOLOGY = (
    "Elo ratings updated chronologically from stored completed non-demo "
    "fixtures: K=20, initial rating 1500, home advantage +60 Elo points, "
    "standard logistic expectation over a 400-point scale. 1X2 "
    "probabilities split the Elo expected score around a draw "
    "probability taken from the history's own draw frequency, shrunk as "
    "the expected score moves away from 0.5."
)


def expected_score(rating_home, rating_away, home_advantage=HOME_ADVANTAGE):
    """Elo expected score (win=1, draw=0.5) for the home team."""
    diff = (float(rating_home) - float(rating_away) + home_advantage) / SCALE
    return 1.0 / (1.0 + 10.0 ** (-diff))


def elo_probabilities(rating_home, rating_away, draw_rate,
                      home_advantage=HOME_ADVANTAGE):
    """1X2 probabilities (fractions) from two Elo ratings.

    ``draw_rate`` is the reference draw frequency of the history the
    ratings were computed from (0..1). The returned probabilities sum
    to 1 and satisfy ``home + draw / 2 == expected_score(...)`` up to
    the clamping needed to keep every component inside [0, 1].
    """
    expected = expected_score(rating_home, rating_away, home_advantage)
    base_draw = min(0.45, max(0.0, float(draw_rate)))
    draw = base_draw * (1.0 - abs(2.0 * expected - 1.0))
    ceiling = 2.0 * min(expected, 1.0 - expected)
    draw = min(draw, ceiling * 0.98 if ceiling > 0 else 0.0)
    home = expected - draw / 2.0
    away = (1.0 - expected) - draw / 2.0
    total = home + draw + away
    if total <= 0:
        return {"home_win": expected, "draw": 0.0, "away_win": 1.0 - expected}
    return {"home_win": home / total, "draw": draw / total,
            "away_win": away / total}


def compute_elo(fixtures, league_id=None, k_factor=K_FACTOR,
                home_advantage=HOME_ADVANTAGE, initial=INITIAL_RATING):
    """Final Elo ratings per team from stored completed fixtures.

    Returns a payload with per-team rating, matches counted and the
    as-of date (kickoff of the last fixture consumed), plus the
    history's draw rate used by :func:`elo_probabilities`.
    """
    rows = clean_fixtures(fixtures, league_id)
    ratings = {}
    played = defaultdict(int)
    draws = 0
    for row in rows:
        home, away = row["home_id"], row["away_id"]
        rating_home = ratings.setdefault(home, float(initial))
        rating_away = ratings.setdefault(away, float(initial))
        expected = expected_score(rating_home, rating_away, home_advantage)
        if row["home_score"] > row["away_score"]:
            actual = 1.0
        elif row["home_score"] == row["away_score"]:
            actual = 0.5
            draws += 1
        else:
            actual = 0.0
        delta = k_factor * (actual - expected)
        ratings[home] = rating_home + delta
        ratings[away] = rating_away - delta
        played[home] += 1
        played[away] += 1
    items = [{"team_id": team_id, "rating": round(rating, 1),
              "matches": played[team_id]}
             for team_id, rating in ratings.items()]
    items.sort(key=lambda x: (-x["rating"], x["team_id"]))
    for position, item in enumerate(items, 1):
        item["rank"] = position
    return {
        "items": items,
        "teams": len(items),
        "matches_counted": len(rows),
        "draw_rate": round(draws / len(rows), 4) if rows else None,
        "as_of": str(rows[-1].get("kickoff") or "") if rows else None,
        "league_id": league_id,
        "parameters": {"initial_rating": initial, "k_factor": k_factor,
                       "home_advantage": home_advantage, "scale": SCALE},
        "methodology": METHODOLOGY,
        "source": "computed-from-stored-completed-fixtures",
        "provenance": "Ratings are computed locally from stored completed "
                      "non-demo fixtures only; no external rating feed is used.",
    }


def predict_elo(fixtures, home_id, away_id, league_id=None):
    """Elo 1X2 probabilities (percentages) for one pairing."""
    if not home_id or not away_id or str(home_id) == str(away_id):
        raise ValueError("Distinct home_id and away_id values are required.")
    table = compute_elo(fixtures, league_id)
    ratings = {item["team_id"]: item["rating"] for item in table["items"]}
    if table["matches_counted"] == 0:
        raise ValueError("No valid completed fixtures are stored for Elo ratings.")
    probs = elo_probabilities(ratings.get(str(home_id), INITIAL_RATING),
                              ratings.get(str(away_id), INITIAL_RATING),
                              table["draw_rate"] or 0.0)
    pct = lambda value: round(value * 100, 2)
    return {
        "fixture": {"home_id": str(home_id), "away_id": str(away_id),
                    "league_id": league_id},
        "probabilities": {"home_win": pct(probs["home_win"]),
                          "draw": pct(probs["draw"]),
                          "away_win": pct(probs["away_win"])},
        "ratings": {"home": ratings.get(str(home_id), INITIAL_RATING),
                    "away": ratings.get(str(away_id), INITIAL_RATING)},
        "evidence": {"completed_matches": table["matches_counted"],
                     "as_of": table["as_of"]},
        "methodology": METHODOLOGY,
    }
