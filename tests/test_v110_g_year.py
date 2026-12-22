"""v1.1.0 (g): a real paper cited with a wrong year is found and flagged (CM-112A E)."""

from __future__ import annotations

import pytest

from tests._world import A, FALSE, World, cache, cite, messages, offline  # noqa: F401


@pytest.mark.parametrize("year", [2016, 2020, 1990])
async def test_e_wrong_year_is_found_as_a_year_conflict(cache, year):
    w = World()
    r = await w.verify(cite(A, year=year), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
    c = r["input_check"]
    assert c["status"] == "year_conflict" and c["differences"] == {"year": {"supplied": year, "record": 2018}}
    assert r["canonical"]["doi"] == A["doi"] and r["canonical"]["year"] == 2018
    assert c["title_search"]["databases"] == ["crossref", "openalex", "pubmed"]
    assert len(w.asked("semantic_scholar")) == 1
    assert "found only without the supplied year" in messages(r)


@pytest.mark.parametrize("change", [dict(authors=None), dict(authors=FALSE["authors"])], ids=["no author", "other author"])
async def test_e_without_an_agreeing_author_the_paper_is_reported_not_verified(cache, change):
    r = await World().verify(cite(A, year=2010, **change), cache)
    assert r["verified"] is False and r["match_quality"] == "none"
    assert all(r["canonical"][k] is None for k in ("doi", "pmid", "arxiv_id"))
    assert r["input_check"]["status"] == "year_conflict"
    assert r["input_check"]["title_search"]["record"]["doi"] == A["doi"]


async def test_e_similar_title_in_another_year_is_reported_as_low(cache):
    r = await World().verify(cite(A, title="Laparoscopic versus open resection for gastric cancer: a cohort study", year=2010), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "low", True)
    assert r["input_check"]["title_search"]["record"]["doi"] == A["doi"]


@pytest.mark.parametrize("db", ["crossref", "semantic_scholar"])
async def test_control_no_second_search_while_a_database_fails(cache, db):
    w = World(mode={db: "500"})
    r = await w.verify(cite(A, year=2010), cache)
    assert r["verified"] is False and len(w.asked("openalex")) == 1


async def test_control_no_second_search_without_a_year_or_after_a_match(cache):
    for citation in ({k: v for k, v in FALSE.items() if k != "year"}, cite(A)):
        w = World()
        await w.verify(citation, cache)
        assert len(w.asked("openalex")) == 1


async def test_unknown_doi_and_wrong_year_together(cache):
    r = await World().verify(cite(A, doi="10.1000/zzz", year=2010), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)
    assert r["input_check"]["status"] == "identifier_not_found" and "year" in r["input_check"]["differences"]


async def test_record_without_a_year_found_by_the_second_search(cache):
    class LateIndex(World):
        def crossref(self, path, q):  # the year filter hides a record that has no year
            return World(papers=[] if "filter" in q else [dict(A, year=None)]).crossref(path, q)
    r = await LateIndex(papers=[]).verify(cite(A), cache)
    assert r["verified"] is True and r["requires_review"] is True and r["input_check"]["status"] == "review"
