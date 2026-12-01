"""Accent-insensitive text matching (daily audit cycle 81).

Search must find 'Mbappé' when the user types 'Mbappe': most users type
names without diacritics. SQL LIKE/ILIKE cannot fold accents portably
(Postgres would need the unaccent extension, SQLite has none), so the
folding happens in Python: NFKD decompose, drop combining marks, casefold.
"""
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
