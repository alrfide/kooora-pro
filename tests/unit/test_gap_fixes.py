"""Gap fixes after the Phases 2+3 deployment verification.

GAP 3: /api/predictions/evaluate timed out (>90 s) once seasons of
history were imported — evaluate_walk_forward re-fit the model from
scratch for every test fixture (O(n^2)). It now maintains the prefix
as running aggregates (O(n)). These tests pin (a) numerical identity
with the original re-fit algorithm, (b) production-scale timing, and
(c) the engine cache contract the gateway uses for the endpoint
('evaluation' domain, 6 h TTL, invalidated when new results land).
"""
import random
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.predictions import evaluate_walk_forward, predict_match
from services.api.engine import FreeSportsDataEngine, DomainCache
from services.api.engine.cache_policy import ttl_for


def _synthetic(n, teams=14, seed=11):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        home, away = rng.sample(range(teams), 2)
        rows.append({
            "id": f"m{i}", "league_id": "L1",
            "home_id": f"t{home}", "away_id": f"t{away}",
            "kickoff": f"2024-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}T20:00:00Z",
            "status": "FT", "home_score": rng.randint(0, 4),
            "away_score": rng.randint(0, 4), "source": "espn",
        })
    rows.sort(key=lambda r: (r["kickoff"], r["id"]))
    return rows


def _reference_evaluate(fixtures, minimum=12):
    """The original O(n^2) algorithm, kept here as the ground truth."""
    from services.api.predictions import clean_fixtures
    from math import log
    rows = clean_fixtures(fixtures)
    outcomes, skipped = [], 0
    for index in range(minimum, len(rows)):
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
        ai = {"home_win": 0, "draw": 1, "away_win": 2}[actual]
        outcomes.append({
            "brier": sum((v - (1.0 if i == ai else 0.0)) ** 2 for i, v in enumerate(vector)),
            "log_loss": -log(max(1e-12, vector[ai])),
            "correct": (("home_win" if vector[0] >= max(vector[1:]) else
                         "draw" if vector[1] >= vector[2] else "away_win") == actual),
        })
    n = len(outcomes)
    return {"test_predictions": n, "skipped_predictions": skipped,
            "metrics": ({"multiclass_brier_score": round(sum(x["brier"] for x in outcomes) / n, 4),
                         "log_loss": round(sum(x["log_loss"] for x in outcomes) / n, 4),
                         "accuracy": round(sum(x["correct"] for x in outcomes) / n * 100, 2)}
                        if n else None)}


class WalkForwardEquivalenceTests(unittest.TestCase):
    def test_matches_reference_refit_implementation(self):
        rows = _synthetic(140)
        expected = _reference_evaluate(rows, 12)
        got = evaluate_walk_forward(rows, None, 12)
        self.assertEqual(got["test_predictions"], expected["test_predictions"])
        self.assertEqual(got["skipped_predictions"], expected["skipped_predictions"])
        self.assertEqual(got["metrics"], expected["metrics"])

    def test_matches_reference_with_other_minimum(self):
        rows = _synthetic(200)
        expected = _reference_evaluate(rows, 40)
        got = evaluate_walk_forward(rows, None, 40)
        self.assertEqual(got["metrics"], expected["metrics"])
        self.assertEqual(got["test_predictions"], expected["test_predictions"])


class WalkForwardScaleTests(unittest.TestCase):
    def test_production_scale_history_evaluates_fast(self):
        rows = _synthetic(3000, teams=60)
        start = time.time()
        result = evaluate_walk_forward(rows, None, 12)
        elapsed = time.time() - start
        self.assertGreater(result["test_predictions"], 2000)
        self.assertIsNotNone(result["metrics"])
        # The O(n^2) version needed minutes at this scale; the O(n)
        # version is sub-second locally — 10 s is a generous ceiling
        # for slow CI/shared runners.
        self.assertLess(elapsed, 10.0)


class EvaluationCacheContractTests(unittest.TestCase):
    def test_evaluation_domain_ttl_is_six_hours(self):
        self.assertEqual(ttl_for("evaluation"), 21600.0)

    def test_engine_cache_roundtrip_and_results_invalidation(self):
        engine = FreeSportsDataEngine(cache=DomainCache())
        payload = {"test_predictions": 42, "metrics": {"log_loss": 1.0}}
        engine.cache.put("evaluation", "all:12:100:m99",
                         source="stored-history", payload=payload)
        entry = engine.cache.get_fresh("evaluation", "all:12:100:m99")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["payload"], payload)
        engine.note_results_changed()
        self.assertIsNone(engine.cache.get_fresh("evaluation", "all:12:100:m99"))


if __name__ == "__main__":
    unittest.main()
