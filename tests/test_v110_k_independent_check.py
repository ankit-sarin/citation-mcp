"""v1.1.0 (CM-112B Part 5): defects found by the independent check. The numbers are its findings."""

from __future__ import annotations

import httpx
import pytest

from citation_mcp import server
from citation_mcp.cache import make_cache_key
from citation_mcp.input_check import clean_arxiv
from citation_mcp.scoring import normalize_doi, title_numbers_differ
from tests._world import A, ALL_DBS, B, World, cache, cite, messages, offline  # noqa: F401


def only(monkeypatch, db, papers):
    """``db`` holds just these papers."""
    original = getattr(World, db)
    monkeypatch.setattr(World, db, lambda self, path, q: original(World(papers), path, q))


# 1, 2 ------------------------------------------------------------------------------------------

S20 = dict(A, doi="10.1000/s20", pmid="33333333", oa="W20", s2="s20", title="Colorectal cancer statistics, 2020", year=2020)
S21 = dict(A, doi="10.1000/s21", pmid="44444444", oa="W21", s2="s21", title="Colorectal cancer statistics, 2021", year=2021)


async def test_1_two_editions_are_not_merged(cache, monkeypatch):
    only(monkeypatch, "crossref", [S21])
    r = await World([S20]).verify(cite(S20), cache)
    assert r["verified"] is True
    assert (r["canonical"]["doi"], r["canonical"]["pmid"], r["canonical"]["title"]) == (S20["doi"], S20["pmid"], S20["title"])
    assert "crossref" not in r["databases_confirmed"] and "excluded_crossref" in messages(r)


async def test_1_two_papers_with_one_title_are_not_merged(cache, monkeypatch):
    twin = dict(A, doi="10.1000/twin", pmid="55555555", oa="W5", s2="s5", journal="Radiology")
    only(monkeypatch, "crossref", [twin])
    r = await World().verify(cite(A), cache)
    assert r["verified"] is True and r["canonical"]["doi"] == A["doi"] and r["canonical"]["pmid"] == A["pmid"]
    assert "excluded_crossref" in messages(r)


async def test_1_control_a_preprint_and_its_publication_are_still_merged(cache, monkeypatch):
    only(monkeypatch, "openalex", [dict(A, doi="10.48550/arxiv.2101.00001")])
    r = await World().verify(cite(A), cache)
    assert r["databases_confirmed"] == sorted(ALL_DBS)


async def test_2_a_pmid_match_takes_nothing_from_part_two(cache, monkeypatch):
    one = dict(A, title="Surgical anatomy of the pelvic floor: part I", pubmed_no_doi=True)
    two = dict(A, doi="10.1000/p2", pmid="66666666", oa="W66", s2="s66", title="Surgical anatomy of the pelvic floor: part II")
    only(monkeypatch, "crossref", [two])
    only(monkeypatch, "openalex", [dict(two, pmid=None)])
    r = await World([one], mode={"semantic_scholar": "empty"}).verify(cite(one, pmid=one["pmid"]), cache)
    assert r["verified"] is True and r["databases_confirmed"] == ["pubmed"]
    assert r["canonical"]["title"] == one["title"] and r["canonical"]["doi"] is None


@pytest.mark.parametrize("a,b,expected", [
    ("Cancer statistics, 2020", "Cancer statistics, 2021", True), ("Anatomy: part I", "Anatomy: part II", True),
    ("Anatomy: part II", "Anatomy: part 2", False), ("Anatomy", "Anatomy: part 2", False),
    ("COVID-19 surgery", "COVID 19 surgery", False), ("Plain title", "Plain title", False), (None, "Part 2", False)])
def test_title_numbers(a, b, expected):
    assert title_numbers_differ(a, b) is expected and title_numbers_differ(b, a) is expected


# 5, 6, 8 ---------------------------------------------------------------------------------------


async def test_5_an_arxiv_id_of_another_paper_counts_when_the_pmid_was_not_checked(cache):
    r = await World([dict(A, arxiv=None, pmid=None), B], mode={"pubmed": "500", "semantic_scholar": "429"}).verify(
        cite(A, pmid=A["pmid"], arxiv_id=B["arxiv"]), cache)
    assert r["verified"] is False and r["match_quality"] == "conflict"
    assert r["input_check"]["identifier"]["not_checked"] == ["pmid"]


async def test_6_pubmed_decides_which_pmid_a_doi_has(cache, monkeypatch):
    only(monkeypatch, "semantic_scholar", [dict(A, pmid=B["pmid"])])
    r = await World().verify(cite(A, doi=A["doi"], pmid=B["pmid"]), cache)
    assert r["verified"] is False and r["match_quality"] == "conflict"


async def test_8_a_correct_pmid_is_used_when_the_doi_could_not_be_checked(cache):
    w = World(mode={"semantic_scholar": "429"})
    r = await w.verify(cite(A, doi="10.1000/aa", pmid=A["pmid"]), cache)
    assert ("pubmed", "/entrez/eutils/efetch.fcgi?" + A["pmid"]) in w.log
    # The record has another DOI, and the supplied one could not be ruled out: reported, not adopted.
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "low", True)
    assert r["input_check"]["status"] == "identifier_not_checked"
    assert r["input_check"]["title_search"]["record"]["pmid"] == A["pmid"]


async def test_8_the_pmid_is_enough_when_its_record_has_no_doi(cache):
    r = await World([dict(A, pubmed_no_doi=True)], mode={"semantic_scholar": "429"}).verify(
        {"doi": "10.1000/aa", "pmid": A["pmid"], "title": A["title"]}, cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
    assert r["input_check"]["status"] == "identifier_not_checked"


# 12, 13, 14 --------------------------------------------------------------------------------------


@pytest.mark.parametrize("form", ["10.1000/AAA.", "DOI 10.1000/aaa", "doi: 10.1000/aaa", "doi.org/10.1000/aaa",
                                  "https://www.doi.org/10.1000/aaa", "doi:https://doi.org/10.1000/aaa",
                                  "https://doi.org/10.1000/aaa?utm_source=x", "https://dx.doi.org/10.1000/aaa;"])
async def test_12_common_doi_forms_are_cleaned(cache, form):
    assert normalize_doi(form) == "10.1000/aaa"
    r = await World().verify(cite(A, doi=form), cache)
    assert r["verified"] is True and r["match_quality"] == "high" and r["input_check"]["status"] == "agrees"


@pytest.mark.parametrize("doi", ["10.1002/(sici)1096-9098(199805)68:1<1::aid-jso1>3.0.co;2-#", "10.1000/a?b", "10.1000/a%b"])
async def test_13_reserved_characters_in_a_doi_reach_the_databases(cache, doi):
    assert normalize_doi(doi) == doi
    r = await World([dict(A, doi=doi, pubmed_no_doi=True)]).verify({"doi": doi}, cache)
    assert r["verified"] is True and r["databases_confirmed"] == ["crossref", "openalex", "semantic_scholar"]


@pytest.mark.parametrize("form", ["arXiv:2101.00001 [cs.CV]", "arXiv 2101.00001", "10.48550/arXiv.2101.00001",
                                  "https://arxiv.org/pdf/2101.00001v2.pdf", "arxiv.org/abs/2101.00001"])
async def test_14_arxiv_forms_are_cleaned(cache, form):
    assert clean_arxiv(form).split("v")[0] == A["arxiv"]
    assert (await World().verify(cite(A, arxiv_id=form), cache))["input_check"]["status"] == "agrees"
    assert (await World().resolve(form, "arxiv", cache))["identifier_status"] == "found"


async def test_14_old_style_arxiv_id(cache):
    old = dict(A, arxiv="hep-th/9901001")
    r = await World([old]).resolve("hep-th/9901001", "arxiv", cache)
    assert r["identifier_status"] == "found" and r["resolved"]["arxiv"] == "hep-th/9901001"


# 17 to 21 --------------------------------------------------------------------------------------


async def test_17_a_skipped_search_without_the_year_is_named(cache):
    r = await World(mode={"semantic_scholar": "429"}).verify(cite(A, year=2010), cache)
    assert r["verified"] is False and "search without the year was not made" in messages(r)


@pytest.mark.parametrize("citation", [cite(A), {"doi": A["doi"]}])
async def test_18_listed_pmids_without_records_are_a_failure(cache, monkeypatch, citation):
    original = World.pubmed
    monkeypatch.setattr(World, "pubmed", lambda self, path, q: httpx.Response(200, text="<PubmedArticleSet/>")
                        if path.endswith("efetch.fcgi") else original(self, path, q))
    assert (await World().verify(citation, cache))["databases_failed"] == ["pubmed"]


@pytest.mark.parametrize("db,payload", [("crossref", {"message": {"items": [{}]}}), ("openalex", {"results": [{}]}),
                                        ("semantic_scholar", {"data": [{}]})])
async def test_19_empty_objects_and_missing_pages_are_failures(cache, monkeypatch, db, payload):
    for reply in (httpx.Response(200, json=payload), httpx.Response(404, text="<html>")):
        monkeypatch.setattr(World, db, lambda self, path, q, reply=reply: reply)
        assert (await World().verify(cite(A), cache, force_refresh=True))["databases_failed"] == [db]


async def test_20_an_arxiv_error_entry_is_a_failure(cache, monkeypatch):
    feed = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/api/errors#incorrect_id</id>'
            "<title>Error</title></entry></feed>")
    monkeypatch.setattr(World, "arxiv", lambda self, path, q: httpx.Response(200, text=feed))
    r = await World().verify(cite(A, arxiv_id="2101.00001"), cache)
    assert "arxiv" in r["databases_failed"] and r["input_check"]["identifier"]["not_found"] == []


def test_21_the_cache_key_sees_where_the_main_title_ends():
    assert make_cache_key({"title": "Rectal surgery now: a trial"}) != make_cache_key({"title": "Rectal surgery now a trial"})


# 22, 23 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [dict(cite(A), authors=5), dict(cite(A), authors=[{"family": 5}]), dict(cite(A), journal=7),
                                 dict(cite(A), journal=["Annals"]), "a string", None, dict(cite(A), authors=[None, 3])])
async def test_22_one_bad_citation_does_not_lose_the_others(cache, bad):
    r = await World().bulk([cite(A, doi=A["doi"]), bad], cache)
    assert r["results"][0]["verified"] is True and sum(r["summary"]["by_match_quality"].values()) == 2
    second = r["results"][1]
    if isinstance(bad, dict):
        assert second["verified"] is True and "could not be read" in messages(second)
    else:
        assert second["error"] == "citation_must_be_an_object"


async def test_22_an_unexpected_error_stays_with_its_citation(cache, monkeypatch):
    original = server._decide

    async def decide(citation, *a):
        if citation["title"] == B["title"]:
            raise RuntimeError("boom")
        return await original(citation, *a)
    monkeypatch.setattr(server, "_decide", decide)
    r = await World().bulk([cite(A), cite(B)], cache)
    assert r["results"][0]["verified"] is True
    assert r["results"][1]["error"] == "verification_failed" and "RuntimeError" in r["results"][1]["message"]


@pytest.mark.parametrize("db,change", [
    ("crossref", {"title": [{"x": 1}]}), ("crossref", {"title": [5]}), ("crossref", {"container-title": [7]}),
    ("crossref", {"author": [{"family": 5}]}), ("openalex", {"display_name": {"a": 1}}), ("openalex", {"publication_year": "n/a"}),
    ("openalex", {"primary_location": {"source": {"display_name": 5}}})])
async def test_23_a_malformed_field_is_a_failure_of_that_database(cache, monkeypatch, db, change):
    import tests._world as w
    name = {"crossref": "crossref_item", "openalex": "openalex_item"}[db]
    original = getattr(w, name)
    monkeypatch.setattr(w, name, lambda p: {**original(p), **change})
    for citation in (cite(A), cite(A, doi=A["doi"])):
        r = await World().verify(citation, cache, force_refresh=True)
        assert r["verified"] is True and r["databases_failed"] == [db]
    assert db in (await World().resolve(A["doi"], "doi", cache))["databases_failed"]


# 24, 25, 26 ------------------------------------------------------------------------------------


async def test_24a_a_record_without_the_doi_asked_for_is_not_used(cache, monkeypatch):
    import tests._world as w
    item = {k: v for k, v in w.openalex_item(B).items() if k != "doi"}
    monkeypatch.setattr(World, "openalex", lambda self, path, q: httpx.Response(200, json=item))
    r = await World(mode={"pubmed": "empty"}).resolve(A["doi"], "doi", cache)
    assert r["resolved"]["openalex"] is None and r["resolved"]["pmid"] == A["pmid"] and "has no doi" in messages(r)


async def test_24b_a_doi_that_belongs_to_another_pmid_is_not_adopted(cache, monkeypatch):
    only(monkeypatch, "semantic_scholar", [dict(A, doi=B["doi"])])
    r = await World([dict(A, pubmed_no_doi=True), B]).resolve(A["pmid"], "pmid", cache)
    assert r["resolved"]["pmid"] == A["pmid"] and r["resolved"]["doi"] is None and r["resolved"]["openalex"] is None
    assert "belongs to another record" in messages(r)


@pytest.mark.parametrize("given,kind,own", [("https://openalex.org/W111", "openalex", "W111"), ("s2AAA", "semantic_scholar", "s2aaa")])
async def test_25_another_form_of_the_identifier_is_not_a_disagreement(cache, monkeypatch, given, kind, own):
    original = World._get
    monkeypatch.setattr(World, "_get", lambda self, key, value: original(self, key, value))
    r = await World().resolve(given, kind, cache)
    assert r["identifier_status"] == "found" and r["resolved"][kind] == own and "disagree" not in messages(r)


async def test_26_a_blank_identifier_is_an_input_error(cache):
    assert (await World().resolve("  ", "doi", cache))["error"] == "identifier_required"
