"""MCP server (stdio) for citation-mcp.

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

from .cache import Cache, make_cache_key
from .config import RateConfig, load_rate_config
from .log_redaction import redact_query_string_in_text
from .pacing import RateBudgetExhausted, RatePacer, budget
from .databases.arxiv import ArxivClient, ArxivRateLimited, ArxivSpacing
from .databases.crossref import CrossrefClient
from .databases.openalex import OpenAlexClient, _extract_openalex_id
from .databases.pubmed import _RATE_LIMIT_WITHOUT_KEY as _PUBMED_KEYLESS_RATE
from .databases.pubmed import PubMedClient
from .databases.pubmed import _api_key as _ncbi_api_key
from .databases.semantic_scholar import SemanticScholarClient
from .scoring import (
    SAME_WORK_TITLE_FLOOR,
    _title_similarity,
    clean_pmid,
    merge_canonical_records,
    normalize_author_surname,
    normalize_doi,
    normalize_title,
    parse_author_string,
    score_match,
    subtitle_allowance,
)

logger = logging.getLogger("citation_mcp")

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


def _pmid_warning(pmid: Any) -> dict:
    return {"source": "input", "level": "warning",
            "message": f"the PMID {str(pmid)[:40]!r} could not be read as a PMID and was not used"}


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


mcp = FastMCP("citation-mcp", lifespan=_app_lifespan)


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
# Per-DB fetch + candidate fall-through
# ---------------------------------------------------------------------------


async def _safe_call(coro: Awaitable[Any]) -> tuple[Any | None, Exception | None]:
    try:
        return await coro, None
    except Exception as e:  # noqa: BLE001 — boundary catch for one DB
        return None, e


def _select_best_candidate(
    input_citation: dict,
    candidates: list[dict],
) -> dict | None:
    """Phase 1.B candidate fall-through: walk by score, pick first that passes guards.

    Returns a dict with either passed=True (a record matched) or passed=False
    plus the most-informative rejected score, so callers can surface the
    rejection reason in the no-match response.
    """
    if not candidates:
        return None
    scored: list[tuple[dict, dict]] = []
    for cand in candidates:
        result = score_match(input_citation, cand)
        scored.append((result, cand))
    scored.sort(key=lambda x: x[0].get("confidence", 0.0), reverse=True)
    for result, cand in scored:
        if result.get("match_quality") != "none":
            return {"passed": True, "score": result, "record": cand}
    # All rejected — return the top-scoring rejected entry for context.
    best = scored[0] if scored else None
    if best is None:
        return None
    return {"passed": False, "score": best[0], "record": best[1]}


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
        if doi:
            if hasattr(client, "search_by_doi"):
                rec = await client.search_by_doi(doi)
                return db_name, "doi", ([rec] if rec else []), None
            return db_name, "doi", [], None
        if pmid:
            if db_name == "pubmed":
                rec = await client.search_by_pmid(pmid)
                return db_name, "pmid", ([rec] if rec else []), None
            if db_name == "semantic_scholar":
                rec = await client.search_by_pmid(pmid)
                return db_name, "pmid", ([rec] if rec else []), None
            # Fall through to metadata search for DBs without PMID lookup.
        if arxiv_id:
            if db_name == "arxiv":
                rec = await client.search_by_arxiv_id(arxiv_id)
                return db_name, "arxiv_id", ([rec] if rec else []), None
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
        return db_name, "metadata", cands or [], None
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
    """Phase 1.B verifyCitation: dispatch to all configured DBs in parallel,
    apply candidate fall-through per DB, then merge with Layer 3.

    When ``force_refresh=True`` the read-cache is bypassed and a fresh DB
    roundtrip is performed; the result is still written to cache on the way out.
    """
    # Input validation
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

    original_input = input_citation
    first_author = _first_author_str(input_citation)
    warnings: list[dict] = []
    databases_queried: list[str] = []
    databases_failed: list[str] = []

    # v1.1.0: "PMID: 123" is used as 123; a PMID that cannot be read is dropped, with a warning.
    if input_citation.get("pmid"):
        pmid = clean_pmid(input_citation["pmid"])
        input_citation = {**input_citation, "pmid": pmid}
        if pmid is None:
            warnings.append(_pmid_warning(original_input["pmid"]))

    clients: dict[str, Any] = {"crossref": crossref}
    if pubmed is not None:
        clients["pubmed"] = pubmed
    if openalex is not None:
        if getattr(openalex, "enabled", True):
            clients["openalex"] = openalex
        else:
            databases_failed.append("openalex")
            warnings.append(_disabled_warning("openalex"))
    if semantic_scholar is not None:
        clients["semantic_scholar"] = semantic_scholar
    # Phase 1.B.1: arXiv is opt-in. Only consult arXiv when the input carries
    # an explicit arxiv_id — for DOI/PMID/title inputs arXiv's coverage of
    # biomedical work is near-zero and the rate-limit cost is not worth it.
    if arxiv is not None and input_citation.get("arxiv_id"):
        clients["arxiv"] = arxiv

    # Fan out across configured DBs.
    tasks = [
        _fetch_from_db(name, client, input_citation, first_author)
        for name, client in clients.items()
    ]
    results = await asyncio.gather(*tasks, return_exceptions=False)

    matched_by_db: dict[str, dict] = {}
    per_db_score: dict[str, dict] = {}
    rejected_scores: list[dict] = []
    # v1.0.5 (CM-108F): a result with a budget skip is not cached at all (P3); one
    # with an arXiv rate-limit is cached as degraded, 24 h (P5).
    budget_skipped = False
    rate_limited = False

    for db_name, strategy, candidates, error in results:
        databases_queried.append(db_name)
        if strategy == "rate_limited":
            # Soft warning — does NOT enter databases_failed.
            warnings.append({
                "source": db_name,
                "level": "warning",
                "message": f"{db_name} rate-limited; result may be incomplete",
            })
            rate_limited = True
            continue
        if strategy == "budget":
            databases_failed.append(db_name)
            warnings.append(_budget_warning(db_name))
            budget_skipped = True
            continue
        if error is not None:
            databases_failed.append(db_name)
            detail = f"{type(error).__name__}: {redact_query_string_in_text(str(error))}"
            warnings.append({
                "source": db_name,
                "level": "error",
                "message": f"{db_name} request failed: {detail}",
            })
            # v1.0.5 (CM-108F P7): logged once, redacted, as resolveIdentifier does.
            logger.warning("verifyCitation: %s failed: %s", db_name, detail)
            continue
        if not candidates:
            continue
        best = _select_best_candidate(input_citation, candidates)
        if best is None:
            continue
        if best.get("passed"):
            matched_by_db[db_name] = best["record"]
            per_db_score[db_name] = best["score"]
        else:
            rejected_scores.append(best["score"])

    if not matched_by_db:
        # No DB confirmed. Pick the most-informative score_breakdown from the
        # rejected pool (highest confidence; ties broken by presence of rejected_by).
        score_breakdown = None
        if rejected_scores:
            rejected_scores.sort(
                key=lambda s: s.get("confidence", 0.0),
                reverse=True,
            )
            score_breakdown = rejected_scores[0].get("score_breakdown")
        result = {
            "verified": False,
            "confidence": 0.0,
            "match_quality": "none",
            "databases_confirmed": [],
            "databases_queried": sorted(databases_queried),
            "databases_failed": sorted(databases_failed),
            "canonical": _empty_canonical_from_input(original_input),
            "discrepancies": [],
            "requires_review": False,
            "warnings": warnings,
            "score_breakdown": score_breakdown,
        }
        # v1.1.0: a miss is cached only when every database answered. A failed or
        # rate-limited one may hold the paper, and the miss would outlast the failure.
        if not databases_failed and not rate_limited:
            await cache.set(cache_key, result, type_="verify_citation_result", ttl_seconds=_TTL_NO_MATCH)
        return result

    # Choose a representative score from the matched DBs. Prefer the highest-confidence
    # one; among equal confidences prefer an identifier-layer score (R5, v1.0.4);
    # otherwise the fan-out order (max() keeps the first maximal entry).
    best_db = max(
        per_db_score.items(),
        key=lambda kv: (
            kv[1].get("confidence", 0.0),
            (kv[1].get("score_breakdown") or {}).get("layer") == "identifier",
        ),
    )
    best_score = best_db[1]

    # Same-work filter before the merge (R3, v1.0.4): keep a confirmed record only if
    # its title agrees with the best record's title, or it has no title.
    best_title = matched_by_db[best_db[0]].get("title")
    for db_name in list(per_db_score):
        if db_name == best_db[0]:
            continue
        other_title = matched_by_db[db_name].get("title")
        if not normalize_title(other_title or "") or not normalize_title(best_title or ""):
            continue
        if (
            _title_similarity(best_title, other_title) >= SAME_WORK_TITLE_FLOOR
            or subtitle_allowance(best_title, other_title)
        ):
            continue
        del per_db_score[db_name]
        del matched_by_db[db_name]
        warnings.append({
            "source": "merge",
            "level": "warning",
            "message": f"excluded_{db_name}_title_disagrees_with_best_match",
        })
    matched_records = list(matched_by_db.values())

    # Layer 3 merge.
    merge = merge_canonical_records(matched_records)
    canonical = merge["canonical"]
    discrepancies = merge["discrepancies"]

    # Aggregate cap flag: if any DB's scorer capped the result, surface a warning.
    capped = any(
        s.get("capped_at_medium_insufficient_input_fields", False)
        for s in per_db_score.values()
    )
    if capped and best_score.get("match_quality") == "medium":
        warnings.append({"source": "scorer", "message": "capped_at_medium_insufficient_input_fields"})

    confirmed_dbs = sorted(per_db_score.keys())

    result = {
        "verified": best_score.get("match_quality") in ("high", "medium", "low"),
        "confidence": best_score.get("confidence", 0.0),
        "match_quality": best_score.get("match_quality", "none"),
        "databases_confirmed": confirmed_dbs,
        "databases_queried": sorted(databases_queried),
        "databases_failed": sorted(databases_failed),
        "canonical": canonical,
        "discrepancies": discrepancies,
        "requires_review": best_score.get("requires_review", False),
        "warnings": warnings,
        "score_breakdown": best_score.get("score_breakdown"),
    }

    # v1.0.5: a match is cached for 14 days only when every queried database answered
    # (C6), arXiv included (CM-108F P5); a result missing a database gets 24 h, so the
    # gap is refilled soon. A result with a budget skip is not cached (CM-108F P3): it
    # reflects this call's budget, not the databases.
    clean = not result["databases_failed"] and not rate_limited
    ttl = _TTL_MATCH if (result["match_quality"] != "none" and clean) else _TTL_NO_MATCH
    if not budget_skipped:
        await cache.set(cache_key, result, type_="verify_citation_result", ttl_seconds=ttl)
    return result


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
            return await verify_citation(
                c, crossref, cache,
                pubmed=pubmed,
                openalex=openalex,
                semantic_scholar=semantic_scholar,
                arxiv=arxiv,
                force_refresh=force_refresh,
            )

    # v1.0.5 (C4): one deadline for the whole bulk call, shared by every citation.
    with budget(budget_seconds):
        results = await asyncio.gather(*[_one(c) for c in citations])
    elapsed = time.monotonic() - start

    by_quality = {"high": 0, "medium": 0, "low": 0, "none": 0}
    verified = 0
    with_warnings = 0
    cache_hits = 0
    for r in results:
        mq = r.get("match_quality", "none")
        if mq in by_quality:
            by_quality[mq] += 1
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


def _merge_ids(base: dict, more: dict) -> None:
    for k, v in more.items():
        if v and not base.get(k):
            base[k] = v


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
    if not identifier or not isinstance(identifier, str):
        return {"error": "identifier_required", "message": "Provide a non-empty `identifier`."}
    if to_types is None:
        to_types = list(_RESOLVE_TYPES)
    for t in to_types:
        if t not in _RESOLVE_TYPES:
            return {"error": "invalid_to_type", "message": f"to_type '{t}' invalid."}

    cache_key = _resolve_cache_key(from_type, identifier)
    if not force_refresh:
        cached = await cache.get(cache_key)
        if cached is not None:
            cached_filtered = dict(cached)
            cached_filtered["resolved"] = {
                k: cached["resolved"].get(k) for k in to_types
            }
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
    degraded = {"budget_skipped": False, "rate_limited": False, "found": False}  # v1.0.5 (CM-108F P3, P5)

    async def _query(db_name: str, coro: Awaitable[dict | None]) -> None:
        databases_queried.append(db_name)
        try:
            rec = await coro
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
        if rec:
            degraded["found"] = True
        _merge_ids(resolved, _ids_from_record(rec))

    openalex_on = openalex is not None and openalex.enabled
    if openalex is not None and not openalex_on:
        databases_failed.append("openalex")
        warnings.append(_disabled_warning("openalex"))
    if from_type == "pmid" and clean_pmid(identifier) is None:
        warnings.append(_pmid_warning(identifier))

    tasks: list[Awaitable[None]] = []
    # Phase 1.B.1: arXiv is queried for from_type='arxiv' only. For all other
    # from_types, arXiv ID cross-refs come from Semantic Scholar's externalIds.
    if from_type == "doi":
        tasks.append(_query("crossref", crossref.search_by_doi(identifier)))
        if pubmed is not None:
            tasks.append(_query("pubmed", pubmed.search_by_doi(identifier)))
        if openalex_on:
            tasks.append(_query("openalex", openalex.search_by_doi(identifier)))
        if semantic_scholar is not None:
            tasks.append(_query("semantic_scholar", semantic_scholar.search_by_doi(identifier)))
    elif from_type == "pmid":
        if pubmed is not None:
            tasks.append(_query("pubmed", pubmed.search_by_pmid(identifier)))
        if semantic_scholar is not None:
            tasks.append(_query("semantic_scholar", semantic_scholar.search_by_pmid(identifier)))
    elif from_type == "arxiv":
        if arxiv is not None:
            tasks.append(_query("arxiv", arxiv.search_by_arxiv_id(identifier)))
    elif from_type == "openalex":
        if openalex_on:
            tasks.append(_query("openalex", openalex.search_by_work_id(identifier)))
    elif from_type == "semantic_scholar":
        if semantic_scholar is not None:
            tasks.append(_query("semantic_scholar", semantic_scholar.search_by_paper_id(identifier)))

    await asyncio.gather(*tasks)

    # If from_type wasn't doi but we resolved a DOI mid-way, query OpenAlex by DOI to
    # fill the openalex_id, and PubMed by DOI to fill PMID. One extra round.
    if from_type != "doi" and resolved.get("doi"):
        followup: list[Awaitable[None]] = []
        if openalex_on and not resolved.get("openalex"):
            followup.append(_query("openalex", openalex.search_by_doi(resolved["doi"])))
        if pubmed is not None and not resolved.get("pmid"):
            followup.append(_query("pubmed", pubmed.search_by_doi(resolved["doi"])))
        if semantic_scholar is not None and not resolved.get("semantic_scholar"):
            followup.append(_query("semantic_scholar", semantic_scholar.search_by_doi(resolved["doi"])))
        if followup:
            await asyncio.gather(*followup)

    result = {
        "identifier": identifier,
        "from_type": from_type,
        "resolved": {k: resolved.get(k) for k in _RESOLVE_TYPES},
        "databases_queried": sorted(set(databases_queried)),
        "databases_failed": sorted(set(databases_failed)),
        "warnings": warnings,
    }
    # v1.0.5 (CM-108D, as C6 for verify): 14 days only when no database failed or was
    # rate-limited; otherwise 24 h. Not cached at all after a budget skip (CM-108F P3).
    clean = not result["databases_failed"] and not degraded["rate_limited"]
    ttl = _TTL_RESOLVE if clean else _TTL_NO_MATCH
    # v1.1.0: nothing found while a database failed is not cached, as for verifyCitation.
    if not degraded["budget_skipped"] and (clean or degraded["found"]):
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
    log_level = os.environ.get("CITATION_MCP_LOG_LEVEL", "INFO").upper()
    logging.basicConfig(level=log_level, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # v1.0.5 (CM-108F): load the rates and build the pacing state before serving,
    # so an invalid setting stops the process here (ConfigError names the variable).
    default_process_pacing()
    mcp.run()


if __name__ == "__main__":
    main()
