"""MCP server (stdio) for citeidentity.

Phase 1.B tools:
  - verifyCitation        — multi-DB verification with Layer 3 canonical merge
  - bulkVerifyCitations   — batch wrapper around verifyCitation
  - resolveIdentifier     — cross-DB identifier mapping
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

import httpx
from mcp.server.fastmcp import Context, FastMCP

from . import input_check, title_rule
from .cache import Cache, make_cache_key
from .config import RateConfig, load_rate_config
from .log_redaction import redact_query_string_in_text
from .pacing import RateBudgetExhausted, RatePacer, budget
from .databases._reply import check_records
from .databases.arxiv import ArxivClient, ArxivRateLimited, ArxivSpacing
from .databases.crossref import CrossrefClient
from .databases.openalex import OpenAlexClient, _extract_openalex_id
from .databases.pubmed import _RATE_LIMIT_WITHOUT_KEY as _PUBMED_KEYLESS_RATE
from .databases.pubmed import PubMedClient
from .databases.pubmed import _api_key as _ncbi_api_key
from .databases.semantic_scholar import SemanticScholarClient
from .scoring import (
    SAME_WORK_TITLE_FLOOR,
    _normalize_arxiv,
    _normalize_pmid,
    _title_similarity,
    clean_pmid,
    merge_canonical_records,
    normalize_author_surname,
    normalize_doi,
    normalize_title,
    parse_author_string,
    score_bibliographic_match,
    score_match,
    subtitle_allowance,
    one_more_number,
    title_numbers_differ,
)
from .title_rule import best_title, title_verdict, usable_title
from .title_text import split_mark

logger = logging.getLogger("citeidentity")

# 14 days for confirmed matches, 24 hours for no-match outcomes (Phase 1.B refinement).
_TTL_MATCH = 14 * 24 * 60 * 60
_TTL_NO_MATCH = 24 * 60 * 60
_TTL_RESOLVE = 14 * 24 * 60 * 60

_ALL_DB_SOURCES = ("crossref", "pubmed", "openalex", "semantic_scholar", "arxiv")
_BULK_MAX_CITATIONS = 200
_BULK_CONCURRENCY = 10


# ---------------------------------------------------------------------------
# Shared dependencies (instantiated in the server lifespan)
# ---------------------------------------------------------------------------


@dataclass
class AppContext:
    crossref: CrossrefClient
    pubmed: PubMedClient
    openalex: OpenAlexClient
    semantic_scholar: SemanticScholarClient
    arxiv: ArxivClient
    cache: Cache
    rates: RateConfig = field(default_factory=RateConfig)


def _budget_warning(db_name: str) -> dict:
    """v1.0.5 (C4): the warning a database gets when the call's time budget ran out."""
    return {"source": db_name, "level": "warning", "message": f"{db_name} skipped: rate budget exhausted"}


def _disabled_warning(db_name: str) -> dict:
    """v1.1.0: a database that is switched off is reported, not left out in silence."""
    return {"source": db_name, "level": "warning", "message": f"{db_name} not queried: it is disabled (no API key set)"}


def _unusable_warning(field_name: str, value: Any) -> dict:
    return {"source": "input", "level": "warning",
            "message": f"the {field_name} {str(value)[:40]!r} could not be read as a {field_name} and was not used"}


@dataclass
class ProcessPacing:
    """Pacing state that must exist once per process (v1.0.5, CM-108F).

    The HTTP transport runs stateless: the SDK enters the tool lifespan once per
    POST /mcp, so anything built inside the lifespan is per request. The rates and
    the pacing state therefore live here, built once before the server starts
    serving and injected into the clients each lifespan entry builds. RatePacer
    holds no event-loop object; ArxivSpacing's asyncio.Lock binds to the serving
    loop on first contended use, and a process serves from one loop.
    """

    rates: RateConfig
    crossref_query: RatePacer
    crossref_single: RatePacer
    pubmed: RatePacer
    semantic_scholar: RatePacer
    arxiv_spacing: ArxivSpacing


def build_process_pacing(rates: RateConfig | None = None) -> ProcessPacing:
    """Load the rate configuration (unless given) and build the per-process pacing state.

    Raises ConfigError naming the variable when a setting is invalid; callers do
    this before serving, so a bad setting stops the process at startup.
    """
    if rates is None:
        rates = load_rate_config()
    return ProcessPacing(
        rates=rates,
        crossref_query=RatePacer(rates.crossref_query),
        crossref_single=RatePacer(rates.crossref_single),
        # Keyless PubMed stays at 3 req/sec; with a key, the configured rate.
        pubmed=RatePacer(rates.pubmed if _ncbi_api_key() else _PUBMED_KEYLESS_RATE),
        semantic_scholar=RatePacer(rates.semantic_scholar),
        arxiv_spacing=ArxivSpacing(),
    )


_process_pacing: ProcessPacing | None = None


def default_process_pacing() -> ProcessPacing:
    """The stdio transport's process-wide pacing state, built on first use."""
    global _process_pacing
    if _process_pacing is None:
        _process_pacing = build_process_pacing()
    return _process_pacing


def build_lifespan(
    pacing: ProcessPacing | None = None,
) -> Callable[[FastMCP], AsyncIterator[AppContext]]:
    """Return the tool lifespan, sharing ``pacing`` across every entry.

    The HTTP app passes the state it built at construction; stdio passes none and
    uses ``default_process_pacing()``. Clients and the cache stay per entry (as
    before); only the pacing state is shared.
    """

    @asynccontextmanager
    async def lifespan(server: FastMCP) -> AsyncIterator[AppContext]:
        p = pacing if pacing is not None else default_process_pacing()
        crossref = CrossrefClient(query_pacer=p.crossref_query, single_pacer=p.crossref_single)
        pubmed = PubMedClient(pacer=p.pubmed)
        openalex = OpenAlexClient()
        semantic_scholar = SemanticScholarClient(pacer=p.semantic_scholar)
        arxiv = ArxivClient(spacing=p.arxiv_spacing)
        cache = Cache()
        await cache.init()
        try:
            yield AppContext(
                crossref=crossref,
                pubmed=pubmed,
                openalex=openalex,
                semantic_scholar=semantic_scholar,
                arxiv=arxiv,
                cache=cache,
                rates=p.rates,
            )
        finally:
            await asyncio.gather(
                crossref.aclose(),
                pubmed.aclose(),
                openalex.aclose(),
                semantic_scholar.aclose(),
                arxiv.aclose(),
                return_exceptions=True,
            )
            await cache.close()

    return lifespan


_app_lifespan = build_lifespan()


# TODO(v1.1): consolidate per-tool entry logging via a wrapper adapter when tool count grows past 5–6.
def register_tools(target: FastMCP) -> None:
    """Register the three Phase 1.B tools on the given FastMCP instance.

    Called for the module-global stdio mcp below; called again from the HTTP
    transport on its own FastMCP wired with token_verifier + auth.
    """
    target.tool(
        name="verifyCitation",
        description=(
            "Verify a citation against five databases (Crossref, PubMed, OpenAlex, "
            "Semantic Scholar, arXiv) in parallel. Provide at least one of doi, pmid, "
            "or title. Returns match quality, canonical record, inter-DB discrepancies, "
            "and per-DB confirmation status. "
            "Set force_refresh=true to bypass the read-cache and force a fresh DB "
            "roundtrip; results are still written to cache for subsequent normal calls. "
            "Use only for testing, validation, or after known upstream-DB updates."
        ),
    )(verify_citation_tool)
    target.tool(
        name="bulkVerifyCitations",
        description=(
            "Verify up to 200 citations in parallel against all configured databases. "
            "Returns a list of per-citation results in input order plus a summary "
            "(counts by match quality, cache hits, elapsed seconds). "
            "Set force_refresh=true to bypass the read-cache for every citation in the "
            "batch and force fresh DB roundtrips; results are still written to cache for "
            "subsequent normal calls. Use only for testing, validation, or after known "
            "upstream-DB updates."
        ),
    )(bulk_verify_citations_tool)
    target.tool(
        name="resolveIdentifier",
        description=(
            "Cross-convert paper identifiers across DOI, PMID, arXiv ID, OpenAlex Work ID, "
            "and Semantic Scholar paper ID. Specify the source identifier and its type; "
            "returns the corresponding identifiers in each requested target system. "
            "Set force_refresh=true to bypass the read-cache and force a fresh DB "
            "roundtrip; results are still written to cache for subsequent normal calls. "
            "Use only for testing, validation, or after known upstream-DB updates."
        ),
    )(resolve_identifier_tool)


mcp = FastMCP("citeidentity", lifespan=_app_lifespan)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _empty_canonical_from_input(input_citation: dict) -> dict:
    raw_authors = input_citation.get("authors") or []
    authors: list[dict] = []
    for a in raw_authors:
        if isinstance(a, str):
            surname, given = parse_author_string(a)
            authors.append({"family": surname, "given": given})
        else:
            authors.append(a)
    return {
        "doi": input_citation.get("doi"),
        "pmid": input_citation.get("pmid"),
        "arxiv_id": input_citation.get("arxiv_id"),
        "openalex_id": None,
        "paper_id": None,
        "title": input_citation.get("title"),
        "authors": authors or None,
        "year": input_citation.get("year"),
        "journal": input_citation.get("journal"),
        "journal_iso_abbrev": None,
        "volume": input_citation.get("volume"),
        "issue": input_citation.get("issue"),
        "pages": input_citation.get("pages"),
        "abstract": None,
        "citation_count": None,
        "type": None,
        "sources": [],
    }


def _read(db_name: str, records: list[dict] | None) -> list[dict]:
    check_records(records or [], db_name)
    return records or []


def _first_author_str(input_citation: dict) -> str | None:
    authors = input_citation.get("authors") or []
    if not authors:
        return None
    a0 = authors[0]
    if isinstance(a0, str):
        return normalize_author_surname(a0) or None
    if isinstance(a0, dict):
        s = f"{a0.get('family','')}, {a0.get('given','')}"
        return normalize_author_surname(s) or None
    return None


# ---------------------------------------------------------------------------
# Per-DB fetch
# ---------------------------------------------------------------------------


async def _fetch_from_db(
    db_name: str,
    client: Any,
    input_citation: dict,
    first_author: str | None,
) -> tuple[str, str, list[dict] | None, Exception | None]:
    """Return (db_name, strategy, candidates, error). strategy ∈ {doi, pmid, arxiv_id, metadata}."""
    doi = input_citation.get("doi")
    pmid = input_citation.get("pmid")
    arxiv_id = input_citation.get("arxiv_id")
    title = input_citation.get("title")
    year = input_citation.get("year")
    journal = input_citation.get("journal")

    try:
        if arxiv_id and db_name == "arxiv":
            # v1.1.0: by its own identifier even beside a DOI, so the two can be compared.
            rec = await client.search_by_arxiv_id(arxiv_id)
            return db_name, "arxiv_id", _read(db_name, [rec] if rec else []), None
        if doi:
            if hasattr(client, "search_by_doi"):
                rec = await client.search_by_doi(doi)
                return db_name, "doi", _read(db_name, [rec] if rec else []), None
            return db_name, "doi", [], None
        if pmid:
            if db_name in ("pubmed", "semantic_scholar"):
                rec = await client.search_by_pmid(pmid)
                return db_name, "pmid", _read(db_name, [rec] if rec else []), None
            # Fall through to metadata search for DBs without PMID lookup.
        # Metadata fall-back path.
        if not title:
            return db_name, "metadata", [], None
        if db_name == "semantic_scholar":
            cands = await client.search_by_metadata(
                title=title,
                author=first_author,
                year=year,
                rows=5,
            )
        elif db_name == "arxiv":
            cands = await client.search_by_metadata(
                title=title,
                author=first_author,
                year=year,
                rows=5,
            )
        else:
            cands = await client.search_by_metadata(
                title=title,
                author=first_author,
                year=year,
                journal=journal,
                rows=5,
            )
        return db_name, "metadata", _read(db_name, cands), None
    except ArxivRateLimited as e:
        # Soft signal for the caller — arXiv being rate-limited is routine and
        # not a "DB failed" condition.
        return db_name, "rate_limited", None, e
    except RateBudgetExhausted as e:
        # v1.0.5 (C4): the call's time budget ran out before this database's
        # request could start. Reported as skipped; the call carries on.
        return db_name, "budget", None, e
    except Exception as e:  # noqa: BLE001 — v1.0.5 (C5): one database never fails the call
        # CancelledError is a BaseException and still propagates.
        return db_name, "error", None, e


# ---------------------------------------------------------------------------
# verifyCitation core
# ---------------------------------------------------------------------------


async def verify_citation(
    input_citation: dict,
    crossref: CrossrefClient,
    cache: Cache,
    pubmed: PubMedClient | None = None,
    openalex: OpenAlexClient | None = None,
    semantic_scholar: SemanticScholarClient | None = None,
    arxiv: ArxivClient | None = None,
    force_refresh: bool = False,
    budget_seconds: float | None = None,
) -> dict:
    """verifyCitation under a time budget (v1.0.5).

    ``budget_seconds`` sets the call's deadline unless an enclosing call (a bulk
    call) already set one; ``None`` means no budget. See ``_verify_citation``.
    """
    with budget(budget_seconds):
        return await _verify_citation(
            input_citation, crossref, cache,
            pubmed=pubmed, openalex=openalex, semantic_scholar=semantic_scholar,
            arxiv=arxiv, force_refresh=force_refresh,
        )


# Which databases can look an identifier up. Crossref and OpenAlex are asked by title when
# only a PMID or an arXiv ID is supplied.
_LOOKUP_DBS = {
    "doi": ("crossref", "pubmed", "openalex", "semantic_scholar"),
    "pmid": ("pubmed", "semantic_scholar"),
    "arxiv_id": ("arxiv",),
}
# v1.1.0 (CM-112B R4): follow-up searches leave Semantic Scholar out; its rate limit is the
# bottleneck of a call. arXiv stays opt-in.
_FOLLOW_UP_DBS = ("crossref", "pubmed", "openalex")
_SHORT_TITLE_WORDS = 4
_ID_NAMES = {"doi": "DOI", "pmid": "PMID", "arxiv_id": "arXiv ID"}


def _usable_input(citation: dict) -> tuple[dict, list[dict]]:
    """The citation in the form the lookups and comparisons use, and a warning for every
    supplied field that cannot be used. Absent and empty fields are left out."""
    out = dict(citation)
    warnings: list[dict] = []

    def use(key: str, value: Any, name: str) -> None:
        if value is None:
            warnings.append(_unusable_warning(name, citation[key]))
            out.pop(key)
        else:
            out[key] = value

    for key in list(out):
        if isinstance(out[key], (list, tuple)) and key == "authors":
            out[key] = [a for a in out[key] if not (a is None or isinstance(a, str) and not a.strip())]
        if out[key] is None or out[key] == [] or isinstance(out[key], str) and not out[key].strip():
            del out[key]
    if "doi" in out:
        use("doi", normalize_doi(str(out["doi"])) or None, "DOI")
    if "pmid" in out:
        use("pmid", clean_pmid(out["pmid"]), "PMID")
    if "arxiv_id" in out:
        use("arxiv_id", input_check.clean_arxiv(out["arxiv_id"]) or None, "arXiv ID")
    if "title" in out:
        use("title", usable_title(out["title"]), "title")
    if "year" in out:
        try:
            use("year", int(str(out["year"]).strip()), "year")
        except ValueError:
            use("year", None, "year")
    if "journal" in out:
        use("journal", out["journal"] if isinstance(out["journal"], str) else None, "journal")
    if isinstance(out.get("authors"), (str, dict)):
        out["authors"] = [out["authors"]]
    if "authors" in out:
        given = out["authors"] if isinstance(out["authors"], (list, tuple)) else []
        names = [a for a in given if isinstance(a, str) or (
            isinstance(a, dict) and all(isinstance(v, (str, type(None))) for v in a.values()))]
        if len(names) < len(given) or not names:
            warnings.append(_unusable_warning("authors", out["authors"]))
        out["authors"] = names
    return out, warnings


@dataclass
class _Run:
    """What one verifyCitation call asked for, and what came back."""

    clients: dict[str, Any]
    warnings: list[dict]
    queried: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # refused by the call's time budget
    rate_limited: list[str] = field(default_factory=list)  # arXiv only; not in databases_failed
    asked: dict[str, set[str]] = field(default_factory=dict)  # identifier kind -> databases asked
    looked_up: dict[str, list[dict]] = field(default_factory=dict)  # database -> records by identifier
    by_title: dict[str, list[dict]] = field(default_factory=dict)  # database -> records by title search

    @property
    def degraded(self) -> bool:
        return bool(self.failed or self.rate_limited)

    def broken(self, db_name: str) -> bool:
        return db_name in self.failed or db_name in self.rate_limited

    def note(self, db_name: str, strategy: str, candidates: list[dict] | None, error: Exception | None) -> list[dict] | None:
        """Record one database's answer. Returns its records, or None when it did not answer."""
        if db_name not in self.queried:
            self.queried.append(db_name)
        if strategy == "rate_limited":
            # Soft warning — does NOT enter databases_failed.
            self.rate_limited.append(db_name)
            self.warnings.append({
                "source": db_name,
                "level": "warning",
                "message": f"{db_name} rate-limited; result may be incomplete",
            })
            return None
        if error is None:
            return candidates or []
        if db_name not in self.failed:
            self.failed.append(db_name)
        if strategy == "budget":
            self.skipped.append(db_name)
            self.warnings.append(_budget_warning(db_name))
            return None
        detail = f"{type(error).__name__}: {redact_query_string_in_text(str(error))}"
        self.warnings.append({
            "source": db_name,
            "level": "error",
            "message": f"{db_name} request failed: {detail}",
        })
        # v1.0.5 (CM-108F P7): logged once, redacted, as resolveIdentifier does.
        logger.warning("verifyCitation: %s failed: %s", db_name, detail)
        return None

    async def fetch(self, citation: dict, db_names: list[str]) -> dict[str, tuple[str, list[dict]]]:
        """Ask the databases at the same time; the answers of those that gave one."""
        first_author = _first_author_str(citation)
        answers = await asyncio.gather(*[
            _fetch_from_db(name, self.clients[name], citation, first_author) for name in db_names])
        out = {}
        for name, strategy, candidates, error in answers:
            records = self.note(name, strategy, candidates, error)
            if records is not None:
                out[name] = (strategy, records)
        return out

    def holders(self, kind: str, value: Any) -> dict[str, dict]:
        """Per database, the first record received that carries this identifier."""
        out: dict[str, dict] = {}
        for name in self.clients:
            for record in self.looked_up.get(name, []) + self.by_title.get(name, []):
                if input_check.carries(record, kind, value):
                    out[name] = record
                    break
        return out

    def not_answered(self, kind: str) -> bool:
        """True when some database that was asked for this identifier did not answer, or none was asked."""
        asked = self.asked.get(kind)
        return not asked or any(self.broken(name) for name in asked)


@dataclass
class _TitleMatches:
    """Title-search candidates sorted by what may be done with them."""

    accepted: dict[str, tuple[dict, dict]] = field(default_factory=dict)  # database -> (score, record)
    possible: list[tuple[float, dict, dict]] = field(default_factory=list)  # (title similarity, score, record)
    rejected: list[dict] = field(default_factory=list)  # scores

    def best_possible(self) -> tuple[float, dict, dict] | None:
        return max(self.possible, key=lambda p: p[0]) if self.possible else None


def _match_titles(citation: dict, by_title: dict[str, list[dict]], exclude: Callable[[dict], bool] = lambda r: False) -> _TitleMatches:
    """Score every candidate on its bibliographic fields and apply the title rule.

    v1.1.0 (CM-112B f): a candidate is accepted only when its score passes, as before, and
    the title rule says "agree". One whose title is in the review band, and whose supplied
    author and year do not rule it out, is only reported.
    """
    out = _TitleMatches()
    wanted = {k: v for k, v in citation.items() if k not in input_check.IDENTIFIERS}
    for db_name, candidates in by_title.items():
        accepted, rejected = [], []
        for record in candidates:
            if exclude(record):
                continue
            score = score_bibliographic_match(wanted, record)
            verdict = title_verdict(wanted.get("title"), record.get("title"))
            if verdict == title_rule.AGREE and input_check.is_notice_for(wanted.get("title"), [record]):
                verdict = title_rule.REVIEW
            if score["match_quality"] != "none" and verdict == title_rule.AGREE:
                accepted.append((score, record))
                continue
            if verdict == title_rule.REVIEW and score["score_breakdown"]["rejected_by"] in (None, "title_similarity_below_floor"):
                out.possible.append((score["score_breakdown"]["title_sim"], score, record))
            rejected.append(score)
        if accepted:
            out.accepted[db_name] = max(accepted, key=lambda a: a[0]["confidence"])
        elif rejected:
            out.rejected.append(max(rejected, key=lambda s: s["confidence"]))
    return out


def _merged(matched: dict[str, tuple[dict, dict]], best_db: str, warnings: list[dict]) -> dict:
    """Same-work filter (R3, v1.0.4) and Layer 3 merge of (score, record) per database."""
    best_score, best_record = matched[best_db]
    best_title_text = best_record.get("title")
    kept: dict[str, tuple[dict, dict]] = {}
    for db_name, (score, record) in matched.items():
        other_title = record.get("title")
        if (
            db_name == best_db
            or not normalize_title(other_title or "")
            or not normalize_title(best_title_text or "")
            or (not title_numbers_differ(best_title_text, other_title)
                and (_title_similarity(best_title_text, other_title) >= SAME_WORK_TITLE_FLOOR
                     or subtitle_allowance(best_title_text, other_title)))
        ):
            kept[db_name] = (score, record)
            continue
        warnings.append({
            "source": "merge",
            "level": "warning",
            "message": f"excluded_{db_name}_title_disagrees_with_best_match",
        })
    records = [record for _, record in kept.values()]
    marks = dict.fromkeys(m for r in records if r.get("title") and (m := split_mark(r["title"])[1]))
    for mark in marks:
        warnings.append({"source": "input_check", "level": "warning", "message": f'the title on record carries the mark "{mark}"'})
    merge = merge_canonical_records(records)
    # If any DB's scorer capped the result, surface a warning.
    if best_score.get("match_quality") == "medium" and any(
            s.get("capped_at_medium_insufficient_input_fields", False) for s, _ in kept.values()):
        warnings.append({"source": "scorer", "message": "capped_at_medium_insufficient_input_fields"})
    return {
        "verified": best_score.get("match_quality") in ("high", "medium", "low"),
        "confidence": best_score.get("confidence", 0.0),
        "match_quality": best_score.get("match_quality", "none"),
        "databases_confirmed": sorted(kept),
        "canonical": merge["canonical"],
        "discrepancies": merge["discrepancies"],
        "requires_review": best_score.get("requires_review", False),
        "score_breakdown": best_score.get("score_breakdown"),
        "records": records,
    }


def _one_work(accepted: dict[str, tuple[dict, dict]], warnings: list[dict],
              kept: dict[str, tuple[dict, dict]] | None = None) -> dict[str, tuple[dict, dict]]:
    """``kept`` (the best match, or a second identifier's record) and those of ``accepted`` that are the
    same work. v1.1.0: a record with another DOI or PMID than any record already kept is another
    work, however alike the titles; so is a notice, or another part or edition."""
    kept = dict(kept or {})
    for name, (score, record) in accepted.items():
        if name in kept:
            continue
        if input_check.another_work(record, [r for _, r in kept.values()]):
            warnings.append({"source": "merge", "level": "warning",
                             "message": f"excluded_{name}_record_is_another_work_with_a_similar_title"})
        else:
            kept[name] = (score, record)
    return kept


def _best_match(accepted: dict[str, tuple[dict, dict]]) -> str:
    return max(accepted, key=lambda n: (accepted[n][0]["confidence"], accepted[n][0]["score_breakdown"]["title_sim"]))


def _needs_review(result: dict, note: str, warnings: list[dict]) -> None:
    """The reason as a warning; a match becomes one that a person should look at, never better
    than "medium"."""
    if result["verified"]:
        result["requires_review"] = True
        if result["match_quality"] == "high":
            result["match_quality"] = "medium"
    warnings.append({"source": "input_check", "level": "warning", "message": note})


async def _verify_citation(
    input_citation: dict,
    crossref: CrossrefClient,
    cache: Cache,
    pubmed: PubMedClient | None = None,
    openalex: OpenAlexClient | None = None,
    semantic_scholar: SemanticScholarClient | None = None,
    arxiv: ArxivClient | None = None,
    force_refresh: bool = False,
) -> dict:
    """verifyCitation: ask the databases, compare what they hold with what was supplied, merge.

    ``verified: true`` means that one real work was identified and that no supplied title or
    identifier points to a different work. It does not mean that every field is correct;
    ``input_check`` lists what differs (v1.1.0, CM-112B).

    When ``force_refresh=True`` the read-cache is bypassed and a fresh DB
    roundtrip is performed; the result is still written to cache on the way out.
    """
    # Input validation
    if not isinstance(input_citation, dict):
        return {"error": "citation_must_be_an_object", "message": "Each citation must be an object with named fields."}
    if not (input_citation.get("doi") or input_citation.get("pmid") or input_citation.get("title")):
        return {
            "error": "at_least_one_of_doi_pmid_title_required",
            "message": "verifyCitation requires at least one of: doi, pmid, title.",
        }

    cache_key = make_cache_key(input_citation)
    if not force_refresh:
        cached = await cache.get(cache_key)
        if cached is not None:
            warnings = list(cached.get("warnings") or [])
            warnings.append({"source": "cache"})
            cached["warnings"] = warnings
            return cached

    citation, warnings = _usable_input(input_citation)
    clients: dict[str, Any] = {"crossref": crossref}
    run = _Run(clients, warnings)
    if pubmed is not None:
        clients["pubmed"] = pubmed
    if openalex is not None:
        if getattr(openalex, "enabled", True):
            clients["openalex"] = openalex
        else:
            run.failed.append("openalex")
            warnings.append(_disabled_warning("openalex"))
    if semantic_scholar is not None:
        clients["semantic_scholar"] = semantic_scholar
    # Phase 1.B.1: arXiv is opt-in. Only consult arXiv when the input carries
    # an explicit arxiv_id — for DOI/PMID/title inputs arXiv's coverage of
    # biomedical work is near-zero and the rate-limit cost is not worth it.
    if arxiv is not None and citation.get("arxiv_id"):
        clients["arxiv"] = arxiv

    # First round: every database, by the first supplied identifier it can look up, else by title.
    supplied = [k for k in input_check.IDENTIFIERS if citation.get(k)]
    for kind in supplied:
        if kind == supplied[0] or kind == "arxiv_id":
            run.asked[kind] = {n for n in _LOOKUP_DBS[kind] if n in clients or run.broken(n)}
    for name, (strategy, records) in (await run.fetch(citation, list(clients))).items():
        if strategy != "metadata":
            run.looked_up[name] = records
        elif citation.get("title"):
            run.by_title[name] = records

    outcome = await _decide(citation, supplied, run)
    records = outcome.pop("records")
    check = outcome.pop("check")
    result = {
        "verified": outcome["verified"],
        "confidence": outcome["confidence"],
        "match_quality": outcome["match_quality"],
        "databases_confirmed": outcome["databases_confirmed"],
        "databases_queried": sorted(run.queried),
        "databases_failed": sorted(run.failed),
        "canonical": outcome["canonical"] or _empty_canonical_from_input(input_citation),
        "discrepancies": outcome["discrepancies"],
        "requires_review": outcome["requires_review"],
        "warnings": warnings,
        "score_breakdown": outcome["score_breakdown"],
        "input_check": None,
    }
    if not (input_check.nothing_to_compare(citation) and check["status"] == input_check.AGREES):
        result["input_check"] = input_check.build(citation, check.pop("status"), records, **check)

    # Cache. A result with a budget skip reflects this call's budget, not the databases, and is
    # not kept (CM-108F P3). v1.1.0: neither is anything short of a match when a database failed
    # or was rate-limited, because the miss would outlast the failure. A match keeps 14 days
    # when every database answered (C6) and every supplied identifier was found, else 24 hours.
    if run.skipped or (run.degraded and not result["verified"]):
        return result
    lasting = result["verified"] and not run.degraded and not check["not_found"]
    await cache.set(cache_key, result, type_="verify_citation_result",
                    ttl_seconds=_TTL_MATCH if lasting else _TTL_NO_MATCH)
    return result


async def _decide(citation: dict, supplied: list[str], run: _Run) -> dict:
    """Which record the citation names, if any. Returns the result fields plus ``records`` (what
    the supplied fields are compared with) and ``check`` (arguments for input_check.build)."""
    check: dict[str, Any] = {"status": None, "kind": None, "not_found": [], "not_checked": [],
                             "others": [], "title_search": None}

    # The first supplied identifier that a database holds decides which record to compare.
    for kind in supplied:
        held = run.holders(kind, citation[kind])
        if not held and (check["not_found"] or check["not_checked"]):
            held = await _look_up(kind, citation[kind], run)
        if held:
            check["kind"] = kind
            return await _decide_by_identifier(citation, supplied, kind, held, run, check)
        if run.not_answered(kind):
            check["not_checked"].append(kind)
        else:
            check["not_found"].append(kind)
    return await _decide_by_title(citation, run, check)


async def _look_up(kind: str, value: Any, run: _Run) -> dict[str, dict]:
    """One more request for a second identifier: a PMID at PubMed. An arXiv ID was already
    asked for in the first round. Semantic Scholar is left out, as in every follow-up."""
    if kind == "pmid" and "pubmed" in run.clients:
        # Semantic Scholar is not asked here, but when it already failed "not found" is not certain.
        run.asked[kind] = {"pubmed"} | ({"semantic_scholar"} if run.broken("semantic_scholar") else set())
        if not run.broken("pubmed"):
            for name, (_, records) in (await run.fetch({kind: value}, ["pubmed"])).items():
                run.looked_up[name] = run.looked_up.get(name, []) + records
    return run.holders(kind, value)


async def _search_titles(citation: dict, run: _Run, without_year: bool = False) -> dict[str, list[dict]]:
    """Search by title, ignoring every identifier, in the follow-up databases that did not do so
    in the first round (all of them for the search without the year)."""
    wanted = {k: v for k, v in citation.items()
              if k not in input_check.IDENTIFIERS and not (without_year and k == "year")}
    names = [n for n in _FOLLOW_UP_DBS
             if n in run.clients and not run.broken(n) and (without_year or n not in run.by_title)]
    return {name: records for name, (_, records) in (await run.fetch(wanted, names)).items()}


def _title_search_report(citation: dict, searched: dict[str, list[dict]], run: _Run, record: dict | None) -> dict:
    return {
        "databases": sorted(searched),
        "failed": sorted(n for n in run.failed if n not in run.skipped),
        "skipped": sorted(run.skipped),
        "record": input_check.brief(record, citation.get("title")),
    }


async def _decide_by_identifier(
    citation: dict, supplied: list[str], kind: str, held: dict[str, dict], run: _Run, check: dict,
) -> dict:
    """An identifier was found: its record, or records, against the supplied title and the other
    supplied identifiers."""
    title = citation.get("title")
    records = list(held.values())
    score = score_match({kind: citation[kind]}, records[0])
    best = best_title(title, [r.get("title") for r in records])
    best_db = next((n for n, r in held.items() if best and r.get("title") == best[2]), next(iter(held)))
    matched = {name: (score, record) for name, record in held.items()}
    verdict = best[0] if best else None
    notice = input_check.is_notice_for(title, records) if best else None
    if notice and verdict == title_rule.AGREE:
        verdict = title_rule.REVIEW  # the title is that of the work the notice is about

    # The other supplied identifiers must not belong to a different work.
    clash: dict | None = None
    apart: list[tuple[str, Any]] = []

    def unlike(record: dict) -> bool:
        """The record is a notice about the others, or its title does not agree with theirs."""
        same = best_title(record.get("title"), [r.get("title") for r in records])
        return input_check.only_one_is_a_notice(record, records[0]) or same is not None and same[0] != title_rule.AGREE

    for other in supplied[supplied.index(kind) + 1:]:
        outcome, record = await _compare_identifier(other, citation[other], records, run)
        if outcome == title_rule.AGREE:
            continue
        if outcome == title_rule.REVIEW:
            if title and verdict != title_rule.AGREE and title_verdict(title, record.get("title")) == title_rule.AGREE \
                    and not input_check.is_notice_for(title, [record]) and input_check.clearly_two_works(record, records):
                outcome = title_rule.CONFLICT  # the title and this identifier name the same, other work
            elif unlike(record):
                apart.append((other, citation[other]))  # not merged into the result
        if outcome in ("not_found", "not_checked"):
            check[outcome].append(other)
            continue
        check["others"].append({"type": other, "supplied": citation[other], "outcome": outcome,
                                "record": input_check.brief(record, title)})
        if outcome == title_rule.CONFLICT and (clash is None or clash["record"] is None):
            clash = {"kind": other, "record": record}

    if clash or verdict == title_rule.CONFLICT:
        # canonical is the record of the identifier whose title agrees; the first one otherwise.
        other_agrees = (clash is not None and clash["record"] is not None and verdict != title_rule.AGREE
                        and title_verdict(title, clash["record"].get("title")) == title_rule.AGREE)
        if other_agrees:
            record = clash["record"]
            matched, best_db = {record["source"]: (score_match({clash["kind"]: citation[clash["kind"]]}, record), record)}, record["source"]
            check["kind"] = clash["kind"]
        result = _merged(matched, best_db, run.warnings)
        if title and verdict != title_rule.AGREE and not other_agrees:
            searched = {**run.by_title, **await _search_titles(citation, run)}
            matches = _match_titles(citation, searched)
            found = max(matches.accepted.values(), key=lambda a: a[0]["confidence"], default=None)
            possible = matches.best_possible()
            record = found[1] if found else possible[2] if possible else None
            check["title_search"] = _title_search_report(citation, searched, run, record)
        if clash and clash["record"] is None:
            what = f"the supplied {_ID_NAMES[clash['kind']]} is not the one on the record of the supplied {_ID_NAMES[kind]}"
        elif clash:
            what = "the supplied identifiers belong to different records"
        else:
            what = f"the supplied title does not match the record of the supplied {_ID_NAMES[kind]}"
        run.warnings.append({"source": "input_check", "level": "warning",
                             "message": f"conflict: {what}; canonical holds the identifier's record"})
        check["status"] = input_check.CONFLICTS
        return {**result, "verified": False, "confidence": 0.0, "match_quality": "conflict",
                "databases_confirmed": [], "requires_review": True, "check": check}

    # Databases that were searched by title add their record when it is the same work. So does
    # one that was asked for the identifier and answered with a record under another one.
    by_title = {n: c for n, c in run.by_title.items() if n not in matched}
    def refused(record: dict) -> bool:
        return any(input_check.carries(record, k, v) for k, v in apart)

    # The second identifier's records were compared with the first one's above; what was found by
    # title was not, and must not contradict any record that is kept.
    added = _match_titles(citation, {n: c for n, c in run.looked_up.items() if n not in matched}, exclude=refused).accepted
    for name in [n for n, (_, r) in added.items() if unlike(r) or all(one_more_number(r.get("title"), known.get("title")) for known in records)]:
        del added[name]
        run.warnings.append({"source": "merge", "level": "warning", "message": f"excluded_{name}_record_is_another_work_with_a_similar_title"})
    matched.update(_one_work(_match_titles(
        citation, by_title, exclude=lambda r: refused(r) or input_check.contradicts(r, records)).accepted, run.warnings, added))
    result = _merged({n: matched[n] for n in run.clients if n in matched}, best_db, run.warnings)
    if any(input_check.values_held(records, k) for k in supplied[:supplied.index(kind)] if k in check["not_checked"]):
        # The record carries another value of an identifier that could not be looked up, so the
        # supplied one may belong to a different work.
        check["title_search"] = _title_search_report(citation, run.by_title, run, records[0])
        miss = {**_no_match(_TitleMatches()), "match_quality": "low", "requires_review": True, "records": records}
        _note_missing(miss, check, run)
        return {**miss, "check": check}
    check["status"] = input_check.AGREES
    if verdict == title_rule.REVIEW or (title and verdict is None) or check["others"]:
        check["status"] = input_check.REVIEW
        result["requires_review"] = True
        run.warnings.append({"source": "input_check", "level": "warning", "message":
                             f"the record of the {_ID_NAMES[kind]} is a {notice}, not the work with the supplied title" if notice else
                             f"the supplied title or identifiers match the record of the {_ID_NAMES[kind]} only in part"})
    _note_missing(result, check, run)
    return {**result, "check": check}


async def _compare_identifier(kind: str, value: Any, records: list[dict], run: _Run) -> tuple[str, dict | None]:
    """A second supplied identifier against the records of the first. Returns the outcome
    (agree, review, conflict, not_found or not_checked) and the second identifier's record."""
    # A PMID is PubMed's own: when PubMed's record gives one, another database's does not count.
    held = (input_check.values_held([r for r in records if r.get("source") == "pubmed"], kind) if kind == "pmid" else set()) \
        or input_check.values_held(records, kind)
    if input_check.identifier_key(kind, value) in held:
        return title_rule.AGREE, None
    if kind == "arxiv_id" and f"10.48550/arxiv.{input_check.identifier_key(kind, value)}" in input_check.values_held(records, "doi"):
        return title_rule.AGREE, None

    def elsewhere(holders: dict[str, dict]) -> dict[str, dict]:
        return {n: r for n, r in holders.items() if not any(r is known for known in records)}

    found = elsewhere(run.holders(kind, value))
    record = found.get("pubmed") or next(iter(found.values()), None)
    outcome = input_check.same_work(records, record, kind) if record else None
    if record is None or (kind == "pmid" and "pubmed" not in found and outcome != title_rule.AGREE):
        # Another database's record does not settle whose PMID it is; PubMed's does.
        asked = elsewhere(await _look_up(kind, value, run))
        own = asked.get("pubmed") or next(iter(asked.values()), None)
        if record is None or "pubmed" in asked:
            record, outcome = own, input_check.same_work(records, own, kind) if own else None
        elif not held and run.not_answered(kind):
            return "not_checked", None
    if record:
        return outcome, record
    if held:
        return title_rule.CONFLICT, None  # the record carries another value
    return ("not_checked" if run.not_answered(kind) else "not_found"), None


def _note_missing(result: dict, check: dict, run: _Run) -> None:
    """A match beside an identifier that no database holds, or that could not be looked up."""
    for key, status, text in (("not_checked", input_check.NOT_CHECKED, "could not be looked up because a database did not answer"),
                              ("not_found", input_check.NOT_FOUND, "was not found in any database that was asked")):
        if check[key]:
            names = " and ".join(_ID_NAMES[k] for k in check[key])
            check["status"] = status
            _needs_review(result, f"the supplied {names} {text}", run.warnings)


async def _decide_by_title(citation: dict, run: _Run, check: dict) -> dict:
    """No identifier was supplied, or none was found: the supplied title decides."""
    title = citation.get("title")
    for name, records in run.looked_up.items():  # answered with a record under another identifier
        if records:
            run.by_title.setdefault(name, records)
    missing = check["not_found"]
    if missing and not check["not_checked"] and title:
        run.by_title.update(await _search_titles(citation, run))
        check["title_search"] = _title_search_report(citation, run.by_title, run, None)
    matches = _match_titles(citation, run.by_title)
    if matches.accepted:
        accepted = {n: matches.accepted[n] for n in run.clients if n in matches.accepted}
        best_db = _best_match(accepted)
        accepted = _one_work(accepted, run.warnings, {best_db: accepted[best_db]})
        result = _merged(accepted, best_db, run.warnings)
        check["status"] = input_check.AGREES
        _review_reasons(citation, result, check, run)
        if check["title_search"]:
            check["title_search"]["record"] = input_check.brief(accepted[best_db][1], title)
        if check["not_checked"] and any(
                input_check.values_held(result["records"], k) for k in check["not_checked"]):
            # The record carries another value of an identifier that could not be looked up, so
            # the supplied one may belong to a different work.
            check["title_search"] = _title_search_report(citation, run.by_title, run, accepted[best_db][1])
            miss = _no_match(matches)
            miss.update(match_quality="low", requires_review=True, records=[accepted[best_db][1]])
            _note_missing(miss, check, run)
            return {**miss, "check": check}
        _note_missing(result, check, run)
        return {**result, "check": check}

    if title and citation.get("year") is not None and not run.degraded:
        retried = await _retry_without_year(citation, run, check)
        if isinstance(retried, dict):
            return retried
        matches.possible.extend(retried)
    elif title and citation.get("year") is not None:
        run.warnings.append({"source": "input_check", "level": "warning", "message":
                             "the search without the year was not made because a database did not answer"})
    result = _no_match(matches)
    possible = matches.best_possible()
    if possible:
        # A paper with a similar title exists. It is reported, not adopted.
        result.update(match_quality="low", requires_review=True, score_breakdown=possible[1]["score_breakdown"])
        check["status"] = input_check.REVIEW
        result["records"] = [possible[2]]
        searched = {**run.by_title, **{n: [] for n in (check["title_search"] or {}).get("databases", [])}}
        check["title_search"] = _title_search_report(citation, searched, run, possible[2])
        run.warnings.append({"source": "input_check", "level": "warning", "message":
                             "a record with a similar title was found but not accepted; see input_check.title_search"})
    if check["not_checked"] or missing:
        _note_missing(result, check, run)
    return {**result, "check": check}


def _no_match(matches: _TitleMatches) -> dict:
    """No record was adopted. The breakdown is that of the best rejected candidate."""
    best = max(matches.rejected, key=lambda s: s["confidence"], default=None)
    return {
        "verified": False,
        "confidence": 0.0,
        "match_quality": "none",
        "databases_confirmed": [],
        "canonical": None,
        "discrepancies": [],
        "requires_review": False,
        "score_breakdown": best["score_breakdown"] if best else None,
        "records": [],
    }


def _review_reasons(citation: dict, result: dict, check: dict, run: _Run) -> None:
    """v1.1.0 (CM-112B f): matches without an identifier that a person should look at."""
    records = result["records"]
    reasons = []
    if input_check.first_author_agrees(citation, records) is False:
        reasons.append("the first author differs from the record")
    if citation.get("year") is not None and not any(r.get("year") for r in records):
        reasons.append("the record has no year to compare with the supplied one")
    only_title = not any(citation.get(k) for k in ("authors", "year", "journal", "volume", "issue", "pages"))
    if only_title and len(normalize_title(citation["title"]).split()) < _SHORT_TITLE_WORDS:
        reasons.append("the title is short and nothing else was supplied")
    if reasons:
        result["requires_review"] = True
        check["status"] = input_check.REVIEW
        run.warnings.append({"source": "input_check", "level": "warning", "message": "; ".join(reasons)})


async def _retry_without_year(citation: dict, run: _Run, check: dict) -> dict | list[tuple[float, dict, dict]]:
    """v1.1.0 (CM-112B g): the year filter hides a paper cited with a wrong year. Search once
    more without it. Returns the result when a record's title agrees, else the candidates whose
    titles are only similar."""
    searched = await _search_titles(citation, run, without_year=True)
    matches = _match_titles({k: v for k, v in citation.items() if k != "year"}, searched)
    title = citation["title"]
    accepted = {n: a for n, a in matches.accepted.items() if input_check.first_author_agrees(citation, [a[1]])}
    if accepted:
        best_db = _best_match(accepted)
        accepted = _one_work(accepted, run.warnings, {best_db: accepted[best_db]})
        result = _merged(accepted, best_db, run.warnings)
        years = [r["year"] for r in result["records"] if r.get("year")]
        off = bool(years) and all(abs(citation["year"] - y) > 1 for y in years)
        check["status"] = input_check.YEAR_CONFLICT if off else input_check.REVIEW
        check["title_search"] = _title_search_report(citation, searched, run, accepted[best_db][1])
        _needs_review(result, f"the paper was found only without the supplied year; the record says {min(years) if years else 'no year'}", run.warnings)
        _note_missing(result, check, run)
        return {**result, "check": check}
    if not matches.accepted:
        check["title_search"] = _title_search_report(citation, {**run.by_title, **searched}, run, None)
        return matches.possible
    # The title agrees, but there is no author to confirm it, or another one.
    record = max(matches.accepted.values(), key=lambda a: a[0]["confidence"])[1]
    result = _no_match(matches)
    result["records"] = [record]
    check["status"] = input_check.YEAR_CONFLICT
    check["title_search"] = _title_search_report(citation, searched, run, record)
    run.warnings.append({"source": "input_check", "level": "warning", "message":
                         "a record with this title but another year was found and not accepted; see input_check.title_search"})
    _note_missing(result, check, run)
    return {**result, "check": check}


# ---------------------------------------------------------------------------
# bulkVerifyCitations
# ---------------------------------------------------------------------------


async def bulk_verify_citations(
    citations: list[dict],
    crossref: CrossrefClient,
    cache: Cache,
    pubmed: PubMedClient | None = None,
    openalex: OpenAlexClient | None = None,
    semantic_scholar: SemanticScholarClient | None = None,
    arxiv: ArxivClient | None = None,
    force_refresh: bool = False,
    budget_seconds: float | None = None,
) -> dict:
    """Bulk wrapper over verify_citation with a citation-level concurrency cap.

    When ``force_refresh=True`` the read-cache is bypassed for every citation
    in the batch; per-citation results are still written to cache on the way out.
    """
    if not isinstance(citations, list) or not citations:
        return {
            "error": "citations_must_be_non_empty_list",
            "message": "bulkVerifyCitations requires a non-empty `citations` array.",
        }
    if len(citations) > _BULK_MAX_CITATIONS:
        return {
            "error": "too_many_citations",
            "message": f"bulkVerifyCitations accepts at most {_BULK_MAX_CITATIONS} citations per call (got {len(citations)}).",
        }

    sem = asyncio.Semaphore(_BULK_CONCURRENCY)
    start = time.monotonic()

    async def _one(c: dict) -> dict:
        async with sem:
            try:
                return await verify_citation(
                    c, crossref, cache,
                    pubmed=pubmed,
                    openalex=openalex,
                    semantic_scholar=semantic_scholar,
                    arxiv=arxiv,
                    force_refresh=force_refresh,
                )
            except Exception as e:  # noqa: BLE001 — v1.1.0: one citation never loses the others
                logger.exception("bulkVerifyCitations: one citation failed")
                return {"error": "verification_failed", "message": f"this citation could not be checked ({type(e).__name__})"}

    # v1.0.5 (C4): one deadline for the whole bulk call, shared by every citation.
    with budget(budget_seconds):
        results = await asyncio.gather(*[_one(c) for c in citations])
    elapsed = time.monotonic() - start

    # v1.1.0: "conflict" is counted, and anything without a quality (an input error) counts as
    # "none", so the counts add up to the number of inputs.
    by_quality = {"high": 0, "medium": 0, "low": 0, "none": 0, "conflict": 0}
    verified = 0
    with_warnings = 0
    cache_hits = 0
    for r in results:
        mq = r.get("match_quality", "none")
        by_quality[mq if mq in by_quality else "none"] += 1
        if r.get("verified"):
            verified += 1
        ws = r.get("warnings") or []
        if ws:
            with_warnings += 1
        if any(w.get("source") == "cache" for w in ws):
            cache_hits += 1

    return {
        "results": results,
        "summary": {
            "total": len(citations),
            "verified": verified,
            "by_match_quality": by_quality,
            "with_warnings": with_warnings,
            "cache_hits": cache_hits,
            "elapsed_seconds": round(elapsed, 4),
        },
    }


# ---------------------------------------------------------------------------
# resolveIdentifier
# ---------------------------------------------------------------------------


_RESOLVE_TYPES = ("doi", "pmid", "arxiv", "openalex", "semantic_scholar")


# v1.1.0: the key had no version before, so entries written by earlier releases could not be
# retired. Raise it whenever the content or the meaning of a cached result changes.
_RESOLVE_KEY_VERSION = 2


def _resolve_cache_key(from_type: str, identifier: str) -> str:
    norm = identifier.strip()
    if from_type == "doi":
        norm = normalize_doi(norm)
    elif from_type == "pmid":
        norm = clean_pmid(norm) or norm
    elif from_type == "openalex":
        norm = (_extract_openalex_id(norm) or norm).upper()
    else:
        norm = norm.lower()
    digest = hashlib.sha256(f"{from_type}|{norm}".encode("utf-8")).hexdigest()
    return f"resolve:v{_RESOLVE_KEY_VERSION}:{from_type}:{digest}"


def _ids_from_record(rec: dict | None) -> dict:
    if not rec:
        return {}
    return {
        "doi": rec.get("doi"),
        "pmid": rec.get("pmid"),
        "arxiv": rec.get("arxiv_id"),
        "openalex": rec.get("openalex_id"),
        "semantic_scholar": rec.get("paper_id"),
    }


# Order of preference when databases give different values for one identifier (v1.1.0). It does
# not depend on which one answers first. A PMID is PubMed's own, so PubMed comes before Semantic
# Scholar, the only other database that is asked by PMID.
_RESOLVE_ORDER = ("crossref", "pubmed", "openalex", "semantic_scholar", "arxiv")
_RESOLVE_NORMALIZE = {"doi": normalize_doi, "pmid": _normalize_pmid, "arxiv": _normalize_arxiv}


def _same_id(kind: str, a: Any, b: Any) -> bool:
    norm = _RESOLVE_NORMALIZE.get(kind, lambda v: v.strip().lower())
    return norm(str(a)) == norm(str(b))


def _merge_ids(base: dict, answers: dict[str, dict]) -> tuple[dict, list[dict]]:
    """``base`` (the supplied identifier) completed from the databases' answers in the fixed order,
    and a warning for every value that differs from the one kept."""
    merged, warnings = dict(base), []
    kept_from = {k: "input" for k, v in base.items() if v}
    for db_name in _RESOLVE_ORDER:
        for kind, value in answers.get(db_name, {}).items():
            if not value:
                continue
            if not merged.get(kind) or (kind in ("openalex", "semantic_scholar") and kept_from[kind] == "input"):
                # The database's own form of its identifier replaces a URL, an alias or a CorpusID.
                merged[kind], kept_from[kind] = value, db_name
            elif not _same_id(kind, merged[kind], value):
                source = "the supplied value" if kept_from[kind] == "input" else f"{kept_from[kind]} gives {merged[kind]}, which"
                warnings.append({"source": "resolve", "level": "warning", "message":
                                 f"databases disagree on {kind}: {db_name} gives {value}; {source} is kept"})
    return merged, warnings


async def resolve_identifier(
    identifier: str,
    from_type: str,
    to_types: list[str] | None,
    cache: Cache,
    crossref: CrossrefClient,
    pubmed: PubMedClient | None = None,
    openalex: OpenAlexClient | None = None,
    semantic_scholar: SemanticScholarClient | None = None,
    arxiv: ArxivClient | None = None,
    force_refresh: bool = False,
    budget_seconds: float | None = None,
) -> dict:
    """Cross-convert identifiers across the five supported systems.

    When ``force_refresh=True`` the read-cache is bypassed and a fresh DB
    roundtrip is performed; the result is still written to cache on the way out.
    ``budget_seconds`` bounds the call's paced requests (v1.0.5).
    """
    with budget(budget_seconds):
        return await _resolve_identifier(
            identifier, from_type, to_types, cache, crossref,
            pubmed=pubmed, openalex=openalex, semantic_scholar=semantic_scholar,
            arxiv=arxiv, force_refresh=force_refresh,
        )


async def _resolve_identifier(
    identifier: str,
    from_type: str,
    to_types: list[str] | None,
    cache: Cache,
    crossref: CrossrefClient,
    pubmed: PubMedClient | None = None,
    openalex: OpenAlexClient | None = None,
    semantic_scholar: SemanticScholarClient | None = None,
    arxiv: ArxivClient | None = None,
    force_refresh: bool = False,
) -> dict:
    if from_type not in _RESOLVE_TYPES:
        return {
            "error": "invalid_from_type",
            "message": f"from_type must be one of {list(_RESOLVE_TYPES)}.",
        }
    if not isinstance(identifier, str) or not identifier.strip():
        return {"error": "identifier_required", "message": "Provide a non-empty `identifier`."}
    if to_types is None:
        to_types = list(_RESOLVE_TYPES)
    for t in to_types:
        if t not in _RESOLVE_TYPES:
            return {"error": "invalid_to_type", "message": f"to_type '{t}' invalid."}

    given = identifier
    if from_type == "arxiv":
        identifier = input_check.clean_arxiv(identifier)
    cache_key = _resolve_cache_key(from_type, identifier)
    if not force_refresh:
        cached = await cache.get(cache_key)
        if cached is not None:
            cached_filtered = dict(cached)
            cached_filtered["resolved"] = {
                k: cached["resolved"].get(k) for k in to_types
            }
            # v1.1.0: marked as a cache hit, as verifyCitation does.
            cached_filtered["warnings"] = list(cached.get("warnings") or []) + [{"source": "cache"}]
            return cached_filtered

    resolved: dict[str, str | None] = {k: None for k in _RESOLVE_TYPES}
    resolved[from_type] = identifier
    if from_type == "doi":
        resolved["doi"] = normalize_doi(identifier)
    elif from_type == "pmid":
        resolved["pmid"] = clean_pmid(identifier) or identifier

    databases_queried: list[str] = []
    databases_failed: list[str] = []

    warnings: list[dict] = []
    degraded = {"budget_skipped": False, "rate_limited": False}  # v1.0.5 (CM-108F P3, P5)
    answers: dict[str, dict] = {}  # database -> the identifiers on its record
    doubted: list[str] = []  # databases that give the DOI found to another record

    async def _query(db_name: str, coro: Awaitable[dict | None], kind: str, value: str) -> None:
        databases_queried.append(db_name)
        try:
            rec = await coro
            check_records([rec] if rec else [], db_name)
        except ArxivRateLimited:
            warnings.append({
                "source": db_name,
                "level": "warning",
                "message": f"{db_name} rate-limited; result may be incomplete",
            })
            logger.warning("resolveIdentifier: %s rate-limited", db_name)
            degraded["rate_limited"] = True
            return
        except RateBudgetExhausted:
            # v1.0.5 (C4): skipped, not failed upstream; the call carries on.
            databases_failed.append(db_name)
            warnings.append(_budget_warning(db_name))
            degraded["budget_skipped"] = True
            logger.warning("resolveIdentifier: %s skipped: rate budget exhausted", db_name)
            return
        except Exception as e:  # noqa: BLE001 — v1.0.5 (CM-108D): one database never fails the call
            # CancelledError is a BaseException and still propagates.
            databases_failed.append(db_name)
            detail = f"{type(e).__name__}: {redact_query_string_in_text(str(e))}"
            warnings.append({"source": db_name, "level": "error", "message": f"{db_name} request failed: {detail}"})
            logger.warning("resolveIdentifier: %s failed: %s", db_name,
                           redact_query_string_in_text(str(e)))
            return
        ids = _ids_from_record(rec)
        if not ids:
            return
        # v1.1.0: the record must show the identifier asked for before anything on it is used,
        # and must not show another value of the supplied one.
        own = ids.get(kind)
        first = ids.get(from_type) if from_type in _RESOLVE_NORMALIZE else None
        if kind in _RESOLVE_NORMALIZE and not (own and _same_id(kind, own, value)):
            warnings.append({"source": db_name, "level": "warning", "message":
                             f"{db_name} answered with a record that has {f'another {kind}' if own else f'no {kind}'}; it was not used"})
            return
        if first and not _same_id(from_type, first, identifier):
            warnings.append({"source": db_name, "level": "warning", "message":
                             f"{db_name} gives {from_type} {first} for {kind} {value}; its record was not used"})
            doubted.append(db_name)
            return
        answers[db_name] = ids

    openalex_on = openalex is not None and openalex.enabled
    if openalex is not None and not openalex_on:
        databases_failed.append("openalex")
        warnings.append(_disabled_warning("openalex"))
    if from_type == "pmid" and clean_pmid(identifier) is None:
        warnings.append(_unusable_warning("PMID", identifier))

    # Phase 1.B.1: arXiv is queried for from_type='arxiv' only. For all other
    # from_types, arXiv ID cross-refs come from Semantic Scholar's externalIds.
    lookups: list[tuple[str, Any]] = []
    if from_type == "doi":
        lookups = [("crossref", crossref.search_by_doi)]
        lookups += [("pubmed", pubmed.search_by_doi)] if pubmed is not None else []
        lookups += [("openalex", openalex.search_by_doi)] if openalex_on else []
        lookups += [("semantic_scholar", semantic_scholar.search_by_doi)] if semantic_scholar is not None else []
    elif from_type == "pmid" and clean_pmid(identifier):
        lookups = [("pubmed", pubmed.search_by_pmid)] if pubmed is not None else []
        lookups += [("semantic_scholar", semantic_scholar.search_by_pmid)] if semantic_scholar is not None else []
    elif from_type == "arxiv" and arxiv is not None:
        lookups = [("arxiv", arxiv.search_by_arxiv_id)]
    elif from_type == "openalex" and openalex_on:
        lookups = [("openalex", openalex.search_by_work_id)]
    elif from_type == "semantic_scholar" and semantic_scholar is not None:
        lookups = [("semantic_scholar", semantic_scholar.search_by_paper_id)]
    await asyncio.gather(*[_query(name, search(identifier), from_type, identifier) for name, search in lookups])

    # v1.1.0: an identifier nobody holds is reported as such; it still appears in ``resolved``.
    if answers:
        status = "found"
    elif lookups and not databases_failed and not degraded["rate_limited"]:
        status = "not_found"
        warnings.append({"source": "resolve", "level": "warning", "message":
                         f"the supplied {from_type} was not found in any database that was asked"})
    else:
        status = "not_checked"
        warnings.append({"source": "resolve", "level": "warning", "message":
                         f"the supplied {from_type} was not found, but not every database could be asked"})

    # If from_type wasn't doi but we resolved a DOI mid-way, query OpenAlex by DOI to
    # fill the openalex_id, and PubMed by DOI to fill PMID. One extra round.
    supplied = resolved
    resolved, disagreements = _merge_ids(supplied, answers)
    doi = resolved.get("doi")
    if from_type != "doi" and doi:
        followup: list[Awaitable[None]] = []
        if openalex_on and not resolved.get("openalex"):
            followup.append(_query("openalex", openalex.search_by_doi(doi), "doi", doi))
        if pubmed is not None and not resolved.get("pmid"):
            followup.append(_query("pubmed", pubmed.search_by_doi(doi), "doi", doi))
        if semantic_scholar is not None and not resolved.get("semantic_scholar"):
            followup.append(_query("semantic_scholar", semantic_scholar.search_by_doi(doi), "doi", doi))
        if followup:
            await asyncio.gather(*followup)
            if doubted and [n for n, ids in answers.items() if ids.get("doi")] == ["semantic_scholar"]:
                # Only Semantic Scholar links the two, and the DOI's record contradicts it.
                answers["semantic_scholar"] = {**answers["semantic_scholar"], "doi": None}
                warnings.append({"source": "resolve", "level": "warning", "message":
                                 f"the DOI {doi} given by semantic_scholar belongs to another record and was not used"})
            resolved, disagreements = _merge_ids(supplied, answers)
    warnings.extend(disagreements)

    result = {
        "identifier": given,
        "from_type": from_type,
        "identifier_status": status,
        "resolved": {k: resolved.get(k) for k in _RESOLVE_TYPES},
        "databases_queried": sorted(set(databases_queried)),
        "databases_failed": sorted(set(databases_failed)),
        "warnings": warnings,
    }
    # 14 days only when the identifier was found and no database failed or was rate-limited
    # (CM-108D); otherwise 24 h. Not cached after a budget skip (CM-108F P3) or, since v1.1.0,
    # when nothing was found and a database did not answer.
    clean = not result["databases_failed"] and not degraded["rate_limited"]
    ttl = _TTL_RESOLVE if clean and status == "found" else _TTL_NO_MATCH
    if not degraded["budget_skipped"] and status != "not_checked":
        await cache.set(cache_key, result, type_="resolve_identifier_result", ttl_seconds=ttl)
    result["resolved"] = {k: result["resolved"].get(k) for k in to_types}
    return result


# ---------------------------------------------------------------------------
# MCP tool registration
# ---------------------------------------------------------------------------


async def verify_citation_tool(
    ctx: Context,
    doi: str | None = None,
    pmid: str | None = None,
    arxiv_id: str | None = None,
    title: str | None = None,
    authors: list[str] | None = None,
    year: int | None = None,
    journal: str | None = None,
    volume: str | None = None,
    issue: str | None = None,
    pages: str | None = None,
    force_refresh: bool = False,
) -> str:
    logger.info("tool_call name=%s", "verifyCitation")
    input_citation = {
        "doi": doi,
        "pmid": pmid,
        "arxiv_id": arxiv_id,
        "title": title,
        "authors": authors,
        "year": year,
        "journal": journal,
        "volume": volume,
        "issue": issue,
        "pages": pages,
    }
    input_citation = {k: v for k, v in input_citation.items() if v is not None}

    app_ctx: AppContext = ctx.request_context.lifespan_context
    result = await verify_citation(
        input_citation,
        app_ctx.crossref,
        app_ctx.cache,
        pubmed=app_ctx.pubmed,
        openalex=app_ctx.openalex,
        semantic_scholar=app_ctx.semantic_scholar,
        arxiv=app_ctx.arxiv,
        force_refresh=force_refresh,
        budget_seconds=app_ctx.rates.bulk_budget_seconds,
    )
    return json.dumps(result, ensure_ascii=False, default=str)


async def bulk_verify_citations_tool(
    ctx: Context,
    citations: list[dict],
    force_refresh: bool = False,
) -> str:
    logger.info("tool_call name=%s", "bulkVerifyCitations")
    app_ctx: AppContext = ctx.request_context.lifespan_context
    result = await bulk_verify_citations(
        citations,
        app_ctx.crossref,
        app_ctx.cache,
        pubmed=app_ctx.pubmed,
        openalex=app_ctx.openalex,
        semantic_scholar=app_ctx.semantic_scholar,
        arxiv=app_ctx.arxiv,
        force_refresh=force_refresh,
        budget_seconds=app_ctx.rates.bulk_budget_seconds,
    )
    return json.dumps(result, ensure_ascii=False, default=str)


async def resolve_identifier_tool(
    ctx: Context,
    identifier: str,
    from_type: str,
    to_types: list[str] | None = None,
    force_refresh: bool = False,
) -> str:
    logger.info("tool_call name=%s", "resolveIdentifier")
    app_ctx: AppContext = ctx.request_context.lifespan_context
    result = await resolve_identifier(
        identifier=identifier,
        from_type=from_type,
        to_types=to_types,
        cache=app_ctx.cache,
        crossref=app_ctx.crossref,
        pubmed=app_ctx.pubmed,
        openalex=app_ctx.openalex,
        semantic_scholar=app_ctx.semantic_scholar,
        arxiv=app_ctx.arxiv,
        force_refresh=force_refresh,
        budget_seconds=app_ctx.rates.bulk_budget_seconds,
    )
    return json.dumps(result, ensure_ascii=False, default=str)


# Register the three tools on the stdio mcp instance. HTTP transport
# builds its own FastMCP and calls register_tools(target) on that.
register_tools(mcp)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    log_level = os.environ.get("CITEIDENTITY_LOG_LEVEL", "INFO").upper()
    logging.basicConfig(level=log_level, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # v1.0.5 (CM-108F): load the rates and build the pacing state before serving,
    # so an invalid setting stops the process here (ConfigError names the variable).
    default_process_pacing()
    mcp.run()


if __name__ == "__main__":
    main()
