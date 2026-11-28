"""Phase 5: Elo model, honest model comparison, shared leaderboards,
and scouting derivation from stored lineups/events."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.elo import (compute_elo, elo_probabilities, expected_score,
                             predict_elo)
from services.api.predictions import evaluate_models, evaluate_walk_forward
from services.api.player_leaderboards import top_assists, top_scorers


def fixture(fid, home, away, hs, aws, day, source="feed", status="FT"):
    return {"id": str(fid), "league_id": "lg", "home_id": home,
            "away_id": away, "home_score": hs, "away_score": aws,
            "status": status, "kickoff": f"2025-01-{day:02d}",
            "source": source}


class EloMathTests(unittest.TestCase):
    def test_expected_score_even_teams_no_home_edge(self):
        self.assertAlmostEqual(expected_score(1500, 1500, 0), 0.5)

    def test_single_win_moves_ratings_by_k_times_surprise(self):
        rows = [fixture(1, "A", "B", 2, 0, 1)]
        table = compute_elo(rows, home_advantage=60)
        ratings = {x["team_id"]: x["rating"] for x in table["items"]}
        expected = expected_score(1500, 1500, 60)
        self.assertAlmostEqual(ratings["A"], round(1500 + 20 * (1 - expected), 1))
        self.assertAlmostEqual(ratings["B"], round(1500 - 20 * (1 - expected), 1))
        self.assertEqual(table["matches_counted"], 1)
        self.assertEqual(table["as_of"], "2025-01-01")

    def test_draw_between_equals_without_home_edge_is_neutral(self):
        rows = [fixture(1, "A", "B", 1, 1, 1)]
        table = compute_elo(rows, home_advantage=0)
        ratings = {x["team_id"]: x["rating"] for x in table["items"]}
        self.assertEqual(ratings, {"A": 1500.0, "B": 1500.0})
        self.assertEqual(table["draw_rate"], 1.0)

    def test_probabilities_sum_to_one_and_preserve_expected_score(self):
        probs = elo_probabilities(1650, 1450, 0.25)
        self.assertAlmostEqual(sum(probs.values()), 1.0, places=9)
        self.assertAlmostEqual(probs["home_win"] + probs["draw"] / 2,
                               expected_score(1650, 1450), places=6)
        self.assertGreater(probs["home_win"], probs["away_win"])

    def test_demo_and_unfinished_fixtures_are_excluded(self):
        rows = [fixture(1, "A", "B", 2, 0, 1),
                fixture(2, "A", "B", 5, 0, 2, source="demo"),
                fixture(3, "B", "A", None, None, 3, status="NS")]
        self.assertEqual(compute_elo(rows)["matches_counted"], 1)

    def test_predict_elo_percentages(self):
        rows = [fixture(i, "A", "B", 3, 0, i + 1) for i in range(4)]
        result = predict_elo(rows, "A", "B", "lg")
        probs = result["probabilities"]
        self.assertAlmostEqual(probs["home_win"] + probs["draw"]
                               + probs["away_win"], 100, places=1)
        self.assertGreater(result["ratings"]["home"], result["ratings"]["away"])


class ModelComparisonTests(unittest.TestCase):
    def setUp(self):
        teams = ["A", "B", "C", "D"]
        scores = [(2, 0), (1, 1), (0, 1), (3, 1), (2, 2), (1, 0),
                  (0, 0), (2, 1), (1, 2), (3, 0), (0, 2), (2, 3),
                  (1, 0), (2, 1), (1, 1), (3, 2), (0, 1), (2, 0),
                  (1, 2), (2, 2), (3, 1), (0, 0), (2, 1), (1, 0)]
        self.fixtures = []
        for i, (hs, aws) in enumerate(scores):
            self.fixtures.append(fixture(i, teams[i % 4], teams[(i + 1) % 4],
                                         hs, aws, (i % 28) + 1))
            self.fixtures[-1]["kickoff"] = f"2025-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}"

    def test_all_models_share_the_poisson_test_set(self):
        comparison = evaluate_models(self.fixtures, "lg", 12)
        reference = evaluate_walk_forward(self.fixtures, "lg", 12)
        self.assertEqual(comparison["test_predictions"],
                         reference["test_predictions"])
        self.assertEqual(set(comparison["models"]),
                         {"poisson", "elo", "league_frequency", "home_win_prior"})
        for model in comparison["models"].values():
            self.assertIsNotNone(model["metrics"])
            self.assertIn("multiclass_brier_score", model["metrics"])
            self.assertIn("log_loss", model["metrics"])
            self.assertIn("accuracy", model["metrics"])

    def test_poisson_metrics_match_the_reference_evaluator(self):
        comparison = evaluate_models(self.fixtures, "lg", 12)
        reference = evaluate_walk_forward(self.fixtures, "lg", 12)
        self.assertEqual(comparison["models"]["poisson"]["metrics"],
                         reference["metrics"])


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.events = [
            {"player": "Scorer", "type": "goal", "team": "X", "match_id": "m1",
             "assist": "Maker"},
            {"player": "Scorer", "type": "penalty_goal", "team": "X",
             "match_id": "m2"},
            {"player": "Scorer", "type": "own_goal", "team": "X",
             "match_id": "m3"},
            {"player": "Other", "type": "goal", "team": "Y", "match_id": "m1",
             "assist": "Maker"},
            {"player": "Maker", "type": "assist", "team": "X",
             "match_id": "m9"},
        ]

    def test_scorers_count_goals_and_penalties_but_not_own_goals(self):
        board = top_scorers(self.events, 20)
        self.assertEqual(board["items"][0]["player"], "Scorer")
        self.assertEqual(board["items"][0]["goals"], 2)
        self.assertEqual(board["items"][0]["matches"], 2)

    def test_assists_come_only_from_recorded_assist_on_goal_events(self):
        board = top_assists(self.events, 20)
        self.assertEqual(len(board["items"]), 1)
        self.assertEqual(board["items"][0]["player"], "Maker")
        self.assertEqual(board["items"][0]["assists"], 2)


if __name__ == "__main__":
    unittest.main()
