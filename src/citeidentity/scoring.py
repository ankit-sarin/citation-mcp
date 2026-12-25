"""Match-quality scoring + canonical record merging.

Layers:
  Layer 1 — identifier-decisive (DOI, PMID, arXiv, OpenAlex, Semantic Scholar).
  Layer 2 — weighted-field bibliographic score with sanity guards.
  Layer 3 — merge_canonical_records: reconcile per-field across DBs.
"""

from __future__ import annotations

import re
from collections import Counter
import unicodedata
from typing import Any

from rapidfuzz import fuzz

from .title_text import GREEK_NAMES, clean_title_text, spell_greek, split_mark

# ---------------------------------------------------------------------------
# Journal abbreviation lookup (ISO 4 ↔ full name)
# Pragmatic curated set for biomedical/surgical journals — extend as needed.
# ---------------------------------------------------------------------------

_JOURNAL_ABBREV_TO_FULL: dict[str, str] = {
    "n engl j med": "new england journal of medicine",
    "nejm": "new england journal of medicine",
    "jama": "jama",
    "jama netw open": "jama network open",
    "jama surg": "jama surgery",
    "jama intern med": "jama internal medicine",
    "lancet": "the lancet",
    "lancet oncol": "the lancet oncology",
    "lancet infect dis": "the lancet infectious diseases",
    "bmj": "bmj",
    "ann surg": "annals of surgery",
    "ann surg oncol": "annals of surgical oncology",
    "ann intern med": "annals of internal medicine",
    "dis colon rectum": "diseases of the colon & rectum",
    "surg endosc": "surgical endoscopy",
    "colorectal dis": "colorectal disease",
    "br j surg": "british journal of surgery",
    "am j surg": "the american journal of surgery",
    "j am coll surg": "journal of the american college of surgeons",
    "world j surg": "world journal of surgery",
    "j gastrointest surg": "journal of gastrointestinal surgery",
    "j surg oncol": "journal of surgical oncology",
    "j clin oncol": "journal of clinical oncology",
    "cancer": "cancer",
    "ca cancer j clin": "ca: a cancer journal for clinicians",
    "nature": "nature",
    "nat med": "nature medicine",
    "science": "science",
    "cell": "cell",
    "plos one": "plos one",
    "plos med": "plos medicine",
    "proc natl acad sci u s a": "proceedings of the national academy of sciences",
    "pnas": "proceedings of the national academy of sciences",
}

_JOURNAL_FULL_TO_ABBREV: dict[str, str] = {v: k for k, v in _JOURNAL_ABBREV_TO_FULL.items()}


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------


def _nfkd_fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


_DOI_URL_RE = re.compile(r"^(?:doi\s*:?\s*)?(?:https?://)?(?:www\.|dx\.)?doi\.org/", re.IGNORECASE)
_DOI_LABEL_RE = re.compile(r"^doi\s*:?\s*(?=10\.)", re.IGNORECASE)


def normalize_doi(doi: str) -> str:
    """Strip prefixes (https://doi.org/, http://doi.org/, doi:), lowercase, strip whitespace."""
    if doi is None:
        return ""
    # v1.1.0: "DOI 10...", "doi.org/10...", "www.doi.org", a prefix given twice, a query string
    # after a URL, and the punctuation that ends a sentence are cleaned too.
    s = doi.strip()
    s, url = _DOI_URL_RE.subn("", s)
    if url:
        s = re.sub(r"\?(?:utm|ref|source)[^=]*=.*$", "", s)
    s = _DOI_LABEL_RE.sub("", s)
    return s.strip().rstrip(".,;").lower()


_LEADING_ARTICLES = re.compile(r"^(the|a|an)\s+", re.IGNORECASE)


def normalize_title(title: str) -> str:
    """Lowercase, NFKD-fold, strip punctuation, collapse whitespace, drop leading article.

    v1.1.0: entities and markup are resolved first and Greek letters are spelled out."""
    if title is None:
        return ""
    s = spell_greek(_nfkd_fold(clean_title_text(title)).lower())
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    s = _LEADING_ARTICLES.sub("", s)
    return s


def parse_author_string(name: str) -> tuple[str, str]:
    """Return (surname, given) for an author name string.

    Handles three forms explicitly:
      - Western "Given Family"     e.g. "Fernando Polack"
      - NLM     "Family Initials"  e.g. "Polack FP", "Liu S", "Doe J.A."
      - Comma   "Family, Given"    e.g. "Polack, Fernando P."

    Initials-Family inputs (e.g. "A J Wakefield") are handled correctly via
    the Western branch's last-token-is-family rule — they don't need a
    dedicated branch because their family is single-token. A dedicated
    Initials-Family branch was introduced in v0.3.5.C.2 and removed in
    v0.3.5.C.3 after the Phase v0.3.5.F.1 regeneration revealed it caused
    parser-vs-DB mismatches on multi-token-family + leading-initial inputs
    (e.g. "S. Campaña Bastidas") without adding value for canonical inputs.

    Detection rules (after normalize + comma short-circuit):
      - A token is an "initial" if, with periods stripped, it is 1–3
        alphabetic characters, all uppercase. So "F", "FP", "JAB", "F.P.",
        "P." all qualify; "de", "van", "Polack", "Navarro-Alarcón" do not.
      - Comma always wins regardless of token content.
      - Single-token input is treated as a mononym surname.
      - All-initials input ("F P") returns ("", "F P") — degenerate; no surname.

    Surname extraction is the correctness gate. ``given`` is best-effort
    and may be approximate for unusual forms; no production code path reads
    it (every consumer routes through ``normalize_author_surname``, which
    discards ``given``).
    """
    if name is None:
        return ("", "")
    s = name.strip()
    if not s:
        return ("", "")

    if "," in s:
        family, _, given = s.partition(",")
        return (family.strip(), given.strip())

    tokens = s.split()
    if len(tokens) == 1:
        return (tokens[0], "")

    def _is_initial(tok: str) -> bool:
        stripped = tok.replace(".", "")
        return 1 <= len(stripped) <= 3 and stripped.isalpha() and stripped.isupper()

    flags = [_is_initial(t) for t in tokens]

    if all(flags):
        return ("", " ".join(tokens))

    trailing = 0
    for f in reversed(flags):
        if f:
            trailing += 1
        else:
            break

    if trailing > 0:
        split = len(tokens) - trailing
        return (" ".join(tokens[:split]), " ".join(tokens[split:]))
    # Western — also handles Initials-Family ("A J Wakefield") correctly via
    # the last-token-is-family rule.
    return (tokens[-1], " ".join(tokens[:-1]))


def normalize_author_surname(name: str) -> str:
    """Return lowercased, NFKD-folded, punctuation-stripped surname only.

    Hyphens, em-dashes, etc. inside the surname become spaces so that
    'García-López' → 'garcia lopez'.
    """
    if name is None:
        return ""
    surname, _ = parse_author_string(name)
    s = _nfkd_fold(surname).lower()
    s = re.sub(r"[\-\–\—_/]", " ", s)
    s = re.sub(r"[^\w\s]", "", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def normalize_journal(name: str) -> str:
    """Lowercase, NFKD-fold, strip punctuation, collapse whitespace, drop leading article."""
    if name is None:
        return ""
    s = _nfkd_fold(name).lower()
    s = re.sub(r"[^\w\s&]", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    s = _LEADING_ARTICLES.sub("", s)
    return s


def journals_match(input_journal: str, candidate_journal: str) -> bool:
    """True if journals match exactly OR via the abbreviation lookup."""
    a = normalize_journal(input_journal)
    b = normalize_journal(candidate_journal)
    if not a or not b:
        return False
    if a == b:
        return True
    if _JOURNAL_ABBREV_TO_FULL.get(a) == b:
        return True
    if _JOURNAL_ABBREV_TO_FULL.get(b) == a:
        return True
    if _JOURNAL_FULL_TO_ABBREV.get(a) == b:
        return True
    if _JOURNAL_FULL_TO_ABBREV.get(b) == a:
        return True
    return False


# ---------------------------------------------------------------------------
# Layer 1 — identifier-decisive
# ---------------------------------------------------------------------------


_ARXIV_VERSION_RE = re.compile(r"v\d+$", re.IGNORECASE)


def _normalize_arxiv(arxiv_id: str) -> str:
    if not arxiv_id:
        return ""
    s = arxiv_id.strip().lower()
    for prefix in ("arxiv:",):
        if s.startswith(prefix):
            s = s[len(prefix):]
            break
    s = _ARXIV_VERSION_RE.sub("", s)
    return s.strip()


_PMID_RE = re.compile(
    r"^(?:https?://(?:www\.)?(?:pubmed\.ncbi\.nlm\.nih\.gov|ncbi\.nlm\.nih\.gov/pubmed)/|(?:pubmed|pmid)\s*(?:id)?\s*[:#]?\s*)?"
    r"0*([1-9][0-9]{0,8})/?$",
    re.IGNORECASE,
)


def clean_pmid(pmid: Any) -> str | None:
    """The digits of a PMID given bare, with a prefix ("PMID: 123") or as a PubMed URL.

    None when it cannot be read as a PMID (v1.1.0).
    """
    if pmid is None or isinstance(pmid, bool):
        return None
    m = _PMID_RE.match(str(pmid).strip())
    return m.group(1) if m else None


def _normalize_pmid(pmid: str | int) -> str:
    if pmid is None:
        return ""
    return clean_pmid(pmid) or str(pmid).strip().lstrip("0") or "0"


def _normalize_simple_id(val: str) -> str:
    if not val:
        return ""
    return str(val).strip().lower()


def check_identifier_match(input_citation: dict, candidate: dict) -> dict | None:
    """Layer 1: return decisive match if any identifier matches, else None."""
    checks = [
        ("doi", normalize_doi),
        ("pmid", _normalize_pmid),
        ("arxiv_id", _normalize_arxiv),
        ("openalex_id", _normalize_simple_id),
        ("semantic_scholar_id", _normalize_simple_id),
    ]
    for key, normalizer in checks:
        in_val = input_citation.get(key)
        cand_val = candidate.get(key)
        if not in_val or not cand_val:
            continue
        if normalizer(in_val) == normalizer(cand_val):
            return {
                "confidence": 1.0,
                "match_quality": "high",
                "matched_identifier": key,
            }
    return None


# ---------------------------------------------------------------------------
# Layer 2 — weighted-field score
# ---------------------------------------------------------------------------


_DEFAULT_WEIGHTS = {
    "title": 0.40,
    "first_author": 0.20,
    "year": 0.20,
    "journal": 0.10,
    "other_authors": 0.10,
}


def work_title(title: str | None) -> str:
    """The normalised title of the work itself, without a mark such as "RETRACTED:" (v1.1.0)."""
    return normalize_title(split_mark(title)[0]) if title else ""


def _title_similarity(input_title: str, candidate_title: str) -> float:
    a = work_title(input_title)
    b = work_title(candidate_title)
    if not a or not b:
        return 0.0
    return fuzz.token_sort_ratio(a, b) / 100.0


# v1.0.4 (CM-106B R1–R3) — title acceptance constants.
NO_AUTHOR_TITLE_FLOOR = 0.90  # R1: minimum title_sim when the input carries no author
SUBTITLE_MIN_MAIN_WORDS = 3  # R2: minimum normalised words in a title's main part
SAME_WORK_TITLE_FLOOR = 0.90  # R3: minimum title_sim of a confirmed record to the best record

# R2: first subtitle delimiter — a colon; a question mark followed by more text; or a
# hyphen, en dash or em dash with whitespace on both sides.
_SUBTITLE_DELIMITER_RE = re.compile(r":|\?(?=\s*\S)|\s[-–—]\s")


def _title_main_part(title: str) -> str:
    """Title up to its first subtitle delimiter (the whole title if there is none)."""
    title = clean_title_text(title)
    m = _SUBTITLE_DELIMITER_RE.search(title)
    return title[: m.start()] if m else title


_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
          "seventeen eighteen nineteen").split()
_ORDINALS = ("zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
             "fifteenth sixteenth seventeenth eighteenth nineteenth").split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
         "twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50}
_NUMBER_WORDS = {**{w: n for n, w in enumerate(_UNITS)}, **{w: n for n, w in enumerate(_ORDINALS)}, **_TENS}
_ROMAN_RE = re.compile(r"(x{0,3})(ix|iv|v?i{0,3})[a-c]?")
# "v" is also versus, "x" times, "iv" intravenous, and "second" after a number a unit of time.
# They are numbers after a word that is counted; elsewhere only the other title can tell (see _numbers_of_both).
_UNSURE = {"v": "5", "x": "10", "iv": "4", "second": "2"}
_NOT_ROMAN = frozenset(("via", "vic"))
_COUNTED = frozenset("part factor type phase stage grade class chapter volume vol section group level book zone nerve complex collagen angiotensin".split())
_NUMBER_OR_WORD_RE = re.compile(r"\d+(?:[.·]\d+)?|(?<!\w)[.·]\d+|[a-z]+")


def _roman(word: str) -> int | None:
    m = _ROMAN_RE.fullmatch(word)
    if not m or not (m[1] or m[2]) or word in _NOT_ROMAN:
        return None
    return 10 * len(m[1]) + ({"ix": 9, "iv": 4}.get(m[2]) or 5 * m[2].count("v") + m[2].count("i"))


def _read_numbers(title: str | None) -> list[tuple[str, bool]]:
    """The numbers in a title in order, and whether each certainly is one: digits, Roman numerals
    to 39 (also "IIIa"), and number words and ordinals."""
    text = spell_greek(_nfkd_fold(clean_title_text(split_mark(title or "")[0])).lower())
    text = re.sub(r"(?<=\d),(?=0\d)", ".", text)  # "0,05"
    numbers: list[tuple[str, bool]] = []
    before, last, tens = "", "", False
    for word in _NUMBER_OR_WORD_RE.findall(text):
        value: Any = None
        sure = True
        counting = before in _NUMBER_WORDS or before[:1].isdigit()
        if word[-1].isdigit():
            whole, dot, part = word.replace("·", ".").partition(".")
            value = (whole.lstrip("0") or ("" if part.strip("0") else "0")) + (dot + part if part.strip("0") else "")
        elif word == "second" and counting and last == before and not tens:
            value, sure = "2", False  # "30-second", "COVID-19 second wave"
        elif word in _NUMBER_WORDS:
            value = _NUMBER_WORDS[word]
            if tens and 0 < value < 10:
                value += int(numbers.pop()[0])
        elif word in ("hundred", "thousand"):
            factor = 100 if word == "hundred" else 1000
            value = int(numbers.pop()[0]) * factor if counting and numbers[-1][0].isdigit() else factor
        elif word in _UNSURE:
            value = _UNSURE[word]
            sure = before.rstrip("s") in _COUNTED or word != "v" and before not in _UNSURE and _roman(before) is not None
        else:
            value = _roman(word)
        if value is not None:
            numbers.append((str(value), sure))
        last = word
        if word not in ("and", "or", "to"):
            before, tens = word, word in _TENS
    return numbers


def title_numbers(title: str | None) -> list[str]:
    """The numbers in a title that certainly are numbers, in order."""
    return [value for value, sure in _read_numbers(title) if sure]


def is_number(word: str) -> bool:
    """True for "10", "ten" and "iv", not for "HER2"."""
    return (word.isalpha() or word.isdigit()) and bool(_read_numbers(word))


def is_known_number(word: str, title: str) -> bool:
    """True for a number that the title has too, and for "iv" beside "intravenous"."""
    return is_number(word) and (all(value in title_numbers(title) for value, _ in _read_numbers(word))
                                or word == "iv" and "intravenous" in work_title(title).split())


def _numbers_of_both(a: str | None, b: str | None) -> tuple[list[str], list[str]]:
    """The numbers of two titles. An unsure numeral ("v", "x", "iv") counts when the other title
    has its value, or another unsure numeral, too many: "A-IV" beside "A-V", "peptidase IV" beside
    "peptidase 4", but not "laparoscopic v open" beside "laparoscopic versus open"."""
    x, y = _read_numbers(a), _read_numbers(b)
    words_a, words_b = Counter(work_title(a).split()), Counter(work_title(b).split())

    def read(mine: list[tuple[str, bool]], other: list[tuple[str, bool]], here: Counter, there: Counter) -> list[str]:
        extra = Counter(v for v, sure in other if sure) - Counter(v for v, sure in mine if sure)
        unsure = Counter(v for v, sure in other if not sure) - Counter(v for v, sure in mine if not sure)
        # Nothing but a number stands in its place in the other title, so it is not "versus" or "times".
        alone = {_UNSURE[w] for w in here - there if w in _UNSURE} if all(map(is_number, there - here)) else set()
        return [v for v, sure in mine if sure or unsure or extra[v] or v in alone]
    return read(x, y, words_a, words_b), read(y, x, words_b, words_a)


def _split_decimals(numbers: list[str]) -> list[str]:
    """"4.5" as 4 and 5, so that a decimal comma or a lost point makes no difference. The digits
    after the point stay as written: 0.01 is not 0.1."""
    return [part or "0" for n in numbers for part in n.split(".")]


def _join_thousands(numbers: list[str], title: str | None) -> list[str]:
    """The numbers with "1 000" read as 1000."""
    text = clean_title_text(title or "")
    joined = re.sub(r"(?<![\w.,])\d{1,3}(?: \d{3})+(?!\d)", lambda m: m[0].replace(" ", ""), text)
    return title_numbers(joined) if joined != text else numbers


def _within(short: list[str], long: list[str]) -> bool:
    rest = iter(long)
    return all(any(x == y for y in rest) for x in short)


def _compare_numbers(a: str | None, b: str | None) -> str:
    """"same", "one more" (only one title has a number the other lacks) or "differ"."""
    plain = _numbers_of_both(a, b)
    found = "differ"
    if _split_decimals(plain[0]) == _split_decimals(plain[1]):
        return "same"
    for x, y in (plain, (_join_thousands(plain[0], a), plain[1]), (plain[0], _join_thousands(plain[1], b))):
        if x == y:
            return "same"
        if _within(x, y) or _within(y, x):
            found = "one more"
    return found


# Greek letters written as a Latin one: TNF-a, NF-kB.
_LATIN_FOR_GREEK = {"alpha": "a", "beta": "b", "gamma": "g", "delta": "d", "kappa": "k"}
# One more of these in one title says little: the micro sign, chi-square, Tai Chi, pi.
_WEAK_GREEK = frozenset(("mu", "chi", "pi", "psi", "xi", "nu"))


def _greek(title: str | None) -> list[str]:
    return [w for w in work_title(title).split() if w in GREEK_NAMES]


def _joined(title: str | None, latin: bool = False) -> str:
    return "".join(_LATIN_FOR_GREEK.get(w, w) if latin else w for w in work_title(title).split())


def same_but_for_notation(a: str | None, b: str | None) -> bool:
    """True when two titles are the same letters and digits once spaces, punctuation and Greek
    written as Latin letters are left out: "AlphaFold" and "Alphafold", "NF-κB" and "NF-kB"."""
    return bool(_joined(a)) and (_joined(a) == _joined(b) or _joined(a, True) == _joined(b, True)) and _compare_numbers(a, b) == "same"


def title_numbers_differ(a: str | None, b: str | None) -> bool:
    """True when each title has a number, or a Greek letter, that the other lacks: "statistics,
    2020" and "statistics, 2021", "part I" and "part II", "interferon-α" and "interferon-γ".
    Such titles do not agree, and such records are not merged (v1.1.0)."""
    x, y = _greek(a), _greek(b)
    return _compare_numbers(a, b) == "differ" or not (_within(x, y) or _within(y, x))


def one_more_number(a: str | None, b: str | None) -> bool:
    """True when only one of two titles has a number or a Greek letter that the other lacks."""
    def glued(letter: str, mine: str | None, other: str | None) -> bool:
        """The other title has the letter written as one word with its neighbour: "PKCeta"."""
        words, text = work_title(mine).split(), _joined(other)
        return any(w == letter and (i and words[i - 1] + w in text or i + 1 < len(words) and w + words[i + 1] in text)
                   for i, w in enumerate(words))
    x, y = Counter(_greek(a)), Counter(_greek(b))
    missing = [(w, a, b) for w in x - y] + [(w, b, a) for w in y - x]
    return _compare_numbers(a, b) != "same" or any(w not in _WEAK_GREEK and not glued(w, mine, other) for w, mine, other in missing)


def subtitle_allowance(title_a: str | None, title_b: str | None) -> bool:
    """R2: True when one title's main part equals the whole of the other after
    normalisation, and that main part has at least SUBTITLE_MIN_MAIN_WORDS words.

    Used only by the no-author floor (R1) and the same-work merge filter (R3). It does
    not change title_sim, the weighted score, or the first-author guard.
    """
    if not title_a or not title_b:
        return False
    for x, y in ((title_a, title_b), (title_b, title_a)):
        main = normalize_title(_title_main_part(split_mark(x)[0]))
        whole = work_title(y)
        if main and len(main.split()) >= SUBTITLE_MIN_MAIN_WORDS and main == whole:
            return True
    return False


def _year_score(input_year: int | None, candidate_year: int | None) -> float:
    if input_year is None or candidate_year is None:
        return 0.0
    delta = abs(int(input_year) - int(candidate_year))
    if delta == 0:
        return 1.0
    if delta == 1:
        return 0.7
    return 0.0


def _first_author_match(input_authors: list, candidate_authors: list) -> float:
    if not input_authors or not candidate_authors:
        return 0.0
    in_surname = normalize_author_surname(_author_to_string(input_authors[0]))
    cand_surname = normalize_author_surname(_author_to_string(candidate_authors[0]))
    if not in_surname or not cand_surname:
        return 0.0
    return 1.0 if in_surname == cand_surname else 0.0


def _other_authors_match(input_authors: list, candidate_authors: list) -> float:
    if not input_authors or len(input_authors) < 2:
        return 0.0
    if not candidate_authors:
        return 0.0
    cited_others = [normalize_author_surname(_author_to_string(a)) for a in input_authors[1:]]
    cited_others = [s for s in cited_others if s]
    if not cited_others:
        return 0.0
    cand_surnames = {normalize_author_surname(_author_to_string(a)) for a in candidate_authors}
    cand_surnames.discard("")
    if not cand_surnames:
        return 0.0
    hits = sum(1 for s in cited_others if s in cand_surnames)
    return hits / len(cited_others)


def _author_to_string(a: Any) -> str:
    """Accept str ('Last, F') or dict ({family, given})."""
    if isinstance(a, str):
        return a
    if isinstance(a, dict):
        family = (a.get("family") or "").strip()
        given = (a.get("given") or "").strip()
        if family and given:
            return f"{family}, {given}"
        return family or given or ""
    return ""


def _count_populated_input_fields(input_citation: dict) -> int:
    """Phase 1.B refinement 6.1: count populated fields among {title, first_author, year, journal}."""
    n = 0
    if input_citation.get("title"):
        n += 1
    authors = input_citation.get("authors") or []
    if authors:
        n += 1
    if input_citation.get("year") is not None:
        n += 1
    if input_citation.get("journal"):
        n += 1
    return n


def score_bibliographic_match(input_citation: dict, candidate: dict) -> dict:
    """Layer 2: weighted-field score with sanity guards."""
    # v1.0.4 (CM-106D FIX C): empty / whitespace-only input authors are ignored everywhere below.
    input_citation = {**input_citation, "authors": [a for a in (input_citation.get("authors") or []) if _author_to_string(a).strip()]}
    input_title = input_citation.get("title") or ""
    cand_title = candidate.get("title") or ""
    title_sim = _title_similarity(input_title, cand_title)

    input_authors = input_citation.get("authors") or []
    cand_authors = candidate.get("authors") or []
    first_author_match = _first_author_match(input_authors, cand_authors)
    other_authors_match = _other_authors_match(input_authors, cand_authors)

    input_year = input_citation.get("year")
    cand_year = candidate.get("year")
    year_match = _year_score(input_year, cand_year)

    input_journal = input_citation.get("journal")
    journal_match = 1.0 if journals_match(input_journal, candidate.get("journal")) else 0.0

    applicable = {
        "title": bool(input_title),
        "first_author": bool(input_authors),
        "year": input_year is not None,
        "journal": bool(input_journal),
        "other_authors": isinstance(input_authors, list) and len(input_authors) >= 2,
    }

    weights = dict(_DEFAULT_WEIGHTS)
    for k, ok in applicable.items():
        if not ok:
            weights[k] = 0.0
    applicable_sum = sum(weights.values())
    if applicable_sum > 0:
        weights = {k: v / applicable_sum for k, v in weights.items()}

    # Short-title adjustment — applied AFTER input-driven redistribution so the
    # "title weight = 0.20 when short" invariant holds. Freed weight is
    # redistributed equally across other applicable fields.
    normalized_input_title = normalize_title(input_title)
    token_count = len(normalized_input_title.split()) if normalized_input_title else 0
    if token_count > 0 and token_count < 5 and applicable["title"]:
        other_applicable = [k for k, ok in applicable.items() if ok and k != "title"]
        if other_applicable:
            freed = weights["title"] - 0.20
            weights["title"] = 0.20
            share = freed / len(other_applicable)
            for k in other_applicable:
                weights[k] += share

    weighted_score = (
        weights["title"] * title_sim
        + weights["first_author"] * first_author_match
        + weights["year"] * year_match
        + weights["journal"] * journal_match
        + weights["other_authors"] * other_authors_match
    )

    # --- Hard sanity guards. Apply in order; first hit wins. ---
    # Year-guard precedence: the year branch fires only when BOTH input_year
    # and cand_year are populated. If cand_year is None, the year branch is
    # skipped and the elif chain falls through to first_author/title_sim
    # guards. Observed at Phase 2.D row_029: predicted year_off_by_more_than_one,
    # actual title_similarity_below_floor because the candidate had no year
    # field. Behavior is correct; this note exists so the precedence is
    # visible to future readers.
    rejected_by: str | None = None
    if input_year is not None and cand_year is not None and abs(int(input_year) - int(cand_year)) > 1:
        rejected_by = "year_off_by_more_than_one"
    elif (
        input_authors
        and cand_authors
        and first_author_match < 1.0
        and title_sim < 0.95
    ):
        rejected_by = "first_author_mismatch_low_title_sim"
    elif (
        input_title
        and not input_authors
        and title_sim < NO_AUTHOR_TITLE_FLOOR
        and not subtitle_allowance(input_title, cand_title)
    ):
        # R1 (v1.0.4): with no input author, the title is the only identity signal.
        rejected_by = "title_similarity_below_floor"
    elif input_title and input_authors and title_sim < 0.70:
        rejected_by = "title_similarity_below_floor"

    score_breakdown = {
        "title_sim": round(title_sim, 4),
        "first_author_match": first_author_match,
        "year_match": year_match,
        "journal_match": journal_match,
        "other_authors_match": round(other_authors_match, 4),
        "weighted_score": round(weighted_score, 4),
        "weights_applied": weights,
        "rejected_by": rejected_by,
    }

    if rejected_by:
        # Phase 1.B refinement 6.2: rejected_by lives ONLY in score_breakdown.
        return {
            "confidence": 0.0,
            "match_quality": "none",
            "score_breakdown": score_breakdown,
            "requires_review": False,
        }

    if weighted_score >= 0.90 and title_sim >= 0.95:
        match_quality = "high"
        requires_review = False
    elif weighted_score >= 0.75:
        match_quality = "medium"
        requires_review = False
    elif weighted_score >= 0.60:
        match_quality = "low"
        requires_review = True
    else:
        match_quality = "none"
        requires_review = False

    # Phase 1.B refinement 6.1: cap at "medium" if <3 populated input fields.
    populated = _count_populated_input_fields(input_citation)
    capped = False
    if populated < 3 and match_quality == "high":
        match_quality = "medium"
        capped = True
        score_breakdown["capped_at_medium_insufficient_input_fields"] = True

    return {
        "confidence": round(weighted_score, 4),
        "match_quality": match_quality,
        "score_breakdown": score_breakdown,
        "requires_review": requires_review,
        "capped_at_medium_insufficient_input_fields": capped,
    }


def score_match(input_citation: dict, candidate: dict) -> dict:
    """Combined entry point: Layer 1 first, then Layer 2."""
    layer1 = check_identifier_match(input_citation, candidate)
    if layer1 is not None:
        return {
            "confidence": layer1["confidence"],
            "match_quality": layer1["match_quality"],
            "score_breakdown": {
                "layer": "identifier",
                "matched_identifier": layer1["matched_identifier"],
            },
            "requires_review": False,
            "capped_at_medium_insufficient_input_fields": False,
        }
    return score_bibliographic_match(input_citation, candidate)


# ---------------------------------------------------------------------------
# Layer 3 — canonical record merging across multi-DB matches
# ---------------------------------------------------------------------------


_AUTHORITY: dict[str, list[str]] = {
    "doi": ["crossref", "openalex", "semantic_scholar", "pubmed", "arxiv"],
    "pmid": ["pubmed", "crossref", "openalex", "semantic_scholar"],
    "arxiv_id": ["arxiv", "semantic_scholar"],
    "openalex_id": ["openalex"],
    "paper_id": ["semantic_scholar"],
    "title": ["crossref", "pubmed", "openalex", "semantic_scholar", "arxiv"],
    "authors": ["crossref", "openalex", "pubmed", "semantic_scholar", "arxiv"],
    "journal": ["crossref", "openalex", "pubmed", "semantic_scholar"],
    "journal_iso_abbrev": ["pubmed"],
    "volume": ["crossref", "pubmed", "openalex"],
    "issue": ["crossref", "pubmed", "openalex"],
    "pages": ["crossref", "pubmed", "openalex"],
    "abstract": ["pubmed", "semantic_scholar", "openalex"],
    "type": ["crossref", "openalex", "pubmed"],
}


def _by_source(records: list[dict]) -> dict[str, dict]:
    """Group input records by their `source` field. Last write wins on duplicates."""
    out: dict[str, dict] = {}
    for r in records:
        if not isinstance(r, dict):
            continue
        src = r.get("source")
        if not src:
            continue
        out[src] = r
    return out


_PAGES_FIRST_INT_RE = re.compile(r"\d+")


def _pages_first_int(pages: str | None) -> int | None:
    if not pages:
        return None
    m = _PAGES_FIRST_INT_RE.search(str(pages))
    if not m:
        return None
    try:
        return int(m.group(0))
    except ValueError:
        return None


def _norm_string_for_compare(s: Any) -> str:
    if s is None:
        return ""
    s = _nfkd_fold(str(s)).lower()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _authors_to_surname_list(authors: list | None) -> list[str]:
    if not authors:
        return []
    out: list[str] = []
    for a in authors:
        sn = normalize_author_surname(_author_to_string(a))
        if sn:
            out.append(sn)
    return out


def _values_disagree(field: str, canonical: Any, other: Any) -> bool:
    """Field-specific equality test. True if `other` disagrees with `canonical`."""
    if canonical is None or other is None:
        return False
    if field in {"doi", "pmid", "arxiv_id", "openalex_id", "paper_id"}:
        a = _normalize_simple_id(str(canonical))
        b = _normalize_simple_id(str(other))
        if field == "doi":
            a = normalize_doi(str(canonical))
            b = normalize_doi(str(other))
        elif field == "pmid":
            a = _normalize_pmid(canonical)
            b = _normalize_pmid(other)
        elif field == "arxiv_id":
            a = _normalize_arxiv(str(canonical))
            b = _normalize_arxiv(str(other))
        return a != b
    if field == "title":
        return _norm_string_for_compare(canonical) != _norm_string_for_compare(other)
    if field == "journal":
        return not journals_match(str(canonical), str(other))
    if field == "journal_iso_abbrev":
        return _norm_string_for_compare(canonical) != _norm_string_for_compare(other)
    if field == "authors":
        return _authors_to_surname_list(canonical) != _authors_to_surname_list(other)
    if field == "type":
        return _norm_string_for_compare(canonical) != _norm_string_for_compare(other)
    if field in {"volume", "issue"}:
        return _norm_string_for_compare(canonical) != _norm_string_for_compare(other)
    if field == "pages":
        a = _pages_first_int(canonical)
        b = _pages_first_int(other)
        if a is None or b is None:
            return False
        return a != b
    if field == "abstract":
        return _norm_string_for_compare(canonical) != _norm_string_for_compare(other)
    return canonical != other


def _resolve_by_authority(
    field: str,
    by_source: dict[str, dict],
    authority: list[str],
) -> tuple[Any, str | None, list[tuple[str, Any]]]:
    """Walk authority order; return (canonical_value, canonical_source, others_nonnull).

    `others_nonnull` are (source, value) tuples for lower-authority DBs that
    supplied a non-null value — used to detect disagreements.
    """
    canonical: Any = None
    canonical_source: str | None = None
    others: list[tuple[str, Any]] = []
    for src in authority:
        rec = by_source.get(src)
        if not rec:
            continue
        val = rec.get(field)
        if val is None or (isinstance(val, (list, str)) and len(val) == 0):
            continue
        if canonical is None:
            canonical = val
            canonical_source = src
        else:
            others.append((src, val))
    return canonical, canonical_source, others


def _earliest_year(by_source: dict[str, dict]) -> tuple[int | None, dict[str, int]]:
    """Return (earliest_year, per_db_years)."""
    ys: dict[str, int] = {}
    for src, rec in by_source.items():
        y = rec.get("year")
        if isinstance(y, int):
            ys[src] = y
    if not ys:
        return None, {}
    return min(ys.values()), ys


def _citation_counts(by_source: dict[str, dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for src in ("openalex", "semantic_scholar"):
        rec = by_source.get(src)
        if rec and isinstance(rec.get("citation_count"), int):
            out[src] = rec["citation_count"]
    return out


def merge_canonical_records(records: list[dict]) -> dict:
    """Layer 3: merge per-DB normalized records into a canonical + discrepancy list.

    Returns {"canonical": dict, "discrepancies": list[dict]}.
    """
    by_source = _by_source(records)
    canonical: dict[str, Any] = {}
    discrepancies: list[dict] = []

    for field, authority in _AUTHORITY.items():
        value, source, others = _resolve_by_authority(field, by_source, authority)
        canonical[field] = value
        if value is not None:
            disagreeing: dict[str, Any] = {}
            for src, other_val in others:
                if _values_disagree(field, value, other_val):
                    disagreeing[src] = other_val
            if disagreeing:
                values_map: dict[str, Any] = {source: value} if source else {}
                values_map.update(disagreeing)
                discrepancies.append({
                    "field": field,
                    "values": values_map,
                    "resolved_to": value,
                    "rule": "highest_authority_db",
                })

    # Year: earliest non-null across all DBs.
    earliest, per_db_years = _earliest_year(by_source)
    canonical["year"] = earliest
    if earliest is not None and per_db_years:
        disagreeing = {
            src: y for src, y in per_db_years.items()
            if abs(y - earliest) > 1
        }
        if disagreeing:
            values_map = dict(per_db_years)
            discrepancies.append({
                "field": "year",
                "values": values_map,
                "resolved_to": earliest,
                "rule": "earliest_non_null_year",
            })

    # Citation count: report both, flag if >20% relative difference.
    counts = _citation_counts(by_source)
    if counts:
        canonical["citation_count"] = counts
        oa = counts.get("openalex")
        ss = counts.get("semantic_scholar")
        if oa is not None and ss is not None and max(oa, ss) > 0:
            denom = max(oa, ss)
            if abs(oa - ss) / denom > 0.20:
                discrepancies.append({
                    "field": "citation_count",
                    "values": counts,
                    "resolved_to": counts,
                    "rule": "report_both_diff_gt_20pct",
                })
    else:
        canonical["citation_count"] = None

    # Sources list, for traceability.
    canonical["sources"] = sorted(by_source.keys())

    return {"canonical": canonical, "discrepancies": discrepancies}
