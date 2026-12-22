"""Title text before comparison: markup, entities, Greek letters, notices and marks (v1.1.0, CM-112C).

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


# ---------------------------------------------------------------------------
# Marks ("RETRACTED:") and notices ("Correction to:")
# ---------------------------------------------------------------------------

_MARK_BEFORE_RE = re.compile(
    r"^[\s\[(*]*((?:retracted|withdrawn)(?:\s+(?:article|paper|publication|chapter))?|temporary\s+removal|(?:temporarily\s+)?removed)"
    r"\s*[\])*:.–—-][\s\])*:.–—-]*(?=\S)", re.IGNORECASE)
_MARK_AFTER_RE = re.compile(r"(?<=\S)\s*[\[(]\s*((?:retracted|withdrawn)(?:\s+article)?)\b[^\])]*[\])][\s.]*$", re.IGNORECASE)


def split_mark(title: str) -> tuple[str, str | None]:
    """The title without a mark that says the work was retracted or withdrawn, and the mark."""
    text = clean_title_text(title)
    for pattern in (_MARK_BEFORE_RE, _MARK_AFTER_RE):
        if m := pattern.search(text):
            return (text[: m.start()] + text[m.end():]).strip(), " ".join(m[1].split())
    return title, None


_END = r"[\s\]):.,\"“”'‘’–—-]+(?=\S)"
_AUTHORS = r"(?:the\s+)?authors?['’]?s?['’]?\s+"
_NOTICES = {
    "correction": rf"(?:(?:author|publisher['’]?s?|editorial)\s+)?(?:corrections?|corrigend(?:um|a)|errat(?:um|a)|addend(?:um|a))(?:\s+notice)?(?:\s+(?:to|for|on)\b|\s*[\]:.–—-]){_END}",
    "retraction": rf"(?:retraction(?:\s+(?:note|notice|statement))?|(?:statement|notice)\s+of\s+retraction)(?:\s+(?:to|of|for)\b|\s*[\]:.–—-]){_END}",
    "expression of concern": rf"(?:editorial\s+)?expression\s+of\s+concern(?:\s+(?:to|on|for|about|regarding)\b|\s*[\]:.\"“–—-]){_END}",
    "comment": rf"(?:a\s+)?(?:(?:invited|editorial)\s+)?(?:comments?|commentary)(?:\s+(?:to|on|regarding)\b|\s*[\]:.–—-]){_END}",
    "reply": rf"(?:(?:a\s+|in\s+)?reply|{_AUTHORS}(?:reply|response)|(?:in\s+)?response)(?:\s+by\s+authors?)?(?:\s+(?:to|re|regarding)\b|\s*[\]:.–—-]){_END}",
    "letter": rf"(?:re|letter(?:\s+to\s+the\s+editor)?|discussion)(?:\s*:|\s+(?:regarding|re)\b){_END}",
}
_NOTICE_BEFORE = {kind: re.compile(r"^[\s\[(\"“']*" + body, re.IGNORECASE) for kind, body in _NOTICES.items()}
_NOTICE_AFTER = {
    "reply": re.compile(rf"(?<=\S)\s*[\[(:.?–—-]\s*(?:{_AUTHORS}|in\s+)?(?:reply|response)(?:\s+to\s+(?:the\s+)?letter)?[\s\]).]*$", re.IGNORECASE),
    "correction": re.compile(r"(?<=\S)\s*[\[(:.?–—-]\s*(?:correction|corrigendum|erratum)[\s\]).]*$", re.IGNORECASE),
    "comment": re.compile(r"(?<=\S)\s*[\[(:.?–—-]\s*(?:comment|commentary)[\s\]).]*$", re.IGNORECASE),
}


def split_notice(title: str) -> tuple[str, str | None]:
    """The title a comment, correction, reply or retraction notice refers to, and the kind of
    notice; the title unchanged and None for anything else."""
    text = clean_title_text(title)
    for patterns in (_NOTICE_BEFORE, _NOTICE_AFTER):
        for kind, pattern in patterns.items():
            m = pattern.search(text)
            if m and (rest := (text[: m.start()] + text[m.end():]).strip()):
                return rest, kind
    return title, None


# PubMed publication types and OpenAlex work types of a notice about another publication. A
# "Comment" is not one of them: it usually has a title of its own.
_NOTICE_TYPES = {
    "published erratum": "correction", "erratum": "correction",
    "retraction notice": "retraction", "retraction of publication": "retraction", "retraction": "retraction",
    "expression of concern": "expression of concern",
}


def notice_from_types(types: list[str], title: str | None) -> str | None:
    """The kind of notice a database's own type says a record is. OpenAlex also calls a withdrawn
    article itself a "retraction"; the mark in its title tells the two apart."""
    for value in types:
        kind = _NOTICE_TYPES.get(str(value).strip().lower())
        if kind and not (str(value).lower() == "retraction" and title and split_mark(title)[1]):
            return kind
    return None
