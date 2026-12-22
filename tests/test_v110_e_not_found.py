"""v1.1.0 (e): a supplied identifier that no database holds (CM-112A X, F3)."""

from __future__ import annotations

import pytest

from tests._world import A, B, FALSE, World, cache, cite, lifetimes, messages, offline  # noqa: F401

UNKNOWN = [("doi", "10.1000/zzz"), ("pmid", "99999999"), ("arxiv_id", "2101.99999")]


@pytest.mark.parametrize("kind,value", UNKNOWN)
async def test_x_f3_true_title_is_found_and_needs_review(cache, kind, value):
    r = await World().verify({**cite(A), kind: value}, cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
    assert r["canonical"]["doi"] == A["doi"] and r["canonical"]["pmid"] == A["pmid"]
    c = r["input_check"]
    assert c["status"] == "identifier_not_found" and c["identifier"]["not_found"] == [kind]
    assert c["title_search"]["record"]["doi"] == A["doi"]
    assert {"crossref", "openalex", "pubmed"} <= set(c["title_search"]["databases"])
    assert "was not found in any database" in messages(r)
    assert await lifetimes(cache) == [24]


async def test_x_follow_up_leaves_semantic_scholar_out(cache):
    w = World()
    r = await w.verify(cite(A, doi="10.1000/zzz"), cache)
    assert len(w.asked("semantic_scholar")) == 1
    assert r["input_check"]["title_search"]["databases"] == ["crossref", "openalex", "pubmed"]


@pytest.mark.parametrize("kind,value", UNKNOWN[:2])
async def test_unknown_identifier_with_a_false_title_or_alone_is_a_miss_that_says_why(cache, kind, value):
    for citation in ({**FALSE, kind: value}, {kind: value}):
        r = await World().verify(citation, cache)
        assert r["verified"] is False and r["match_quality"] == "none"
        assert r["input_check"]["status"] == "identifier_not_found"


@pytest.mark.parametrize("db", ["crossref", "pubmed", "openalex", "semantic_scholar"])
async def test_failed_doi_lookup_is_not_called_not_found(cache, db):
    w = World(mode={db: "500"})
    r = await w.verify(cite(A, doi="10.1000/zzz"), cache)
    assert r["verified"] is False and r["databases_failed"] == [db]
    assert r["input_check"]["status"] == "identifier_not_checked" and r["input_check"]["identifier"]["not_found"] == []
    assert "could not be looked up" in messages(r) and "was not found" not in messages(r)
    assert r["input_check"]["title_search"] is None and await lifetimes(cache) == []


async def test_disabled_database_counts_as_a_failed_lookup(cache, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "")
    r = await World().verify(cite(A, doi="10.1000/zzz"), cache)
    assert r["input_check"]["status"] == "identifier_not_checked"


async def test_pmid_that_could_not_be_looked_up(cache):
    down = {"pubmed": "500", "semantic_scholar": "500"}
    # OpenAlex holds the paper under another PMID: the supplied one may be a different work.
    r = await World(mode=down).verify(cite(A, pmid="99999999"), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "low", True)
    assert r["input_check"]["status"] == "identifier_not_checked"
    assert r["input_check"]["title_search"]["record"]["doi"] == A["doi"]
    # Nothing contradicts it: verified, for review.
    r = await World(papers=[dict(A, pmid="")], mode=down).verify(cite(A, pmid="99999999"), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
    assert r["input_check"]["status"] == "identifier_not_checked"


async def test_second_identifier_is_used_when_the_first_is_unknown(cache):
    r = await World().verify(cite(A, doi="10.1000/zzz", pmid=A["pmid"]), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
    assert r["input_check"]["identifier"]["type"] == "pmid" and r["input_check"]["identifier"]["not_found"] == ["doi"]
    r = await World().verify(cite(B, doi="10.1000/zzz", pmid=A["pmid"]), cache)
    assert r["match_quality"] == "conflict" and r["canonical"]["doi"] == A["doi"]


async def test_unknown_second_identifier_beside_a_good_doi_needs_review(cache):
    w = World(papers=[dict(A, pmid="", arxiv="")])
    for extra in (dict(pmid="99999999"), dict(arxiv_id="2101.99999")):
        r = await w.verify(cite(A, doi=A["doi"], **extra), cache)
        assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
        assert r["input_check"]["status"] == "identifier_not_found"
