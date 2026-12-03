"""Arabic search expansion (daily audit cycle 111, 2026-12-03).

The site is Arabic-first -- Arabic UI, Arabic display names -- yet
/api/search only matched Latin stored names, so an Arabic query such as
«ارسنال» always returned zero results although the search overlay sends
the typed query verbatim. This module expands an Arabic query to the
Latin names whose Arabic display name matches, using only the name maps
the site already ships:

* teams: apps/web/teams-ar.json (Latin team name -> Arabic name)
* leagues: the LEAGUE_NAMES literal in apps/web/app.js (slug -> en/ar)

No transliteration is invented: there is no Arabic player-name source
in the repo, so Arabic player queries honestly expand to nothing.
Both maps are loaded once and cached; a missing or unparsable map
degrades to "no expansion" (Latin search keeps working) instead of
failing the request.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from services.api.textutil import fold_accents

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_LEAGUE_ENTRY_RE = re.compile(r"'([A-Za-z0-9_.]+)':\{en:'([^']*)',ar:'([^']*)'\}")
_MAX_EXPANSIONS = 20


def fold_arabic(text):
    """Fold Arabic text for matching: accent-fold, then normalize the
    letter forms users type interchangeably.

    'أرسنال' / 'آرسنال' / 'ارسنال' -> 'ارسنال'; 'المدينة' -> 'المدينه';
    'موسى' -> 'موسي'; tashkeel and tatweel are stripped. Latin text is
    folded exactly like fold_accents.
    """
    folded = fold_accents(text)
    return (
        folded.replace("\u0640", "")
        .replace("\u0622", "\u0627")
        .replace("\u0623", "\u0627")
        .replace("\u0625", "\u0627")
        .replace("\u0671", "\u0627")
        .replace("\u0629", "\u0647")
        .replace("\u0649", "\u064a")
    )


def contains_arabic(text):
    """True when *text* holds at least one Arabic-script character."""
    return bool(text) and bool(_ARABIC_RE.search(str(text)))


def _arabic_rank(folded_name, needle):
    """Relevance rank of an Arabic display name against the folded
    Arabic query -- same 0/1/2/3 scale as _search_rank, 4 = no match."""
    if not folded_name:
        return 4
    if folded_name == needle:
        return 0
    if needle in folded_name.split():
        return 1
    if any(w.startswith(needle) for w in folded_name.split()) or folded_name.startswith(needle):
        return 2
    if needle in folded_name:
        return 3
    return 4


class ArabicNames:
    """The shipped Arabic display-name maps plus the reverse index."""

    def __init__(self, frontend_dir):
        self.teams = {}
        self.leagues = {}
        frontend = Path(frontend_dir)
        try:
            with open(frontend / "teams-ar.json", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                self.teams = {str(k): str(v) for k, v in data.items() if k and v}
        except Exception as exc:  # noqa: BLE001 - degraded search, not a 500
            print("Arabic team names unavailable:", type(exc).__name__)
        try:
            app_js = (frontend / "app.js").read_text(encoding="utf-8")
            match = re.search(r"LEAGUE_NAMES=\{([^;]*)\};", app_js)
            if match:
                for slug, en, ar in _LEAGUE_ENTRY_RE.findall(match.group(1)):
                    self.leagues[slug] = (en, ar)
        except Exception as exc:  # noqa: BLE001 - degraded search, not a 500
            print("Arabic league names unavailable:", type(exc).__name__)
        self._by_arabic = [
            (fold_arabic(ar), latin, ar) for latin, ar in self.teams.items()
        ]
        self._league_by_en = {}
        for _slug, (en, ar) in self.leagues.items():
            self._by_arabic.append((fold_arabic(ar), en, ar))
            self._league_by_en[en] = ar

    def expand(self, term):
        """Latin terms whose Arabic display name matches an Arabic query.

        Returns [(latin_term, arabic_name)] ranked exact name, whole
        word, word-prefix, substring, then alphabetically; capped so a
        generic word such as «الدوري» cannot fan out unboundedly.
        Latin queries and queries with no Arabic match return [].
        """
        needle = fold_arabic(term)
        if not needle or not contains_arabic(term):
            return []
        scored = []
        for folded_ar, latin, ar in self._by_arabic:
            rank = _arabic_rank(folded_ar, needle)
            if rank < 4:
                scored.append((rank, latin, ar))
        scored.sort(key=lambda item: (item[0], item[1]))
        seen = set()
        expanded = []
        for _rank, latin, ar in scored:
            if latin in seen:
                continue
            seen.add(latin)
            expanded.append((latin, ar))
            if len(expanded) >= _MAX_EXPANSIONS:
                break
        return expanded

    def rank_result(self, row, term):
        """Arabic relevance rank of one search result against the query.

        Uses the row's own Arabic display name (team / league / match
        sides), so a stored match ranks on the Arabic name of the team
        that actually matched. 4 when the row has no Arabic name.
        """
        needle = fold_arabic(term)
        if not needle:
            return 4
        kind = row.get("type")
        names = []
        if kind == "match":
            names = [
                self.teams.get(str(row.get("home") or "")),
                self.teams.get(str(row.get("away") or "")),
                self._league_by_en.get(str(row.get("league") or "")),
            ]
        elif kind == "team":
            names = [self.teams.get(str(row.get("name") or ""))]
        elif kind == "league":
            names = [self._league_by_en.get(str(row.get("name") or ""))]
        best = 4
        for arabic in names:
            if arabic:
                best = min(best, _arabic_rank(fold_arabic(arabic), needle))
        return best


_CACHE = {}


def arabic_names(frontend_dir=None):
    """Cached ArabicNames for the shipped frontend directory."""
    if frontend_dir is None:
        frontend_dir = Path(__file__).resolve().parents[2] / "apps" / "web"
    key = str(frontend_dir)
    if key not in _CACHE:
        _CACHE[key] = ArabicNames(frontend_dir)
    return _CACHE[key]
