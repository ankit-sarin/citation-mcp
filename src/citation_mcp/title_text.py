"""Title text before comparison: markup, entities and Greek letters (v1.1.0, CM-112C).

Pure functions, no I/O. ``clean_title_text`` and ``spell_greek`` are used by
``scoring.normalize_title``, so every comparison sees the same text.
"""

from __future__ import annotations

import html
import re

_BREAK_TAG_RE = re.compile(r"<\s*/?\s*(?:br|p|sec|title|subtitle|div)\b[^<>]*>", re.IGNORECASE)
_TAG_RE = re.compile(r"</?[A-Za-z][\w:.-]*(?:\s+[\w:.-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*\s*/?>")
_POWER_RE = re.compile(r"(?<=\d)(?=(?:<(?:\w+:)?sup>|[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]))", re.IGNORECASE)
_OLD_SUBSCRIPT_RE = re.compile(r"(?<=[A-Za-z])\((\d{1,3}[+-]?)\)")  # PubMed's older form: CO(2), Ca(2+)
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def clean_title_text(title: str) -> str:
    """``title`` without entities and markup. The number before a superscript stays apart from
    it: 10<sup>6</sup> is "10 6", never 106."""
    text = title
    for _ in range(2):  # Crossref and OpenAlex sometimes escape twice
        text = html.unescape(text)
    text = _POWER_RE.sub(" ", text)
    text = _TAG_RE.sub("", _BREAK_TAG_RE.sub(" ", text))
    return _THOUSANDS_RE.sub("", _OLD_SUBSCRIPT_RE.sub(r"\1", text))


# ---------------------------------------------------------------------------
# Greek letters
# ---------------------------------------------------------------------------

_GREEK = dict(zip("αβγδεζηθικλμνξοπρσςτυφχψω", (
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho "
    "sigma sigma tau upsilon phi chi psi omega").split()))
_GREEK_RUN_RE = re.compile("[" + "".join(_GREEK) + "]+")
_LONG_NAMES = "alpha|beta|gamma|delta|epsilon|kappa|lambda|sigma|omega"
_GLUED_AFTER_RE = re.compile(rf"(?<=[a-z0-9])({_LONG_NAMES})\b")
_GLUED_BEFORE_RE = re.compile(rf"\b({_LONG_NAMES})(?=\d|[a-z]\b)")
GREEK_NAMES = frozenset(_GREEK.values())


def spell_greek(text: str) -> str:
    """Greek letters of lowercased, accent-folded ``text`` as words of their own, and the longer
    names set apart from what they are written against ("tnfalpha", "alpha1"). Greek words (three
    letters or more together) are left alone."""
    text = _GREEK_RUN_RE.sub(
        lambda m: m[0] if len(m[0]) > 2 else " " + " ".join(_GREEK[c] for c in m[0]) + " ", text.replace("∆", "δ"))
    for _ in range(2):  # "alphabeta": the second pass separates the first name
        text = _GLUED_AFTER_RE.sub(r" \1", text)
    return _GLUED_BEFORE_RE.sub(r"\1 ", text)
