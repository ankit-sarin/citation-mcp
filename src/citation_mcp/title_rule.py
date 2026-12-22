"""Rule P: does a supplied title name the same work as a record's title? (v1.1.0, CM-112B)

Pure functions, no I/O. The cut-offs were set in CM-112A and checked on a fresh sample
in CM-112B; docs/READOUT_CM112A.md and docs/READOUT_CM112B.md hold the measurements.

    agree     similarity >= 0.90, or the subtitle allowance applies, or one title is
              contained in the other (>= 0.98) and the shorter has at least three words
    conflict  similarity < 0.70 and rescoring < 0.90
    review    anything else

A title altered by one or two words can still agree. ``title_differences`` lists the
words that differ so that a caller can see it.
"""

from __future__ import annotations

from typing import Any, Iterable

from rapidfuzz import fuzz

from .scoring import _title_similarity, normalize_title, subtitle_allowance

AGREE_SIMILARITY = 0.90
AGREE_CONTAINMENT = 0.98
CONFLICT_SIMILARITY = 0.70
CONFLICT_RESCORE = 0.90
CONTAINED_MIN_WORDS = 3

AGREE = "agree"
REVIEW = "review"
CONFLICT = "conflict"
_RANK = {AGREE: 2, REVIEW: 1, CONFLICT: 0}


def usable_title(title: Any) -> str | None:
    """The title if it is a string with something left after normalisation, else None."""
    if not isinstance(title, str) or not normalize_title(title):
        return None
    return title


def _rescore(a: str, b: str) -> float:
    """The best of the token-set ratio and the containment of the shorter title in the longer."""
    x, y = normalize_title(a), normalize_title(b)
    return max(fuzz.token_set_ratio(x, y), fuzz.partial_ratio(x, y)) / 100.0


def title_verdict(supplied: Any, record: Any) -> str | None:
    """``agree``, ``review`` or ``conflict``; None when either title is absent or empty."""
    a, b = usable_title(supplied), usable_title(record)
    if a is None or b is None:
        return None
    similarity = _title_similarity(a, b)
    if similarity >= AGREE_SIMILARITY or subtitle_allowance(a, b):
        return AGREE
    rescored = _rescore(a, b)
    shorter = min(len(normalize_title(a).split()), len(normalize_title(b).split()))
    if rescored >= AGREE_CONTAINMENT and shorter >= CONTAINED_MIN_WORDS:
        return AGREE
    if similarity < CONFLICT_SIMILARITY and rescored < CONFLICT_RESCORE:
        return CONFLICT
    return REVIEW


def best_title(supplied: Any, records: Iterable[Any]) -> tuple[str, float, str] | None:
    """The best agreement between the supplied title and any of the record titles.

    Returns (verdict, similarity, record title), or None when nothing can be compared.
    """
    best: tuple[str, float, str] | None = None
    for record in records:
        verdict = title_verdict(supplied, record)
        if verdict is None:
            continue
        found = (verdict, _title_similarity(supplied, record), record)
        if best is None or (_RANK[found[0]], found[1]) > (_RANK[best[0]], best[1]):
            best = found
    return best


def title_differences(supplied: Any, record: Any) -> dict[str, list[str]] | None:
    """Words found in only one of the two titles, in order; None when the titles are equal
    after normalisation or cannot be compared. Both lists are empty when only order or
    repetition differs."""
    a, b = usable_title(supplied), usable_title(record)
    if a is None or b is None:
        return None
    x, y = normalize_title(a), normalize_title(b)
    if x == y:
        return None
    xs, ys = x.split(), y.split()
    return {
        "only_in_supplied": list(dict.fromkeys(w for w in xs if w not in set(ys))),
        "only_in_record": list(dict.fromkeys(w for w in ys if w not in set(xs))),
    }
