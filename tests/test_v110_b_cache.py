"""v1.1.0 (b): a result shaped by a failure does not outlive the failure (CM-112A D1 to D4, G2, G5)."""

from __future__ import annotations

import pytest

from citation_mcp import cache as cache_module
from citation_mcp import server
from citation_mcp.cache import make_cache_key
from citation_mcp.pacing import RateBudgetExhausted
from tests._world import A, ALL_DBS, B, World, cache, cite, lifetimes, offline  # noqa: F401

ALL_DOWN = {db: "500" for db in ALL_DBS}


class Refused:
    """A client whose every request is refused by the call's time budget."""

    enabled = True

    def __init__(self, name):
        self.name = name

    def __getattr__(self, _):
        async def call(*a, **kw):
            raise RateBudgetExhausted(self.name)
        return call


async def test_d1_miss_with_every_database_down_is_not_cached(cache):
    assert (await World(mode=ALL_DOWN).verify(cite(A), cache))["verified"] is False
    assert await lifetimes(cache) == []
    assert (await World().verify(cite(A), cache))["verified"] is True


@pytest.mark.parametrize("db", ["pubmed", "openalex", "semantic_scholar"])
async def test_d2_miss_with_one_unreadable_database_is_not_cached(cache, db):
    await World(papers=[B], mode={db: "html"}).verify(cite(A), cache)
    assert await lifetimes(cache) == []


@pytest.mark.parametrize("db", ["pubmed", "openalex", "semantic_scholar"])
async def test_d3_match_with_one_unreadable_database_is_kept_a_day(cache, db):
    assert (await World(mode={db: "html"}).verify(cite(A), cache))["verified"] is True
    assert await lifetimes(cache) == [24]


async def test_d3_match_without_the_openalex_key_is_kept_a_day(cache, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "")
    await World().verify(cite(A), cache)
    assert await lifetimes(cache) == [24]


async def test_d4_miss_while_arxiv_is_rate_limited_is_not_cached(cache):
    await World(papers=[B], mode={"arxiv": "429"}).verify({**cite(A), "arxiv_id": A["arxiv"]}, cache)
    assert await lifetimes(cache) == []


async def test_control_lifetimes_of_clean_results(cache):
    await World().verify(cite(A), cache)
    assert await lifetimes(cache) == [14 * 24]
    await World(papers=[B]).verify(cite(A, year=None), cache)
    assert sorted(await lifetimes(cache)) == [24, 14 * 24]


async def test_control_match_with_http_500_is_kept_a_day_and_budget_skip_is_not_cached(cache):
    await World().verify(cite(A), cache, replace={"semantic_scholar": Refused("semantic_scholar")})
    assert await lifetimes(cache) == []
    await World(mode={"semantic_scholar": "500"}).verify(cite(A), cache)
    assert await lifetimes(cache) == [24]


def test_verify_key_version_is_4_and_changes_the_key(monkeypatch):
    assert cache_module._CACHE_KEY_VERSION == 4
    new = make_cache_key(cite(A))
    monkeypatch.setattr(cache_module, "_CACHE_KEY_VERSION", 3)
    assert make_cache_key(cite(A)) != new


def test_resolve_key_carries_a_version(monkeypatch):
    key = server._resolve_cache_key("doi", A["doi"])
    assert key.startswith("resolve:v2:doi:")
    monkeypatch.setattr(server, "_RESOLVE_KEY_VERSION", 3)
    assert server._resolve_cache_key("doi", A["doi"]) != key


def test_pmid_forms_share_one_key():
    assert make_cache_key({"pmid": "PMID: 11111111"}) == make_cache_key({"pmid": "11111111"})
    assert server._resolve_cache_key("pmid", "PMID: 11111111") == server._resolve_cache_key("pmid", "011111111")


async def test_g5_resolve_miss_with_every_database_down_is_not_cached(cache):
    await World(mode=ALL_DOWN).resolve(A["doi"], "doi", cache)
    assert await lifetimes(cache) == []
    assert (await World().resolve(A["doi"], "doi", cache))["resolved"]["pmid"] == A["pmid"]


async def test_g2_resolve_with_unreadable_databases_is_reported_and_kept_a_day(cache):
    down = dict(pubmed="html", openalex="html", semantic_scholar="html")
    r = await World(mode=down).resolve(A["doi"], "doi", cache)
    assert r["databases_failed"] == ["openalex", "pubmed", "semantic_scholar"]
    assert await lifetimes(cache) == [24]


async def test_g2_resolve_openalex_id_without_the_key_is_reported_and_not_cached(cache, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "")
    r = await World().resolve("W111", "openalex", cache)
    assert r["databases_failed"] == ["openalex"] and r["warnings"]
    assert await lifetimes(cache) == []
