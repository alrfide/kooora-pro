"""rank_teams merges spelling variants under the canonical club
(audit cycle 245).

Live symptom 2026-12-06: /api/stats/rankings?type=team&league=ger.1
&season=all returned 33 rows for ~23 clubs — the primary store's
teams table holds one row per spelling variant ('Bayern Munich'
from history, 'FC Bayern München' from the ESPN window), and
rank_teams aggregated by the raw stored id, so one club appeared
twice with split stats (Bayern 137 + 11 played, Hoffenheim and
Gladbach twice, 'Mainz' apart from '1. FSV Mainz 05'). The fix
(services/api/rankings.py + services/api/server.py): rank_teams
takes an optional resolve(name) -> (canonical_id, display_name)
and aggregates by the canonical id; the server builds the resolver
from the canonical catalogue (display names + aliases, keyed by
team_key). Without a resolver the behaviour is exactly the old one.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api.providers.identity import team_key  # noqa: E402
from services.api.rankings import rank_teams  # noqa: E402

CANONICAL = {
    "team:bayern-munich": ("Bayern Munich", ["FC Bayern München"]),
    "team:borussia-dortmund": ("Borussia Dortmund", []),
    "team:tsg-1899-hoffenheim": ("TSG 1899 Hoffenheim",
                                 ["TSG Hoffenheim"]),
}


def _resolver():
    by_key = {}
    for cid, (name, aliases) in CANONICAL.items():
        for n in [name] + aliases:
            by_key.setdefault(team_key(n), (cid, name))
    return lambda name: by_key.get(team_key(name))


def _match(mid, home, away, hs, aws, home_id, away_id):
    return {"home_id": home_id, "away_id": away_id, "home": home,
            "away": away, "status": "FT", "home_score": hs,
            "away_score": aws}


class RankTeamsResolveTests(unittest.TestCase):
    def test_spelling_variants_merge_under_canonical_id(self):
        matches = [
            _match("m1", "Bayern Munich", "Borussia Dortmund", 2, 1,
                   "team:bayern-munich", "team:borussia-dortmund"),
            _match("m2", "FC Bayern München", "Borussia Dortmund", 1, 1,
                   "team:fc-bayern-münchen", "team:borussia-dortmund"),
            _match("m3", "TSG Hoffenheim", "Bayern Munich", 0, 3,
                   "team:tsg-hoffenheim", "team:bayern-munich"),
        ]
        result = rank_teams(matches, resolve=_resolver())
        self.assertEqual(result["matches_counted"], 3)
        self.assertEqual(len(result["items"]), 3)
        bayern = next(r for r in result["items"]
                      if r["team_id"] == "team:bayern-munich")
        self.assertEqual(bayern["team"], "Bayern Munich")
        self.assertEqual(bayern["played"], 3)
        self.assertEqual(bayern["won"], 2)
        self.assertEqual(bayern["drawn"], 1)
        self.assertEqual(bayern["points"], 7)
        self.assertEqual(bayern["goals_for"], 6)
        hoffenheim = next(r for r in result["items"]
                          if r["team_id"] == "team:tsg-1899-hoffenheim")
        self.assertEqual(hoffenheim["team"], "TSG 1899 Hoffenheim")
        self.assertEqual(hoffenheim["played"], 1)

    def test_no_resolver_keeps_old_raw_id_behaviour(self):
        matches = [
            _match("m1", "Bayern Munich", "Borussia Dortmund", 2, 1,
                   "team:bayern-munich", "team:borussia-dortmund"),
            _match("m2", "FC Bayern München", "Borussia Dortmund", 1, 1,
                   "team:fc-bayern-münchen", "team:borussia-dortmund"),
        ]
        result = rank_teams(matches)
        self.assertEqual(len(result["items"]), 3)
        self.assertEqual(
            {r["team_id"] for r in result["items"]},
            {"team:bayern-munich", "team:fc-bayern-münchen",
             "team:borussia-dortmund"})


if __name__ == "__main__":
    unittest.main()
