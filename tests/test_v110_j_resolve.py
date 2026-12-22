"""v1.1.0 (j): resolveIdentifier says when it found nothing, checks the record it was given and does
not depend on which database answers first (CM-112A G1 to G5)."""

from __future__ import annotations

import asyncio

import pytest

from tests._world import A, B, World, cache, lifetimes, messages, offline  # noqa: F401


@pytest.mark.parametrize("value,kind", [("10.1000/zzz", "doi"), ("99999999", "pmid"), ("2101.99999", "arxiv"),
                                        ("W999", "openalex"), ("nope", "semantic_scholar")])
async def test_g1_unknown_identifier_is_reported_as_not_found(cache, value, kind):
    r = await World().resolve(value, kind, cache)
    assert r["identifier_status"] == "not_found" and "was not found in any database" in messages(r)
    assert all(v is None for k, v in r["resolved"].items() if k != kind)
    assert await lifetimes(cache) == [24]


@pytest.mark.parametrize("value,kind", [(A["doi"], "doi"), (A["pmid"], "pmid"), (A["arxiv"], "arxiv"), (A["oa"], "openalex"),
                                        (A["s2"], "semantic_scholar")])
async def test_found_identifier_has_no_warning(cache, value, kind):
    r = await World().resolve(value, kind, cache)
    assert r["identifier_status"] == "found" and r["warnings"] == [] and r["resolved"]["doi"] in (A["doi"], None)
    assert await lifetimes(cache) == [14 * 24]


async def test_unknown_identifier_with_a_failure_is_not_checked_and_not_cached(cache):
    r = await World(mode={"pubmed": "500"}).resolve("10.1000/zzz", "doi", cache)
    assert r["identifier_status"] == "not_checked" and "was not found in any" not in messages(r)
    assert await lifetimes(cache) == []


async def test_g2_missing_openalex_key_is_not_checked(cache, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "")
    r = await World().resolve("W111", "openalex", cache)
    assert r["identifier_status"] == "not_checked" and "disabled" in messages(r)


async def test_g3_record_with_another_doi_is_not_used(cache):
    w = World(esearch_doi_pmid=B["pmid"], mode={"openalex": "500", "semantic_scholar": "500"})
    r = await w.resolve(A["doi"], "doi", cache)
    assert r["resolved"]["pmid"] is None
    assert "pubmed answered with a record that has another doi; it was not used" in messages(r)


async def test_g3_pubmed_record_without_a_doi_is_not_used(cache):
    w = World(papers=[A, dict(B, pubmed_no_doi=True)], esearch_doi_pmid=B["pmid"])
    r = await w.resolve(A["doi"], "doi", cache)
    assert r["resolved"]["pmid"] == A["pmid"] and "pubmed answered with a record that has no doi" in messages(r)


async def test_g3_follow_up_by_doi_is_checked_too(cache):
    w = World(papers=[dict(A, pmid=""), B], esearch_doi_pmid=B["pmid"])
    r = await w.resolve(A["oa"], "openalex", cache)
    assert r["resolved"]["pmid"] is None and "pubmed answered with a record that has another doi" in messages(r)


@pytest.mark.parametrize("slow", ["pubmed", "semantic_scholar"])
async def test_g4_disagreement_is_settled_in_a_fixed_order_with_a_warning(cache, slow):
    w = World(s2_doi="10.1000/other")
    client = w.clients()[slow]
    real = client.search_by_pmid

    async def late(value):
        await asyncio.sleep(0.03)
        return await real(value)
    client.search_by_pmid = late
    r = await w.resolve(A["pmid"], "pmid", cache, replace={slow: client})
    assert r["resolved"]["doi"] == A["doi"]
    assert "databases disagree on doi: semantic_scholar gives 10.1000/other; pubmed gives 10.1000/aaa, which is kept" in messages(r)


async def test_g5_failures_carry_a_warning_and_a_cache_hit_is_marked(cache):
    r = await World(mode={"pubmed": "500"}).resolve(A["doi"], "doi", cache)
    assert "pubmed request failed" in messages(r)
    again = await World().resolve(A["doi"], "doi", cache)
    assert again["warnings"][-1] == {"source": "cache"} and again["databases_failed"] == ["pubmed"]
