"""v1.1.0 (d): an identifier match is verified only when no supplied title or identifier
points to a different work (CM-112A A1, A2, A3, B)."""

from __future__ import annotations

import pytest

from citeidentity import server
from tests._world import A, ALL_DBS, B, FALSE, World, cache, cite, lifetimes, messages, offline  # noqa: F401

IDS = [dict(doi=A["doi"]), dict(pmid=A["pmid"]), dict(arxiv_id=A["arxiv"])]
NAMES = ["doi", "pmid", "arxiv"]
FOLLOW_UP = ["crossref", "openalex", "pubmed"]


def is_conflict(r) -> bool:
    return (r["verified"], r["match_quality"], r["requires_review"], r["confidence"], r["databases_confirmed"],
            r["input_check"]["status"]) == (False, "conflict", True, 0.0, [], "conflict")


@pytest.mark.parametrize("identifier", IDS, ids=NAMES)
@pytest.mark.parametrize("fields", [FALSE, cite(A, title=FALSE["title"]), cite(B)], ids=["all false", "title false", "paper B"])
async def test_a_title_of_another_work_is_a_conflict(cache, identifier, fields):
    r = await World().verify({**fields, **identifier}, cache)
    assert is_conflict(r)
    assert r["canonical"]["title"] == A["title"]
    assert "conflict: the supplied title does not match" in messages(r)
    search = r["input_check"]["title_search"]
    assert set(FOLLOW_UP) <= set(search["databases"]) and search["failed"] == []
    if fields == cite(B):
        assert search["record"]["doi"] == B["doi"] and search["record"]["title_verdict"] == "agree"
    else:
        assert search["record"] is None


async def test_architects_case_real_doi_invented_title_false_author_wrong_year(cache):
    r = await World().verify({"doi": A["doi"], "title": "Quantum effects of piano music on hernia mesh integration",
                              "authors": ["Fictitious, Quentin"], "year": 1997}, cache)
    assert is_conflict(r)
    assert set(r["input_check"]["differences"]) == {"first_author", "year"}


async def test_conflict_search_leaves_semantic_scholar_out(cache):
    w = World()
    r = await w.verify(cite(B, doi=A["doi"]), cache)
    assert r["input_check"]["title_search"]["databases"] == FOLLOW_UP
    assert w.asked("semantic_scholar") == ["/graph/v1/paper/DOI:" + A["doi"]]


@pytest.mark.parametrize("identifier", IDS, ids=NAMES)
async def test_control_full_agreement_is_verified_without_warning(cache, identifier):
    r = await World().verify({**cite(A), **identifier}, cache)
    assert (r["verified"], r["match_quality"], r["confidence"], r["requires_review"], r["warnings"]) == (True, "high", 1.0, False, [])
    assert r["canonical"]["doi"] == A["doi"] and set(ALL_DBS) <= set(r["databases_confirmed"])


@pytest.mark.parametrize("identifier", IDS, ids=NAMES)
async def test_control_missing_subtitle_stays_verified(cache, identifier):
    r = await World().verify({**cite(A, title="Laparoscopic versus open resection for rectal cancer"), **identifier}, cache)
    assert r["verified"] is True and r["requires_review"] is False and r["warnings"] == []


async def test_translated_title_matching_one_database_is_not_a_conflict(cache):
    german = dict(A, title="Open pelvic fracture: treatment strategy and results in 12 patients", crossref_title="Die offene Beckenfraktur")
    r = await World(papers=[german]).verify(cite(german, doi=A["doi"]), cache)
    assert r["verified"] is True and r["requires_review"] is False and r["canonical"]["title"] == german["title"]
    r = await World(papers=[german]).verify(cite(german, doi=A["doi"], title="Die offene Beckenfraktur"), cache)
    assert r["verified"] is True and r["canonical"]["title"] == "Die offene Beckenfraktur"


async def test_title_in_the_review_band_is_verified_but_needs_review(cache):
    r = await World().verify(cite(A, doi=A["doi"], title="Laparoscopic versus open surgery for cancer of the rectum: randomised trial"), cache)
    assert r["verified"] is True and r["requires_review"] is True and r["input_check"]["status"] == "review"
    assert "only in part" in messages(r)


async def test_record_without_a_title_needs_review(cache):
    class Untitled:
        async def search_by_doi(self, doi):
            return {"source": "crossref", "doi": doi, "title": None, "authors": [], "year": 2018}
    r = await server.verify_citation(cite(A, doi=A["doi"]), Untitled(), cache)
    assert r["verified"] is True and r["requires_review"] is True


# -- two identifiers ---------------------------------------------------------------


@pytest.mark.parametrize("fields,canonical", [(cite(A), A), (cite(B), B), ({}, A), (FALSE, A)],
                         ids=["title A", "title B", "no title", "false title"])
@pytest.mark.parametrize("second", ["pmid", "arxiv"])
async def test_b_identifiers_of_two_works_are_a_conflict(cache, fields, canonical, second):
    w = World()
    r = await w.verify({**fields, "doi": A["doi"], {"pmid": "pmid", "arxiv": "arxiv_id"}[second]: B[second]}, cache)
    assert is_conflict(r)
    assert r["canonical"]["title"] == canonical["title"]
    assert r["input_check"]["identifier"]["other_identifiers"][0]["record"]["title"] == B["title"]
    assert "belong to different records" in messages(r)
    assert (r["input_check"]["title_search"] is not None) == (fields == FALSE)


async def test_b_pmid_and_arxiv_id_of_two_works_are_a_conflict(cache):
    r = await World().verify(cite(A, pmid=A["pmid"], arxiv_id=B["arxiv"]), cache)
    assert is_conflict(r) and r["canonical"]["title"] == A["title"]


async def test_b_same_title_under_two_dois_keeps_the_dois_record(cache):
    twin = dict(A, doi="10.1000/twin", pmid="33333333", oa="W333", s2="s2twin", arxiv="2101.00009", journal="Surgery")
    r = await World(papers=[A, twin]).verify(cite(A, doi=A["doi"], pmid="33333333"), cache)
    assert is_conflict(r) and r["canonical"]["doi"] == A["doi"]


async def test_b_pmid_other_than_the_records_that_does_not_exist_is_a_conflict(cache):
    r = await World().verify(cite(A, doi=A["doi"], pmid="99999999"), cache)
    assert is_conflict(r) and "is not the one on the record" in messages(r)


async def test_control_all_identifiers_of_one_work_agree_at_no_extra_request(cache):
    w = World()
    r = await w.verify(cite(A, doi=A["doi"], pmid=A["pmid"], arxiv_id=A["arxiv"]), cache)
    assert r["verified"] is True and r["requires_review"] is False and r["warnings"] == []
    assert len(w.log) == 6  # Crossref 1, PubMed 2, OpenAlex 1, Semantic Scholar 1, arXiv 1


async def test_pmid_is_looked_up_when_no_record_carries_one(cache):
    # PubMed holds the paper without its DOI, and no other database knows the PMID.
    plain = dict(A, pubmed_no_doi=True)
    w = World(papers=[plain], mode={"openalex": "500", "semantic_scholar": "500"})
    r = await w.verify(cite(A, doi=A["doi"], pmid=A["pmid"]), cache)
    assert r["verified"] is True and r["requires_review"] is False
    assert r["canonical"]["pmid"] == A["pmid"]
    assert any(path.endswith("?" + A["pmid"]) for path in w.asked("pubmed"))
    other = dict(B, pubmed_no_doi=True)
    r = await World(papers=[plain, other], mode={"openalex": "500", "semantic_scholar": "500"}).verify(
        cite(A, doi=A["doi"], pmid=B["pmid"]), cache)
    assert is_conflict(r)


async def test_control_arxiv_doi_and_its_id_agree(cache):
    p = dict(A, doi="10.48550/arxiv.2101.00001")
    r = await World(papers=[p], mode={"semantic_scholar": "500"}).verify(cite(p, doi=p["doi"], arxiv_id="arXiv:2101.00001v2"), cache)
    assert r["verified"] is True and r["requires_review"] is False


async def test_a_same_titled_record_with_another_doi_is_not_merged(cache):
    # Crossref holds only another work with the same title; PubMed holds the PMID's record.
    class CrossrefTwin(World):
        def crossref(self, path, q):
            return World(papers=[dict(A, doi="10.1000/twin")]).crossref(path, q)
    r = await CrossrefTwin().verify(cite(A, pmid=A["pmid"]), cache)
    assert r["verified"] is True and r["canonical"]["doi"] == A["doi"] and "crossref" not in r["databases_confirmed"]


async def test_control_alias_record_still_contributes_when_the_title_agrees(cache):
    r = await World(s2_doi="10.1000/alias").verify(cite(A, doi=A["doi"]), cache)
    assert r["verified"] is True and r["canonical"]["paper_id"] == A["s2"] and r["canonical"]["doi"] == A["doi"]
    r = await World(papers=[A, B], esearch_doi_pmid=B["pmid"]).verify(cite(A, doi=A["doi"]), cache, force_refresh=True)
    assert "pubmed" not in r["databases_confirmed"] and r["canonical"]["pmid"] == A["pmid"]


async def test_conflict_lifetimes(cache):
    await World().verify(cite(B, doi=A["doi"]), cache)
    assert await lifetimes(cache) == [24]
    r = await World(mode={"openalex": "500"}).verify(cite(B, pmid=A["pmid"]), cache)
    assert is_conflict(r) and await lifetimes(cache) == [24]  # the second one was not kept
