"""Title text before comparison: markup, entities, Greek letters, notices and marks (v1.1.0, CM-112C).

Pure functions, no I/O. ``clean_title_text`` and ``spell_greek`` are used by
``scoring.normalize_title``, so every comparison sees the same text.
"""

from __future__ import annotations

import html
import re
from collections import Counter

_BREAK_TAG_RE = re.compile(r"</?(?:br|p|sec|title|subtitle|div)\b[^<>]*>", re.IGNORECASE)
_TAG_RE = re.compile(r"</?[A-Za-z][\w:.-]*(?:\s+[\w:.-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*\s*/?>")
_POWER_RE = re.compile(r"(?<=\d)(?=(?:<(?:\w+:)?sup>|[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]))", re.IGNORECASE)
_OLD_SUBSCRIPT_RE = re.compile(r"(?<=[A-Za-z])\((\d{1,3}[+-]?)\)")  # PubMed's older form: CO(2), Ca(2+)
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_SHARP_S_AS_BETA_RE = re.compile(r"(?<![^\W\d_])ß(?![^\W\d_])")
_GLUED_NAME_RE = re.compile(r"(?<=[A-Z]{2})(?=(?:alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|sigma|tau|phi|chi|psi|omega)\b)")


def clean_title_text(title: str) -> str:
    """``title`` without entities and markup. The number before a superscript stays apart from
    it: 10<sup>6</sup> is "10 6", never 106."""
    text = " ".join(title.split())
    for _ in range(2):  # Crossref and OpenAlex sometimes escape twice
        text = html.unescape(text)
    text = _POWER_RE.sub(" ", text)
    text = _TAG_RE.sub("", _BREAK_TAG_RE.sub(" ", text))
    text = _THOUSANDS_RE.sub("", _OLD_SUBSCRIPT_RE.sub(r"\1", " ".join(text.split())))
    return _GLUED_NAME_RE.sub(" ", _SHARP_S_AS_BETA_RE.sub("β", text))  # PKCeta, IL-1ß


# ---------------------------------------------------------------------------
# Greek letters
# ---------------------------------------------------------------------------

_GREEK = dict(zip("αβγδεζηθικλμνξοπρσςτυφχψω", (
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho "
    "sigma sigma tau upsilon phi chi psi omega").split()))
_GREEK_RUN_RE = re.compile("[" + "".join(_GREEK) + "]+")
_LONG_NAMES = "alpha|beta|gamma|delta|epsilon|zeta|theta|kappa|lambda|sigma|omega"
_GLUED_AFTER_RE = re.compile(rf"(?<=[a-z0-9])({_LONG_NAMES})\b")
_GLUED_BEFORE_RE = re.compile(rf"\b({_LONG_NAMES})(?=\d|[a-z]\b)")
GREEK_NAMES = frozenset(_GREEK.values())


def spell_greek(text: str) -> str:
    """Greek letters of lowercased, accent-folded ``text`` as words of their own, and the longer
    names set apart from what they are written against ("tnfalpha", "alpha1"). A run of up to four
    letters among Latin words is read as letters ("αβγ"); Greek words are left alone."""
    most = 4 if re.search("[a-z]{2}", text) else 2
    text = _GREEK_RUN_RE.sub(
        lambda m: m[0] if len(m[0]) > most else " " + " ".join(_GREEK[c] for c in m[0]) + " ", text.replace("∆", "δ"))
    text = re.sub(r"\balfa(?=\b|\d)", "alpha", text)  # interferon alfa
    for _ in range(2):  # "alphabeta": the second pass separates the first name
        text = _GLUED_AFTER_RE.sub(r" \1", text)
    return _GLUED_BEFORE_RE.sub(r"\1 ", text)


# ---------------------------------------------------------------------------
# Marks ("RETRACTED:") and notices ("Correction to:")
# ---------------------------------------------------------------------------

_MARK_BEFORE_RE = re.compile(
    r"^[\s\[(*]*(?:this\sarticle\shas\sbeen\s)?((?:retracted|withdrawn)(?:\s(?:article|paper|publication|chapter))?|temporary\sremoval|(?:temporarily\s)?removed)"
    r"\s*[\])*:.–—-][\s\])*:.–—-]*(?=\S)", re.IGNORECASE)
_MARK_AFTER_RE = re.compile(r"(?<=\S)\s?[\[(]\s?((?:retracted|withdrawn)(?:\sarticle)?)\b[^\])]*[\])][\s.]*$", re.IGNORECASE)
_MARK_AFTER_COLON_RE = re.compile(r"(?<=\S)\s?:\s?(retracted(?:\sarticle)?)[\s.]*$", re.IGNORECASE)
# Without a colon or brackets only capitals show that it is a mark.
_BARE_MARK_BEFORE_RE = re.compile(r"^((?:RETRACTED|WITHDRAWN)(?:\s(?:ARTICLE|PAPER))?)\s(?=.*[a-z])")
_BARE_MARK_AFTER_RE = re.compile(r"(?<=[a-z0-9).?])\s?[.:–—-]?\s((?:RETRACTED|WITHDRAWN)(?:\sARTICLE)?)[\s.]*$")


def split_mark(title: str) -> tuple[str, str | None]:
    """The title without a mark that says the work was retracted or withdrawn, and the mark."""
    text = clean_title_text(title)
    for pattern in (_MARK_BEFORE_RE, _MARK_AFTER_RE, _MARK_AFTER_COLON_RE, _BARE_MARK_BEFORE_RE, _BARE_MARK_AFTER_RE):
        if m := pattern.search(text):
            return (text[: m.start()] + text[m.end():]).strip(), " ".join(m[1].split())
    return title, None


_END = r"[\s\]):.,\"“”'‘’–—-]+(?=\S)"
_SEP = r"\s?[\]:.–—-]"
_AUTHORS = r"(?:the\s)?authors?['’]?s?['’]?\s"
_CORRECTION = r"corrections?|corrigend(?:um|a)|errat(?:um|a)|addend(?:um|a)|amendment"
_NOTICES = {
    "correction": rf"(?:notice\sof\s)?(?:(?:author|publisher['’]?s?|editorial)\s)?(?:{_CORRECTION})(?:/(?:{_CORRECTION}))?(?:\snotice)?(?:\s(?:to|for|on|in)\b|{_SEP}){_END}",
    "retraction": rf"(?:(?:retraction|withdrawal)(?:\s(?:note|notice|statement))?|(?:statement|notice)\sof\s(?:retraction(?:\sand\sreplacement)?|withdrawal))(?:\s(?:to|of|for)\b|{_SEP}){_END}",
    "expression of concern": rf"(?:editorial\s)?expression\sof\sconcern(?:\s(?:to|on|for|about|regarding)\b|\s?[\]:.\"“–—-]){_END}",
    "comment": rf"(?:a\s)?(?:(?:invited|editorial|reviewer)\s)?(?:comments?|commentary)(?:\s(?:to|on|of|regarding)\b|{_SEP}){_END}",
    "discussion": rf"(?:invited\s)?discussion(?:\s(?:on|of|regarding)\b|{_SEP}){_END}",
    "editorial": rf"editorial(?:\s(?:on|regarding)\b|{_SEP}){_END}",
    "reply": rf"(?:(?:(?:a|in)\s)?(?:reply|response|rebuttal)|{_AUTHORS}(?:reply|response|rebuttal))(?:\sby\s(?:authors?|.{{1,80}}?(?=\sto\b)))?(?:\s(?:to|re|regarding)\b|{_SEP}){_END}",
    "letter": rf"(?:re|letters?(?:\sto\sthe\seditor)?|correspondence)(?:\sby\s.{{1,80}}?(?=\sregarding\b))?(?:\s?:|\s(?:regarding|re|on|to)\b)(?:\s(?:the\s)?article\b)?{_END}",
    "review or supplement": rf"(?:decision\sletter\sfor|author\sresponse\sfor|(?:peer\s)?review\s(?:of|for)(?=\s[\"“])|faculty\sopinions\srecommendation\sof|(?:figure|table)\s?\w{{1,4}}\sfrom|supplement(?:ary|al)\s(?:material|data|information)(?:\sfor|\sfrom|:)|data\sfrom:){_END}",
}
_NOTICE_BEFORE = {kind: re.compile(r"^[\s\[(\"“']*" + body, re.IGNORECASE) for kind, body in _NOTICES.items()}


def _after(words: str, bare: str) -> re.Pattern:
    return re.compile(rf"(?<=\S)(?:\s?[\[(:.?–—-]\s?(?:{words})|\s(?:{bare}))(?:\sto\s(?:the\s)?letter)?[\s\]).]*$", re.IGNORECASE)


_NOTICE_AFTER = {
    "reply": _after(rf"(?:{_AUTHORS}|in\s|a\s)?(?:reply|response|rebuttal)(?:\s(?:from|by)\s(?:the\s)?authors?)?", "reply"),
    "correction": _after(rf"(?:a\s)?(?:{_CORRECTION})", "corrigendum|erratum"),
    "retraction": _after(r"retraction(?:\s(?:note|notice|statement))?", "retraction notice"),
    "comment": _after(r"(?:an?\s)?(?:(?:invited|editorial)\s)?(?:comments?|commentary)", "invited commentary"),
    "discussion": _after(r"(?:invited\s)?discussion", "invited discussion"),
    "letter": _after(r"(?:a\s)?letter(?:\sto\sthe\seditor)?", "letter to the editor"),
}


def split_notice(title: str) -> tuple[str, str | None]:
    """The title a comment, correction, reply or retraction notice refers to, and the kind of
    notice ("reply, letter" for a reply to a letter); the title unchanged and None for anything else."""
    text = clean_title_text(split_mark(title)[0])
    kinds: list[str] = []
    while len(kinds) < 4:
        for kind, m in ((k, p.search(text)) for group in (_NOTICE_BEFORE, _NOTICE_AFTER) for k, p in group.items()):
            if m and (rest := (text[: m.start()] + text[m.end():]).strip()):
                text = rest
                kinds.append(kind)
                break
        else:
            break
    return (text, ", ".join(kinds)) if kinds else (title, None)


_LINKING_WORDS = frozenset("a an the to of on for in by from regarding article".split())


def notice_beside(title: str, other: str) -> str | None:
    """The kind of notice ``title`` is when ``other`` is not one of that kind. The words that make
    it a notice must be missing in ``other``: "Response to chemotherapy" and "The response to
    chemotherapy" are one title, as are "dose-response" and "dose response"."""
    rest, kind = split_notice(title)
    if kind is None or kind == split_notice(other)[1]:
        return None
    mine, left, theirs = (Counter(w.rstrip("s") for w in re.findall(r"\w+", clean_title_text(split_mark(t)[0]).lower())) for t in (title, rest, other))
    return kind if any(w not in _LINKING_WORDS for w in (mine - left) & (mine - theirs)) else None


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
