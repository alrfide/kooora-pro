"""Player performance intelligence from explicitly linked, sourced records.

The engine never infers player identity from names. Records must carry the canonical
player_id (or be explicitly linked upstream) and retain source provenance.
"""
from __future__ import annotations
import json
from collections import defaultdict
from services.api.persistence import CanonicalStore

METRICS = ("minutes", "appearances", "starts", "goals", "assists",
           "yellow_cards", "red_cards")

def _nonnegative_int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0

def aggregate_player_records(player_id, records):
    """Aggregate normalized player-match/season records; deduplicate source records."""
    if not player_id:
        raise ValueError("player_id is required")
    seen = set()
    clean = []
    for index, raw in enumerate(records or []):
        # A record links by player_id or by canonical_player_id — the
        # two spellings of the same explicit link (audit cycle 30: the
        # readers matched canonical_player_id but the aggregator only
        # accepted player_id, so every canonically linked statistic was
        # silently dropped and scouting always read zero).
        if not isinstance(raw, dict) or str(raw.get("player_id") or raw.get("canonical_player_id") or "") != str(player_id):
            continue
        source = str(raw.get("source") or "unspecified")
        ref = str(raw.get("record_id") or raw.get("fixture_id") or index)
        key = (source, ref)
        if key in seen:
            continue
        seen.add(key)
        item = {k: _nonnegative_int(raw.get(k)) for k in METRICS}
        item.update({
            "player_id": str(player_id), "source": source, "record_id": ref,
            "fixture_id": str(raw.get("fixture_id") or ""),
            "played_at": str(raw.get("played_at") or ""),
            "season": str(raw.get("season") or "Unknown"),
            "competition": str(raw.get("competition") or "Unknown"),
            "team": str(raw.get("team") or ""),
        })
        if item["appearances"] == 0 and (item["minutes"] or any(item[k] for k in ("goals","assists","yellow_cards","red_cards"))):
            item["appearances"] = 1
        clean.append(item)

    def totals(rows):
        result = {key: sum(row[key] for row in rows) for key in METRICS}
        result["goal_contributions"] = result["goals"] + result["assists"]
        result["goals_per_90"] = round(result["goals"] * 90 / result["minutes"], 3) if result["minutes"] else None
        result["assists_per_90"] = round(result["assists"] * 90 / result["minutes"], 3) if result["minutes"] else None
        result["contributions_per_90"] = round(result["goal_contributions"] * 90 / result["minutes"], 3) if result["minutes"] else None
        return result

    by_season, by_comp = defaultdict(list), defaultdict(list)
    for row in clean:
        by_season[row["season"]].append(row)
        by_comp[row["competition"]].append(row)
    seasons = [{"season": key, **totals(rows)} for key, rows in by_season.items()]
    seasons.sort(key=lambda x: x["season"])
    competitions = [{"competition": key, **totals(rows)} for key, rows in by_comp.items()]
    competitions.sort(key=lambda x: x["competition"].casefold())
    # Compare adjacent season rates only when both have playing time.
    trend = []
    for previous, current in zip(seasons, seasons[1:]):
        a, b = previous["contributions_per_90"], current["contributions_per_90"]
        trend.append({"from_season": previous["season"], "to_season": current["season"],
                      "from_contributions_per_90": a, "to_contributions_per_90": b,
                      "direction": "up" if a is not None and b is not None and b > a else
                                   "down" if a is not None and b is not None and b < a else "stable_or_insufficient"})
    overall = totals(clean)
    # A transparent descriptive index, not a scouting verdict or prediction.
    overall["contribution_index"] = round(
        min(100, overall["contributions_per_90"] * 20) if overall["contributions_per_90"] is not None else 0, 1)
    sources = sorted({row["source"] for row in clean})
    return {"player_id": str(player_id), "sample_records": len(clean), "overall": overall,
            "seasons": seasons, "competitions": competitions, "development": trend,
            "provenance": {"sources": sources, "record_ids": [r["record_id"] for r in clean],
                           "identity_rule": "canonical player_id only; no name-based matching"},
            "limitations": ["Only supplied and explicitly linked records are included.",
                            "Season comparisons require comparable coverage and minutes.",
                            "Contribution index is descriptive, not an official rating or prediction."]}

def discover_talent(candidates, minimum_appearances=5, limit=25):
    """Rank supplied candidates by per-90 contributions with a visible sample gate."""
    minimum_appearances = max(1, min(int(minimum_appearances), 1000))
    limit = max(1, min(int(limit), 100))
    ranked = []
    for candidate in candidates or []:
        if not isinstance(candidate, dict): continue
        overall = candidate.get("overall") or {}
        apps = _nonnegative_int(overall.get("appearances"))
        rate = overall.get("contributions_per_90")
        if apps < minimum_appearances or not isinstance(rate, (int, float)): continue
        ranked.append({"player_id": candidate.get("player_id"), "player": candidate.get("player"),
                       "appearances": apps, "minutes": _nonnegative_int(overall.get("minutes")),
                       "goals": _nonnegative_int(overall.get("goals")),
                       "assists": _nonnegative_int(overall.get("assists")),
                       "contributions_per_90": round(float(rate), 3),
                       "sample_gate": minimum_appearances})
    ranked.sort(key=lambda x: (-x["contributions_per_90"], -x["minutes"], str(x["player"] or "").casefold()))
    return {"items": ranked[:limit], "minimum_appearances": minimum_appearances,
            "methodology": "Ranks supplied records by goals plus assists per 90; minimum appearance gate; no age or potential inferred.",
            "predictions": False}

class PlayerIntelligence:
    def __init__(self, database_path=None, *, backend=None, dsn=None):
        self.store = CanonicalStore(database_path, backend=backend, dsn=dsn)

    @staticmethod
    def _expand_statistics_row(row):
        """Yield (player_id, record) for every linked player in a row."""
        payload = json.loads(row["payload_json"])
        values = payload.get("players", []) if isinstance(payload.get("players"), list) else [payload]
        for index, value in enumerate(values):
            if not isinstance(value, dict):
                continue
            player_id = str(value.get("player_id") or value.get("canonical_player_id") or "")
            if not player_id:
                continue
            record = dict(value)
            record.setdefault("source", row["source"])
            record.setdefault("record_id", f'{row["external_id"]}:{index}')
            record.setdefault("fixture_id", payload.get("fixture_id"))
            record.setdefault("season", payload.get("season"))
            record.setdefault("competition", payload.get("competition"))
            record.setdefault("played_at", payload.get("played_at") or payload.get("date"))
            yield player_id, record

    def records_for_player(self, player_id):
        """Read statistics records through the configured persistence adapter.

        Egress guard (2026-12-11): the store prefilters payloads
        mentioning this player in SQL; the exact match below is
        unchanged. Previously every report pulled the whole
        statistics table across the wire."""
        return [record for pid, record in
                (pair for row in self.store.statistics_source_records(mention=str(player_id))
                 for pair in self._expand_statistics_row(row))
                if pid == str(player_id)]

    def talent_candidates(self, player_limit=500):
        """Bulk talent-board candidates in two reads, not 500 reports.

        Egress guard (2026-12-11): /api/hub/talent used to call
        report() for each of 500 players, and each report pulled the
        whole statistics table -- 500 full-table transfers per
        request. One catalogue read plus one statistics scan grouped
        in Python returns the identical candidates."""
        players = self.store.list_entities('player', player_limit)
        grouped = defaultdict(list)
        for row in self.store.statistics_source_records():
            for pid, record in self._expand_statistics_row(row):
                grouped[pid].append(record)
        candidates = []
        for player in players:
            report = aggregate_player_records(player['id'], grouped.get(player['id'], []))
            candidates.append({'player_id': player['id'], 'player': player['display_name'],
                               'overall': report['overall']})
        return candidates

    def report(self, player_id):
        player = self.store.get_entity("player", player_id)
        if not player: return None
        report = aggregate_player_records(player_id, self.records_for_player(player_id))
        report["player"] = player["display_name"]
        report["attributes"] = player["attributes"]
        return report

    def compare(self, first_id, second_id):
        if str(first_id) == str(second_id):
            raise ValueError("choose two different players")
        first, second = self.report(first_id), self.report(second_id)
        if first is None or second is None: return None
        metrics = ("appearances", "minutes", "goals", "assists", "goal_contributions",
                   "goals_per_90", "assists_per_90", "contributions_per_90")
        return {"players": [{"player_id": first_id, "player": first["player"],
                             "metrics": {k:first["overall"][k] for k in metrics},
                             "sample_records":first["sample_records"]},
                            {"player_id": second_id, "player": second["player"],
                             "metrics": {k:second["overall"][k] for k in metrics},
                             "sample_records":second["sample_records"]}],
                "note": "Comparison reflects only explicitly linked records and may have unequal coverage."}
