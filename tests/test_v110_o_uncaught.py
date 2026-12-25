"""v1.1.0 (CM-112C, second independent check): code changes that no earlier test caught.

Each test fails with the change named in its docstring (numbers of the list made at 38a85a2). They
pin behaviour this brief did not change, so they also pass on that tree, except
test_blank_authors_are_no_authors."""

from __future__ import annotations

import httpx
import pytest

from citeidentity.scoring import _title_similarity
from tests._world import A, World, cache, cite, messages, offline  # noqa: F401

NOT_THERE = "10.1000/none"


class PerDatabase(World):
    """A world in which every database holds its own list of papers."""

    def __init__(self, held, **kw):
        super().__init__([], **kw)
        self.held = held

    def transport(self, db):
        inner = super().transport(db).handler

        def handle(request):
            self.papers = self.held.get(db, [])
            return inner(request)
        return httpx.MockTransport(handle)


async def test_main_title_counts_even_when_the_words_are_not_consecutive(cache):
    """title_rule.py#15. A title escaped three times keeps its tags as words in one of the two
    comparisons; the subtitle allowance still sees the main title."""
    held = dict(A, title="Hernia &amp;amp;lt;i&amp;amp;gt;repair&amp;amp;lt;/i&amp;amp;gt; in adults: a survey of ten centres")
    r = await PerDatabase({"crossref": [held]}).verify({"doi": A["doi"], "title": "Hernia repair in adults"}, cache)
    assert (r["verified"], r["requires_review"]) == (True, False)


async def test_equally_good_record_titles_keep_the_first_databases_record(cache):
    """title_rule.py#32."""
    one = dict(A, title="Repair of inguinal hernia: mesh fixation by glue")
    two = dict(A, title="Repair of inguinal hernia: open sutures and clip")
    title = "Repair of inguinal hernia"
    assert _title_similarity(title, one["title"]) == _title_similarity(title, two["title"])
    r = await PerDatabase({"crossref": [one], "openalex": [two]}).verify({"doi": A["doi"], "title": title}, cache)
    assert r["canonical"]["title"] == one["title"] and r["databases_confirmed"] == ["crossref"]


async def test_an_arxiv_id_without_a_number_matches_no_record(cache):
    """input_check.py#2. "v1" is empty once the version is cut off, and so is a missing arXiv ID."""
    r = await World().verify(cite(A, arxiv_id="v1"), cache)
    assert r["input_check"]["status"] == "identifier_not_found"
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (True, "medium", True)


async def test_a_result_list_that_is_an_empty_object_is_a_failure(cache, monkeypatch):
    """databases/_reply.py#9. A failure stops the search without the year."""
    monkeypatch.setattr(World, "openalex", lambda self, path, q: httpx.Response(200, json={"results": {}}))
    r = await World().verify(cite(A, year=2005), cache)
    assert (r["verified"], r["databases_failed"]) == (False, ["openalex"])


async def test_junk_in_a_result_list_does_not_hide_the_record(cache, monkeypatch):
    """databases/_reply.py#11."""
    whole = World.openalex

    def with_junk(self, path, q):
        reply = whole(self, path, q).json()
        return httpx.Response(200, json={"results": ["junk", *reply["results"]]})
    monkeypatch.setattr(World, "openalex", with_junk)
    r = await PerDatabase({"openalex": [A]}).verify(cite(A), cache)
    assert (r["verified"], r["databases_confirmed"], r["databases_failed"]) == (True, ["openalex"], [])


async def test_the_journal_narrows_the_title_search(cache):
    """server.py#19."""
    r = await PerDatabase({"pubmed": [A]}).verify(cite(A, journal="Radiology"), cache)
    assert (r["verified"], r["match_quality"]) == (False, "none")


async def test_records_at_the_same_work_floor_are_merged(cache):
    """server.py#92. The two record titles have a similarity of exactly 0.90."""
    one = dict(A, title="Laparoscopic resection of rapid rectal cancer in")
    two = dict(A, title="Laparoscopic resection of posterior rectal cancer in")
    assert _title_similarity(one["title"], two["title"]) == 0.90
    r = await PerDatabase({"crossref": [one], "openalex": [two]}).verify({"doi": A["doi"], "title": one["title"]}, cache)
    assert r["canonical"]["openalex_id"] == A["oa"] and r["databases_confirmed"] == ["crossref", "openalex"]


async def test_the_best_record_is_kept_when_only_a_mark_is_left_of_its_title(cache):
    """server.py#100."""
    r = await World([dict(A, title="RETRACTED: ???")]).verify({"doi": A["doi"]}, cache)
    assert r["verified"] is True and r["canonical"]["doi"] == A["doi"]


async def test_no_arxiv_client_is_not_a_failed_database(cache):
    """server.py#146. Without a failure the search without the year is made."""
    r = await World().verify(cite(A, year=2005, arxiv_id=A["arxiv"]), cache, replace={"arxiv": None})
    assert r["databases_failed"] == [] and (r["verified"], r["requires_review"]) == (True, True)


async def test_a_pmid_already_on_a_record_costs_pubmed_no_second_request(cache):
    """server.py#190. Semantic Scholar answers for the unknown DOI with a record under another DOI
    that carries the supplied PMID."""
    held = dict(A, doi=NOT_THERE)
    w = PerDatabase({"semantic_scholar": [held], "pubmed": [A]}, s2_doi="10.1000/other")
    r = await w.verify({"doi": NOT_THERE, "pmid": A["pmid"]}, cache)
    assert (r["verified"], r["databases_confirmed"], r["canonical"]["doi"]) == (True, ["semantic_scholar"], "10.1000/other")
    assert not [p for p in w.asked("pubmed") if "efetch" in p]


async def test_the_search_after_an_unknown_doi_uses_the_year(cache):
    """server.py#207. Five earlier editions would fill the result list."""
    editions = [dict(A, doi=f"10.1000/e{y}", oa=f"W{y}", year=y) for y in (2001, 2003, 2005, 2007, 2009)]
    r = await PerDatabase({"openalex": [*editions, A]}).verify(cite(A, doi=NOT_THERE), cache)
    assert (r["verified"], r["canonical"]["doi"], r["canonical"]["year"]) == (True, A["doi"], 2018)


async def test_a_similar_title_without_a_year_is_reported(cache):
    """server.py#339 and #341. No title search report exists yet at that point."""
    similar = "Laparoscopic versus open resection for rectal cancer: five-year survival of the trial cohort"
    r = await World([A]).verify(cite(A, title=similar, year=None), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "low", True)
    assert r["input_check"]["title_search"]["record"]["doi"] == A["doi"]


@pytest.mark.parametrize("citations", [(cite(A),), {"title": A["title"]}, "text"])
async def test_bulk_takes_a_list_only(cache, citations):
    """server.py#379."""
    assert (await World().bulk(citations, cache))["error"] == "citations_must_be_non_empty_list"


@pytest.mark.parametrize("first,second", [("abc", "xyz"), (None, "0")])
async def test_unusable_pmids_do_not_share_a_cached_miss(cache, first, second):
    """scoring.py#12 (first case) and #13 (second case)."""
    await World([]).verify(cite(A, pmid=first), cache)
    r = await World([]).verify(cite(A, pmid=second), cache)
    assert r["canonical"]["pmid"] == second and "cache" not in messages(r)


async def test_blank_authors_are_no_authors(cache):
    """cache.py#3 and finding 10b."""
    held = dict(A, title="Hernia repair")
    await World([held]).verify({"title": "Hernia repair", "authors": [""]}, cache)
    for citation in ({"title": "Hernia repair"}, {"title": "Hernia repair", "authors": ["", " "], "journal": " "}):
        r = await World([held]).verify(citation, cache)
        assert (r["verified"], r["requires_review"]) == (True, True)


async def test_text_that_is_not_unicode_stays_with_its_citation(cache):
    """cache.py#5. Pins what happens today; accepting the citation would do no harm."""
    r = await World().bulk([cite(A, volume="\ud800"), cite(A)], cache)
    assert [x.get("error") for x in r["results"]] == ["verification_failed", None]
