"""Accent-insensitive text matching (daily audit cycle 81).

Search must find 'Mbappé' when the user types 'Mbappe': most users type
names without diacritics. SQL LIKE/ILIKE cannot fold accents portably
(Postgres would need the unaccent extension, SQLite has none), so the
folding happens in Python: NFKD decompose, drop combining marks, casefold.
"""
import re
import unicodedata


def fold_accents(text):
    """Return the accent-folded, casefolded form of *text*.

    'Mbappé' -> 'mbappe'; 'Atlético-MG' -> 'atletico-mg'; 'Sima' -> 'sima'.
    """
    decomposed = unicodedata.normalize('NFKD', str(text or ''))
    return ''.join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def folded_contains(haystack, needle):
    """True when the folded *needle* occurs in the folded *haystack*."""
    return fold_accents(needle) in fold_accents(haystack)


_PUNCT = re.compile(r"[-_'.’‘/]+")


def fold_search(text):
    """Search-normal form: folded, punctuation as spaces, collapsed.

    Audit defects (2026-12-11): 'real-madrid' never matched
    'Real Madrid' (hyphen vs space) and 'debruyne' never matched
    'De Bruyne' (missing space). fold_search maps both sides to
    one form; search_match additionally compares space-free, so
    either spelling finds the other.
    """
    return ' '.join(_PUNCT.sub(' ', fold_accents(text)).split())


def search_match(haystack, needle):
    """True when *needle* matches *haystack* under search folding."""
    folded_needle = fold_search(needle)
    if not folded_needle:
        return False
    folded_haystack = fold_search(haystack)
    if folded_needle in folded_haystack:
        return True
    return folded_needle.replace(' ', '') in folded_haystack.replace(' ', '')


# Well-known club abbreviations users actually type (audit defect:
# 'psg' found nothing). Expansion is additive: the literal term is
# always searched too, so a real entity named like the abbreviation
# still wins on relevance rank.
SEARCH_EXPANSIONS = {
    'psg': 'paris saint germain',
}


def search_expansions(term):
    """Extra Latin terms to search for an abbreviation, or []."""
    expanded = SEARCH_EXPANSIONS.get(fold_search(term))
    return [expanded] if expanded else []
