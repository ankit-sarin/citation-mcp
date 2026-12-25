"""Rule P: does a supplied title name the same work as a record's title? (v1.1.0, CM-112B)

Pure functions, no I/O. The cut-offs were set in CM-112A and checked on a fresh sample
in CM-112B; docs/READOUT_CM112A.md and docs/READOUT_CM112B.md hold the measurements.

    agree     similarity >= 0.90, or the subtitle allowance applies, or the words of the
              shorter title (at least three) stand together and in order in the longer one
    conflict  similarity < 0.70 and rescoring < 0.90
    review    anything else, and titles that would agree but differ in a number or a Greek
              letter, or of which only one is a notice ("Correction to: ...") (CM-112C)

A mark such as "RETRACTED:" is not part of the title: the marked record is the work itself.

A title altered by one or two words can still agree. ``title_differences`` lists the
words that differ so that a caller can see it.
"""

from __future__ import annotations

from typing import Any, Iterable

from rapidfuzz import fuzz

from .scoring import _title_similarity, normalize_title, one_more_number, same_but_for_notation, subtitle_allowance, title_numbers_differ, work_title
from .title_text import notice_beside, split_notice

AGREE_SIMILARITY = 0.90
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
    """The best of the token-set ratio and the partial ratio. It only keeps a title out of
    ``conflict``; it never makes two titles agree."""
    x, y = work_title(a), work_title(b)
    return max(fuzz.token_set_ratio(x, y), fuzz.partial_ratio(x, y)) / 100.0


def title_verdict(supplied: Any, record: Any) -> str | None:
    """``agree``, ``review`` or ``conflict``; None when either title is absent or empty."""
    a, b = usable_title(supplied), usable_title(record)
    if a is None or b is None:
        return None
    if notice_beside(a, b) or notice_beside(b, a):
        rest_a, rest_b = split_notice(a)[0], split_notice(b)[0]
        # A notice and the work it is about share a title but are two publications.
        return CONFLICT if _verdict(a, b) == _verdict(rest_a, rest_b) == CONFLICT else REVIEW
    return _verdict(a, b)


def _contained(a: str, b: str) -> bool:
    """The shorter title's words, at least three, stand together and in order in the longer one."""
    x, y = sorted((work_title(a).split(), work_title(b).split()), key=len)
    return len(x) >= CONTAINED_MIN_WORDS and any(y[i:i + len(x)] == x for i in range(len(y) - len(x) + 1))


def _verdict(a: str, b: str) -> str:
    similarity = _title_similarity(a, b)
    if same_but_for_notation(a, b):
        return AGREE
    if subtitle_allowance(a, b) or _contained(a, b):
        return REVIEW if title_numbers_differ(a, b) else AGREE
    if similarity >= AGREE_SIMILARITY:
        # Neither is a shortened form of the other, so a number or a
        # Greek letter in only one of them counts too.
        return REVIEW if title_numbers_differ(a, b) or one_more_number(a, b) else AGREE
    if similarity < CONFLICT_SIMILARITY and _rescore(a, b) < CONFLICT_RESCORE:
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
