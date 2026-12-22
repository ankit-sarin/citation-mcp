"""v1.1.0 (i): follow-up searches obey the pacers and the call's deadline."""

from __future__ import annotations

import pytest

from citation_mcp import pacing
from citation_mcp.databases.crossref import CrossrefClient
from citation_mcp.databases.pubmed import PubMedClient
from citation_mcp.pacing import RateBudgetExhausted, RatePacer
from tests._world import A, B, World, cache, cite, lifetimes, messages, offline  # noqa: F401


def refuse_second(client, *methods):
    """Let the client's first lookup through and refuse title searches, as a spent budget does."""
    async def refused(*a, **kw):
        raise RateBudgetExhausted("crossref")
    for m in methods:
        setattr(client, m, refused)
    return client


@pytest.mark.parametrize("citation,verified", [(cite(B, doi=A["doi"]), False), (cite(A, doi="10.1000/zzz"), True)],
                         ids=["conflict", "identifier not found"])
async def test_refused_follow_up_is_skipped_and_the_result_not_cached(cache, citation, verified):
    w = World()
    client = refuse_second(w.clients()["crossref"], "search_by_metadata")
    r = await w.verify(citation, cache, replace={"crossref": client})
    search = r["input_check"]["title_search"]
    assert search["skipped"] == ["crossref"] and search["databases"] == ["openalex", "pubmed"] and search["failed"] == []
    assert "crossref skipped: rate budget exhausted" in messages(r) and r["databases_failed"] == ["crossref"]
    assert r["verified"] is verified
    assert await lifetimes(cache) == []


async def test_failed_follow_up_is_reported_as_failed(cache):
    class FlakySearch(World):
        def crossref(self, path, q):
            return super().crossref(path, q) if path != "/works" else __import__("httpx").Response(500)
    r = await FlakySearch().verify(cite(B, doi=A["doi"]), cache)
    assert r["input_check"]["title_search"]["failed"] == ["crossref"] and r["input_check"]["title_search"]["skipped"] == []
    assert r["match_quality"] == "conflict" and await lifetimes(cache) == []


async def test_refused_search_without_the_year_is_skipped_and_not_cached(cache):
    w = World()
    client = w.clients()["crossref"]
    real = client.search_by_metadata

    async def once(*a, year=None, **kw):
        if year is None:
            raise RateBudgetExhausted("crossref")
        return await real(*a, year=year, **kw)
    client.search_by_metadata = once
    r = await w.verify(cite(A, year=2010), cache, replace={"crossref": client})
    assert r["input_check"]["title_search"]["skipped"] == ["crossref"]
    assert r["verified"] is True and await lifetimes(cache) == []


async def test_follow_ups_go_through_the_pacers(cache):
    class Counting(RatePacer):
        count = 0

        async def acquire(self, deadline=None):
            self.count += 1
            return True
    w = World()
    query, single, pubmed_pacer = Counting(1), Counting(1), Counting(1)
    await w.verify(cite(B, doi=A["doi"]), cache, replace={
        "crossref": CrossrefClient(transport=w.transport("crossref"), query_pacer=query, single_pacer=single),
        "pubmed": PubMedClient(transport=w.transport("pubmed"), pacer=pubmed_pacer)})
    assert (single.count, query.count, pubmed_pacer.count) == (1, 1, 4)


async def test_no_follow_up_starts_after_the_deadline(cache, monkeypatch):
    now = [0.0]
    real_budget = pacing.budget
    monkeypatch.setattr("citation_mcp.server.budget", lambda s: real_budget(s, clock=lambda: now[0]))

    class Slow(World):
        def crossref(self, path, q):
            now[0] += 200.0  # the first round uses the whole budget
            return super().crossref(path, q)
    w = Slow()
    r = await w.verify(cite(B, doi=A["doi"]), cache, budget_seconds=100)
    assert len(w.asked("crossref")) == 1 and r["match_quality"] == "conflict"
    assert r["input_check"]["title_search"]["databases"] == []
    assert "crossref" in r["input_check"]["title_search"]["skipped"]
