"""Evidence-based scouting and squad intelligence from canonical player records.

Position labels and team membership come from canonical player attributes. Performance
scores use supplied statistics only; this module does not infer age, market value,
potential, injuries, or transfer availability.
"""
from __future__ import annotations
import hashlib
import threading
import time
from collections import Counter
from services.api.player_intelligence import PlayerIntelligence, aggregate_player_records

# Egress guard (2026-12-11): profiles() reads the whole catalogue
# snapshot (players + all statistics + up to 20k lineups + 20k
# events) and recommendations() called it twice per request; only
# /api/scouting/players had an endpoint cache, so similar/teams/
# recommendations re-transferred megabytes every call. Cache the
# derived list in-process for 300 s, keyed by the store identity
# plus its catalogue fingerprint, so any write invalidates at once.
_PROFILES_CACHE = {}
_PROFILES_LOCK = threading.RLock()
_PROFILES_TTL = 300

POSITION_GROUPS = {
    "goalkeeper": {"gk", "goalkeeper", "goal-keeper", "keeper"},
    "defender": {"cb", "lb", "rb", "lwb", "rwb", "defender", "centre-back", "center-back", "left-back", "right-back", "wing-back"},
    "midfielder": {"dm", "cdm", "cm", "am", "cam", "lm", "rm", "midfielder", "defensive-midfielder", "central-midfielder", "attacking-midfielder"},
    "forward": {"lw", "rw", "st", "cf", "ss", "forward", "attacker", "striker", "winger", "left-winger", "right-winger", "centre-forward", "center-forward"},
}
FORMATION_SLOTS = {
    "4-3-3": ["goalkeeper"] + ["defender"]*4 + ["midfielder"]*3 + ["forward"]*3,
    "4-4-2": ["goalkeeper"] + ["defender"]*4 + ["midfielder"]*4 + ["forward"]*2,
    "3-5-2": ["goalkeeper"] + ["defender"]*3 + ["midfielder"]*5 + ["forward"]*2,
    "4-2-3-1": ["goalkeeper"] + ["defender"]*4 + ["midfielder"]*5 + ["forward"],
}

def position_group(value):
    raw = str(value or "").strip().casefold().replace("_", "-").replace(" ", "-")
    for group, aliases in POSITION_GROUPS.items():
        if raw in aliases:
            return group
    return "unknown"

def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else 0

def player_profile(player, records):
    pid = str(player["id"])
    report = aggregate_player_records(pid, records)
    attrs = player.get("attributes") or {}
    position = attrs.get("position") or attrs.get("role") or attrs.get("playing_position")
    overall = report["overall"]
    appearances = overall["appearances"]
    minutes = overall["minutes"]
    # Transparent, comparable attacking output. No defensive rating is fabricated.
    attack_rate = overall["contributions_per_90"]
    sample_score = min(1.0, appearances / 10)
    profile = {
        "player_id": pid, "player": player.get("display_name") or player.get("name") or pid,
        "position": position, "position_group": position_group(position),
        "team_id": attrs.get("current_team_id") or attrs.get("team_id") or attrs.get("club_id"),
        "team": attrs.get("current_team") or attrs.get("team") or attrs.get("club"),
        "appearances": appearances, "minutes": minutes, "goals": overall["goals"],
        "assists": overall["assists"], "goal_contributions": overall["goal_contributions"],
        "contributions_per_90": attack_rate, "goals_per_90": overall["goals_per_90"],
        "assists_per_90": overall["assists_per_90"], "sample_score": round(sample_score, 2),
        "sources": report["provenance"]["sources"], "sample_records": report["sample_records"],
    }
    return profile

def compare_similar_players(profiles, player_id, limit=10):
    limit = max(1, min(int(limit), 50))
    target = next((p for p in profiles if str(p["player_id"]) == str(player_id)), None)
    if not target:
        return None
    peers = [p for p in profiles if p["player_id"] != target["player_id"]
             and target["position_group"] != "unknown"
             and p["position_group"] == target["position_group"]]
    peers.sort(key=lambda p: (-(p["contributions_per_90"] or -1),
                              -p["minutes"], str(p["player"]).casefold()))
    return {"target": target, "position_group": target["position_group"],
            "items": peers[:limit],
            "note": "Peers are grouped by supplied position labels; attacking output is not a complete positional performance model."}

def squad_needs(roster, minimum_by_group=None):
    minimum = {"goalkeeper": 2, "defender": 6, "midfielder": 5, "forward": 4}
    if minimum_by_group:
        for key, value in minimum_by_group.items():
            if key in minimum:
                minimum[key] = max(0, min(int(value), 30))
    counts = Counter(p["position_group"] for p in roster)
    needs = []
    for group in ("goalkeeper", "defender", "midfielder", "forward"):
        have, wanted = counts[group], minimum[group]
        needs.append({"position_group": group, "roster_count": have,
                      "target_count": wanted, "shortage": max(0, wanted-have),
                      "status": "shortage" if have < wanted else "covered"})
    return {"counts": dict(counts), "needs": needs,
            "unknown_position_count": counts["unknown"],
            "note": "Roster membership and positions are read from canonical player attributes; targets are configurable planning defaults, not facts."}

def build_lineup(roster, formation="4-3-3", minimum_appearances=1):
    if formation not in FORMATION_SLOTS:
        raise ValueError("formation must be one of: " + ", ".join(FORMATION_SLOTS))
    slots = FORMATION_SLOTS[formation]
    pool = [p for p in roster if p["position_group"] != "unknown"
            and p["appearances"] >= max(0, int(minimum_appearances))]
    chosen, used = [], set()
    for slot in slots:
        options = [p for p in pool if p["position_group"] == slot and p["player_id"] not in used]
        options.sort(key=lambda p: (-(p["contributions_per_90"] if p["contributions_per_90"] is not None else -1),
                                   -p["minutes"], str(p["player"]).casefold()))
        if options:
            pick = options[0]; used.add(pick["player_id"])
            chosen.append({"slot": slot, **pick})
        else:
            chosen.append({"slot": slot, "player_id": None, "player": None,
                           "position_group": slot, "status": "unfilled"})
    return {"formation": formation, "slots": chosen,
            "filled": sum(1 for x in chosen if x.get("player_id")),
            "unfilled": sum(1 for x in chosen if not x.get("player_id")),
            "methodology": "Selects the best available recorded attacking contributions per 90 within broad position groups; missing slots remain empty. This is a statistical draft, not a coach's tactical verdict."}

def recommend_players(roster, candidates, minimum_appearances=5, limit=20):
    needs = squad_needs(roster)
    gaps = {x["position_group"]: x["shortage"] for x in needs["needs"] if x["shortage"]}
    existing = {str(p["player_id"]) for p in roster}
    eligible = []
    for p in candidates:
        if str(p["player_id"]) in existing or p["position_group"] not in gaps:
            continue
        if p["appearances"] < max(1, int(minimum_appearances)):
            continue
        if p["contributions_per_90"] is None:
            continue
        eligible.append({**p, "recommendation_reason": "roster_position_shortage",
                         "team_need": p["position_group"], "sample_threshold": minimum_appearances})
    eligible.sort(key=lambda p: (-p["contributions_per_90"], -p["minutes"], str(p["player"]).casefold()))
    return {"items": eligible[:max(1, min(int(limit), 100))],
            "position_gaps": gaps,
            "methodology": "Candidates are ranked by recorded goals plus assists per 90, subject to a minimum appearance gate and a positional roster gap. No transfer availability, price, age, or willingness is inferred.",
            "predictions": False}

class ScoutingEngine:
    def __init__(self, database_path):
        self.intel = PlayerIntelligence(database_path)
        self.store = self.intel.store

    def profiles(self):
        identity = hashlib.sha256(
            f"{self.store.backend}:{self.store.path or ''}:"
            f"{hashlib.sha256((self.store.dsn or '').encode()).hexdigest()}"
            .encode()).hexdigest()
        try:
            fingerprint = self.store.catalogue_fingerprint()
        except Exception:
            fingerprint = None
        cache_key = (identity, fingerprint)
        now = time.time()
        with _PROFILES_LOCK:
            hit = _PROFILES_CACHE.get(cache_key)
            if hit and now - hit[0] < _PROFILES_TTL:
                return list(hit[1])
        result = self._profiles_uncached()
        with _PROFILES_LOCK:
            _PROFILES_CACHE.clear()
            _PROFILES_CACHE[cache_key] = (now, result)
        return list(result)

    def _profiles_uncached(self):
        records_by_player = {}
        # Read through the configured persistence adapter; identities remain explicit.
        import json
        # Audit cycle 247: one snapshot connection replaces three fresh
        # ones (catalogue + lineup + event reads); each fresh psycopg
        # connection to the Supabase pooler costs ~3s, and the cold
        # /api/scouting/players call measured 12.4-14.4s over five
        # cycles. Same rows as the separate reads -- see
        # CanonicalStore.scouting_snapshot.
        player_rows, statistic_rows, lineup_rows, event_rows = \
            self.store.scouting_snapshot()
        for row in statistic_rows:
            source, external_id, raw = row["source"], row["external_id"], row["payload_json"]
            payload = json.loads(raw)
            values = payload.get("players", []) if isinstance(payload.get("players"), list) else [payload]
            for idx, value in enumerate(values):
                if not isinstance(value, dict): continue
                pid = str(value.get("player_id") or value.get("canonical_player_id") or "")
                if not pid: continue
                item = dict(value)
                item.setdefault("source", source)
                item.setdefault("record_id", f"{external_id}:{idx}")
                item.setdefault("fixture_id", payload.get("fixture_id"))
                item.setdefault("season", payload.get("season"))
                item.setdefault("competition", payload.get("competition"))
                records_by_player.setdefault(pid, []).append(item)
        # Scouting is a global catalogue view; the store applies a bounded 10k cap.
        players = [{"id": row["id"], "display_name": row["display_name"],
                    "attributes": json.loads(row["attributes_json"])} for row in player_rows]
        profiles = [player_profile(p, records_by_player.get(p["id"], [])) for p in players]
        if not profiles or not any(p["sample_records"] for p in profiles):
            # Phase 5 fallback, extended (audit cycle 30): the only
            # statistics writer (player_data.persist_summary) stores
            # TEAM-level statistics with no player_id, so no writer ever
            # links a statistic to a canonical player id — the canonical
            # path yields 0 apps / 0 goals for every player even when the
            # canonical catalogue is populated. When no canonical profile
            # carries a linked statistic, derive from the persisted
            # lineups and named events instead (honest fields only —
            # minutes/per-90 stay None; see services.api.derived_players).
            # One linked statistic keeps the canonical path.
            from services.api.derived_players import derived_player_profiles
            derived = derived_player_profiles(
                self.store, lineup_rows=lineup_rows, event_rows=event_rows)
            if derived:
                return derived
        return profiles

    def roster(self, team_id):
        return [p for p in self.profiles() if str(p.get("team_id") or "") == str(team_id)]

    def team_report(self, team_id, formation="4-3-3", minimum_appearances=1):
        team = self.store.get_entity("team", team_id)
        if not team: return None
        roster = self.roster(team_id)
        return {"team_id": team_id, "team": team["display_name"], "roster_count": len(roster),
                "roster": roster, "squad_balance": squad_needs(roster),
                "suggested_lineup": build_lineup(roster, formation, minimum_appearances),
                "formation_note": "Lineup quality depends on supplied position labels and recorded player statistics."}

    def recommendations(self, team_id, minimum_appearances=5, limit=20):
        team = self.store.get_entity("team", team_id)
        if not team: return None
        roster = self.roster(team_id)
        return recommend_players(roster, self.profiles(), minimum_appearances, limit)
