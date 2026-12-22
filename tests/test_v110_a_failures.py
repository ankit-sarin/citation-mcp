"""v1.1.0 (a): a database that did not give a readable answer is never a clean miss (CM-112A C1, C2, C3, C4)."""

from __future__ import annotations

import httpx
import pytest

from tests._world import A, ALL_DBS, B, FALSE, World, cache, cite, messages, offline  # noqa: F401


@pytest.mark.parametrize("db", ["pubmed", "openalex", "semantic_scholar"])
@pytest.mark.parametrize("citation", [cite(A), {"doi": A["doi"]}], ids=["title", "doi"])
async def test_c1_unparseable_reply_is_a_failure(cache, db, citation):
    r = await World(mode={db: "html"}).verify(citation, cache)
    assert db in r["databases_failed"]
    assert f"{db} request failed: UnreadableReply" in messages(r)
    assert r["verified"] is True


@pytest.mark.parametrize("db", ALL_DBS)
async def test_control_http_500_and_unparseable_crossref_are_reported(cache, db):
    assert (await World(mode={db: "500"}).verify(cite(A), cache, force_refresh=True))["databases_failed"] == [db]
    assert "crossref" in (await World(mode={"crossref": "html"}).verify(cite(A), cache, force_refresh=True))["databases_failed"]


async def test_c1_unparseable_arxiv_is_a_failure(cache):
    r = await World(mode={"arxiv": "html"}).verify({**FALSE, "arxiv_id": A["arxiv"]}, cache)
    assert "arxiv" in r["databases_failed"]


async def test_c1_total_miss_with_three_unreadable_databases_says_so(cache):
    r = await World(papers=[B], mode=dict(pubmed="html", openalex="html", semantic_scholar="html")).verify(cite(A), cache)
    assert r["verified"] is False
    assert r["databases_failed"] == ["openalex", "pubmed", "semantic_scholar"]


async def test_c2_disabled_openalex_is_reported(cache, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "")
    r = await World().verify(cite(A), cache)
    assert r["databases_failed"] == ["openalex"] and "openalex" not in r["databases_queried"]
    assert "openalex not queried: it is disabled" in messages(r)


WRONG_SHAPES = {
    "crossref": [{"status": "ok", "message": None}, {"message": {}}, {"message": {"items": None}}, {"message": {"items": ["x"]}}],
    "openalex": [{"error": "x", "message": "y"}, {"results": None}, {"results": {"a": 1}}],
    "semantic_scholar": [{"message": "y"}, {"data": None}, {"total": 3}],
    "pubmed": [{"esearchresult": {"ERROR": "backend failed"}}, {"esearchresult": {}}, {"error": "limit"},
               {"esearchresult": {"ERROR": "x", "idlist": []}}],
}


@pytest.mark.parametrize("db,payload", [(db, p) for db, ps in WRONG_SHAPES.items() for p in ps])
@pytest.mark.parametrize("citation", [cite(A), {"doi": A["doi"]}], ids=["title", "doi"])
async def test_c3_wrong_shape_is_a_failure(cache, monkeypatch, db, payload, citation):
    monkeypatch.setattr(World, db, lambda self, path, q: httpx.Response(200, json=payload))
    r = await World().verify(citation, cache)
    assert db in r["databases_failed"]
    assert db in messages(r)


@pytest.mark.parametrize("db", ALL_DBS)
@pytest.mark.parametrize("payload", [[], "text"])
async def test_control_json_that_is_not_an_object_is_a_failure_in_a_title_search(cache, monkeypatch, db, payload):
    monkeypatch.setattr(World, db, lambda self, path, q: httpx.Response(200, json=payload))
    assert (await World().verify(cite(A), cache))["databases_failed"] == [db]


@pytest.mark.parametrize("db", ["openalex", "semantic_scholar"])
async def test_c3_json_that_is_not_an_object_is_a_failure_in_a_doi_lookup(cache, monkeypatch, db):
    monkeypatch.setattr(World, db, lambda self, path, q: httpx.Response(200, json=[]))
    assert (await World().verify({"doi": A["doi"]}, cache))["databases_failed"] == [db]


async def test_c3_openalex_work_lookup_with_wrong_shape_is_a_failure(cache, monkeypatch):
    monkeypatch.setattr(World, "openalex", lambda self, path, q: httpx.Response(200, json={"error": "x"}))
    r = await World().resolve("W111", "openalex", cache)
    assert "openalex" in r["databases_failed"]


@pytest.mark.parametrize("body", [
    "<eFetchResult><ERROR>x</ERROR></eFetchResult>",
    "<PubmedArticleSet><PubmedBookArticle><BookDocument/></PubmedBookArticle></PubmedArticleSet>",
], ids=["error document", "book"])
async def test_c3_pubmed_efetch_without_a_readable_article_is_a_failure(cache, monkeypatch, body):
    real = World.pubmed
    monkeypatch.setattr(World, "pubmed", lambda self, path, q: httpx.Response(200, text=body)
                        if path.endswith("efetch.fcgi") else real(self, path, q))
    r = await World().verify({"doi": A["doi"]}, cache)
    assert "pubmed" in r["databases_failed"]


async def test_c3_arxiv_reply_that_is_not_a_feed_is_a_failure(cache, monkeypatch):
    monkeypatch.setattr(World, "arxiv", lambda self, path, q: httpx.Response(200, text="<html><p>notice</p></html>"))
    r = await World().verify({**FALSE, "arxiv_id": A["arxiv"]}, cache)
    assert "arxiv" in r["databases_failed"]


async def test_control_empty_replies_stay_clean_misses(cache, monkeypatch):
    r = await World(papers=[B]).verify(cite(A), cache)
    assert r["verified"] is False and r["databases_failed"] == []
    # Semantic Scholar may leave ``data`` out when a search finds nothing.
    monkeypatch.setattr(World, "semantic_scholar", lambda self, path, q: httpx.Response(200, json={"total": 0, "offset": 0}))
    r = await World(papers=[B]).verify(cite(A), cache, force_refresh=True)
    assert r["databases_failed"] == []


@pytest.mark.parametrize("form", ["PMID: 11111111", "pmid11111111", "PMID 011111111",
                                  "https://pubmed.ncbi.nlm.nih.gov/11111111/"])
async def test_c4_pmid_with_a_prefix_is_used(cache, form):
    r = await World().verify({"pmid": form}, cache)
    assert r["verified"] is True and r["canonical"]["pmid"] == A["pmid"] and r["warnings"] == []


@pytest.mark.parametrize("bad", ["PMC1234567", "12 34", "n/a", "0", "1234567890"])
async def test_c4_unusable_pmid_gives_a_warning(cache, bad):
    w = World()
    r = await w.verify({"pmid": bad}, cache)
    assert r["verified"] is False and "could not be read as a PMID" in messages(r)
    assert w.log == []
    assert r["canonical"]["pmid"] == bad


async def test_c4_resolve_identifier_cleans_and_warns(cache):
    r = await World().resolve("PMID: 11111111", "pmid", cache)
    assert r["resolved"]["pmid"] == A["pmid"] and r["resolved"]["doi"] == A["doi"]
    r = await World().resolve("PMC123", "pmid", cache)
    assert "could not be read as a PMID" in messages(r)
