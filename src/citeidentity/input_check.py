"""Comparing what the caller supplied with what the databases hold (v1.1.0, CM-112B).

Pure functions, no I/O. They fill ``input_check`` in every verifyCitation result. The
differences listed there are information for the caller; server.py alone decides
``verified``.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from rapidfuzz.distance import OSA

from .scoring import (
    _author_to_string,
    _normalize_arxiv,
    _normalize_pmid,
    journals_match,
    normalize_author_surname,
    normalize_doi,
    normalize_journal,
    is_known_number,
    title_numbers_differ,
    work_title,
)
from .title_rule import AGREE, CONFLICT, REVIEW as TITLE_REVIEW, best_title, title_differences, title_verdict
from .title_text import LINKING_WORDS, notice_beside, split_notice

IDENTIFIERS = ("doi", "pmid", "arxiv_id")
# arXiv, bioRxiv and medRxiv, Research Square, Preprints.org, SSRN, OSF.
# 10.1101 is also the prefix of Cold Spring Harbor Laboratory Press journals.
_PREPRINT_DOI_RE = re.compile(r"10\.(?:48550|21203|20944|31219|31234)/|10\.2139/ssrn|10\.1101/(?:\d{4}\.\d\d\.\d\d\.)?\d{6,8}(?:v\d+)?$")
_NORMALIZE = {"doi": normalize_doi, "pmid": _normalize_pmid, "arxiv_id": _normalize_arxiv}

# Values of input_check.status, besides None (nothing was found to compare with).
AGREES = "agrees"
REVIEW = "review"
CONFLICTS = "conflict"
NOT_FOUND = "identifier_not_found"
NOT_CHECKED = "identifier_not_checked"
YEAR_CONFLICT = "year_conflict"


def identifier_key(kind: str, value: Any) -> str:
    """The comparable form of an identifier; "" when there is none."""
    return _NORMALIZE[kind](str(value)) if value else ""


def carries(record: dict, kind: str, value: Any) -> bool:
    key = identifier_key(kind, value)
    return bool(key) and identifier_key(kind, record.get(kind)) == key


def values_held(records: Iterable[dict], kind: str) -> set[str]:
    return {key for r in records if (key := identifier_key(kind, r.get(kind)))}


def notice_of(record: dict) -> str | None:
    """"correction", "comment", "reply" ... when the record is a notice about another work, by the
    database's own type or by its title (CM-112C R2)."""
    return record.get("notice") or (split_notice(record["title"])[1] if record.get("title") else None)


def is_notice_for(title: Any, records: Iterable[dict]) -> str | None:
    """The kind of notice ``records`` describe when ``title`` is not that of such a notice."""
    if not isinstance(title, str):
        return None
    own = split_notice(title)[1]
    for r in records:
        kind = r.get("notice")
        if kind and kind != own:
            return kind
        if not kind and r.get("title") and (kind := notice_beside(r["title"], title)):
            return kind
    return None


def only_one_is_a_notice(a: dict, b: dict) -> bool:
    """True when one record is a notice and the other is not, or is one of another kind."""
    if a.get("notice") or b.get("notice"):
        return notice_of(a) != notice_of(b)
    s, t = a.get("title"), b.get("title")
    return bool(s and t and (notice_beside(s, t) or notice_beside(t, s)))


def contradicts(record: dict, records: Iterable[dict]) -> bool:
    """True when ``record`` has a DOI or PMID and ``records`` hold only other ones, or, when no
    identifier links them, when only one side is a notice or the numbers in the titles show
    another part or edition."""
    records = list(records)
    linked = False
    for kind in ("doi", "pmid"):
        own, held = identifier_key(kind, record.get(kind)), values_held(records, kind)
        if own and held and own not in held:
            return True
        linked = linked or own in held
    if linked:
        return False
    if records and all(only_one_is_a_notice(r, record) for r in records):
        return True
    titles = [r["title"] for r in records if r.get("title")]
    return bool(record.get("title") and titles) and all(title_numbers_differ(record["title"], t) for t in titles)


def is_preprint_doi(value: Any) -> bool:
    return bool(_PREPRINT_DOI_RE.match(identifier_key("doi", value)))


def _one_spelling(a: str, b: str) -> bool:
    """"anaemia" and "anemia", "sulphate" and "sulfate", "trial" and "trials"; not "men" and "women"."""
    a, b = (re.sub("[ao]e", "e", w).replace("ph", "f").replace("gramme", "gram") for w in (a, b))
    return a == b or min(len(a), len(b)) >= 4 and OSA.distance(a, b) <= 1


def _different_words(a: str, b: str) -> bool:
    """Each title has a word that the other lacks in every spelling."""
    x, y = ([w for w in work_title(t).split() if w not in LINKING_WORDS and w not in ("v", "vs", "versus")] for t in (a, b))

    def missing(mine: list[str], other: list[str], title: str) -> list[str]:
        pairs = {a + b for a, b in zip(mine, mine[1:])} & set(other)  # "health care" and "healthcare"
        joined = {i + k for i, (a, b) in enumerate(zip(mine, mine[1:])) if a + b in pairs for k in (0, 1)}
        known = [*other, *(a + b for a, b in zip(other, other[1:]))]
        return [w for i, w in enumerate(mine) if i not in joined and not is_known_number(w, title) and not any(_one_spelling(w, v) for v in known)]
    left, right = missing(x, y, b), missing(y, x, a)
    return bool(left and right) and not _one_spelling("".join(left), "".join(right))


def clearly_two_works(record: dict, records: list[dict]) -> bool:
    """True when the titles show that ``record`` is not the work of ``records``: only one side is a
    notice, a number differs, or each title has a word that the other lacks. A title without its
    subtitle, or spelled differently, shows nothing of the kind."""
    titles = [r["title"] for r in records if r.get("title")]
    if all(only_one_is_a_notice(r, record) for r in records):
        return True
    title = record.get("title")
    if not title or not titles:
        return False
    return all(title_numbers_differ(title, t) or title_verdict(title, t) != AGREE and _different_words(title, t) for t in titles)


def another_work(record: dict, kept: Iterable[dict]) -> bool:
    """True when ``record`` contradicts any one of ``kept``. A preprint DOI beside a publisher's is
    the exception: those two are one work, as before."""
    for reference in kept:
        other = record
        if is_preprint_doi(record.get("doi")) != is_preprint_doi(reference.get("doi")):
            other = {**record, "doi": None}
        if contradicts(other, [reference]):
            return True
    return False


def same_work(records: list[dict], other: dict, other_kind: str) -> str:
    """Do ``records`` (found by one supplied identifier) and ``other`` (found by a second one,
    of kind ``other_kind``) describe one work? ``agree``, ``review`` or ``conflict``.

    The same DOI settles it. Otherwise the records must not already hold a different value of
    the second identifier or a different DOI, and the titles decide. A PMID is PubMed's own: when
    only OpenAlex or Semantic Scholar gives the records another one, PubMed's record of the
    supplied PMID is compared by title before that counts (CM-112C R3).
    """
    best = best_title(other.get("title"), [r.get("title") for r in records])
    verdict = best[0] if best else TITLE_REVIEW
    if verdict == AGREE and only_one_is_a_notice(other, records[0]):
        verdict = TITLE_REVIEW
    dois = values_held(records, "doi")
    own = identifier_key("doi", other.get("doi"))
    if own and own in dois:
        return AGREE
    if own and dois:
        return CONFLICT
    givers = {r.get("source") for r in records if identifier_key(other_kind, r.get(other_kind))}
    if other_kind == "pmid" and other.get("source") == "pubmed" and givers and givers <= {"openalex", "semantic_scholar"}:
        return TITLE_REVIEW if verdict == AGREE else CONFLICT
    return CONFLICT if givers else verdict


# ---------------------------------------------------------------------------
# Field differences
# ---------------------------------------------------------------------------


def surnames_agree(a: str, b: str) -> bool:
    """Equal, or one is part of the other: databases split compound surnames differently."""
    x, y = a.split(), b.split()
    return bool(x and y) and ("".join(x) == "".join(y) or set(x) <= set(y) or set(y) <= set(x))


def _surnames(authors: Any) -> list[str]:
    names = [normalize_author_surname(_author_to_string(a)) for a in (authors or [])]
    return [n for n in names if n]


def first_author_agrees(citation: dict, records: Iterable[dict]) -> bool | None:
    """Does any record have the supplied first author first? None when nothing can be compared."""
    supplied = _surnames((citation.get("authors") or [])[:1])
    held = [s for r in records if (s := _surnames((r.get("authors") or [])[:1]))]
    if not supplied or not held:
        return None
    return any(surnames_agree(supplied[0], s[0]) for s in held)


def _abbreviates(short: str, full: str) -> bool:
    """"br j surg" for "british journal of surgery": each word of ``short`` starts like a word of
    ``full``, in order, and its letters appear in that word in order."""
    words = iter(full.split())
    for part in short.split():
        for word in words:
            letters = iter(word)
            if word[0] == part[0] and all(c in letters for c in part):
                break
        else:
            return False
    return True


def journals_agree(a: Any, b: Any) -> bool:
    if journals_match(str(a), str(b)):
        return True
    x, y = normalize_journal(str(a)), normalize_journal(str(b))
    if not x or not y:
        return True
    return _abbreviates(x, y) or _abbreviates(y, x)


def differences(citation: dict, records: list[dict]) -> dict[str, dict]:
    """The supplied author, year and journal that no record agrees with."""
    out: dict[str, dict] = {}
    if first_author_agrees(citation, records) is False:
        held = next(r["authors"] for r in records if _surnames((r.get("authors") or [])[:1]))
        out["first_author"] = {"supplied": _author_to_string(citation["authors"][0]),
                               "record": _author_to_string(held[0])}
    others = _surnames((citation.get("authors") or [])[1:])
    held_names = [n for r in records for n in _surnames(r.get("authors"))]
    if others and held_names:
        absent = [o for o in others if not any(surnames_agree(o, n) for n in held_names)]
        if absent:
            out["other_authors"] = {"supplied": absent, "record": list(dict.fromkeys(held_names))[:20]}
    year = citation.get("year")
    years = [r["year"] for r in records if isinstance(r.get("year"), int)]
    if year is not None and years and all(abs(year - y) > 1 for y in years):
        out["year"] = {"supplied": year, "record": min(years)}
    journal = citation.get("journal")
    journals = [j for r in records for j in (r.get("journal"), r.get("journal_iso_abbrev")) if j]
    if journal and journals and not any(journals_agree(journal, j) for j in journals):
        out["journal"] = {"supplied": journal, "record": journals[0]}
    return out


# ---------------------------------------------------------------------------
# Building input_check
# ---------------------------------------------------------------------------

_BRIEF = ("source", "doi", "pmid", "arxiv_id", "openalex_id", "title", "authors", "year", "journal")


def brief(record: dict | None, title: Any) -> dict | None:
    """The part of a record worth showing beside a result that did not adopt it."""
    if record is None:
        return None
    best = best_title(title, [record.get("title")])
    return {**{k: record.get(k) for k in _BRIEF},
            "title_similarity": round(best[1], 4) if best else None,
            "title_verdict": best[0] if best else None}


def build(
    citation: dict,
    status: str | None,
    records: list[dict],
    *,
    kind: str | None = None,
    not_found: Iterable[str] = (),
    not_checked: Iterable[str] = (),
    others: Iterable[dict] = (),
    title_search: dict | None = None,
) -> dict:
    """input_check for one result. ``records`` are the ones the supplied fields are compared with."""
    title = citation.get("title")
    best = best_title(title, [r.get("title") for r in records])
    identifier = None
    supplied = [k for k in IDENTIFIERS if citation.get(k)]
    if supplied:
        kind = kind or supplied[0]
        identifier = {
            "type": kind,
            "supplied": citation[kind],
            "supplied_title": title,
            "record_title": best[2] if best else next((r["title"] for r in records if r.get("title")), None),
            "title_similarity": round(best[1], 4) if best else None,
            "not_found": list(not_found),
            "not_checked": list(not_checked),
            "other_identifiers": list(others),
        }
    return {
        "status": status,
        "identifier": identifier,
        "differences": differences(citation, records),
        "title_differences": title_differences(title, best[2]) if best else None,
        "title_search": title_search,
    }


def nothing_to_compare(citation: dict) -> bool:
    """True when the caller gave one identifier and nothing else that can be checked against it."""
    supplied = sum(1 for k in IDENTIFIERS if citation.get(k))
    return supplied == 1 and not any(
        citation.get(k) for k in ("title", "authors", "journal")) and citation.get("year") is None


_ARXIV_PREFIX_RE = re.compile(
    r"^(?:(?:https?://)?(?:www\.)?arxiv\.org/(?:abs|pdf)/|(?:https?://)?(?:dx\.)?(?:doi\.org/)?10\.48550/arxiv\.|arxiv\s*:?\s*)",
    re.IGNORECASE)


def clean_arxiv(value: Any) -> str:
    """An arXiv ID given as a URL, a DOI, or with a label or subject class, reduced to the ID."""
    text = re.sub(r"\s*\[[^\]]*\]$", "", str(value).strip())
    return re.sub(r"\.pdf$", "", _ARXIV_PREFIX_RE.sub("", text), flags=re.IGNORECASE)
