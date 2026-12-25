"""v1.1.0 (CM-112B Part 3): branches the mutation check found without a test."""

from __future__ import annotations

import httpx
import pytest

from citeidentity import input_check, server
from citeidentity.input_check import contradicts, differences, journals_agree, nothing_to_compare, same_work, surnames_agree
from tests._world import A, ALL_DBS, B, World, cache, cite, messages, offline  # noqa: F401

UNKNOWN = "10.1000/zzz"


def count(world, db, part=""):
    return sum(1 for name, path in world.log if name == db and part in path)


# --- comparisons ----------------------------------------------------------------------------


def test_contradicts_needs_two_titles():
    assert contradicts({"title": "Part 1"}, [{"title": "Part 2"}]) is True
    for record, records in [({"title": "Part 1"}, [{}]), ({}, [{"title": "Part 2"}]), ({"title": "Part 1"}, []), ({}, [])]:
        assert contradicts(record, records) is False


@pytest.mark.parametrize("records,other,expected", [
    ([{"doi": "10.1/a", "title": "One subject entirely"}], {"doi": "10.1/A", "title": "Unrelated words here"}, "agree"),
    ([{"doi": "10.1/a", "title": "One subject entirely"}], {"doi": "10.1/b", "title": "One subject entirely"}, "conflict"),
    ([{"pmid": "5", "title": "One subject entirely"}], {"title": "One subject entirely"}, "conflict"),
    ([{"title": "One subject entirely"}], {"doi": "10.1/b", "title": "One subject entirely"}, "agree"),
    ([{"doi": "10.1/a", "title": "One subject entirely"}], {"title": "One subject entirely"}, "agree"),
    ([{"doi": "10.1/a"}], {"title": "One subject entirely"}, "review")])
def test_same_work(records, other, expected):
    assert same_work(records, other, "pmid") == expected


@pytest.mark.parametrize("a,b,expected", [
    ("van der berg", "berg", True), ("vanderberg", "van der berg", True), ("garcia lopez", "garcia", True), ("smith", "smith", True),
    ("smith", "smyth", False), ("garcia lopez", "garcia perez", False), ("", "smith", False), ("", "", False)])
def test_surnames(a, b, expected):
    assert surnames_agree(a, b) is expected and surnames_agree(b, a) is expected


@pytest.mark.parametrize("a,b,expected", [
    ("Br J Surg", "British Journal of Surgery", True), ("nn surg", "Annals of Surgery", False),
    ("Radiology", "Annals of Surgery", False), ("!!!", "Annals of Surgery", True)])
def test_journals(a, b, expected):
    assert journals_agree(a, b) is expected and journals_agree(b, a) is expected


def test_differences_need_both_sides():
    assert differences({"authors": ["Smith J", "Jones A"]}, [{"authors": None}]) == {}
    assert differences({"authors": ["Smith J"]}, [{"authors": [{"family": "Smith"}, {"family": "Lee"}]}]) == {}


def test_nothing_to_compare():
    assert nothing_to_compare({"doi": "10.1/a"}) is True
    for more in ({"pmid": "5"}, {"title": "T"}, {"authors": ["Smith J"]}, {"journal": "J"}, {"year": 2018}):
        assert nothing_to_compare({"doi": "10.1/a", **more}) is False


# --- input ------------------------------------------------------------------------------------


async def test_empty_fields_are_absent_not_unusable(cache):
    r = await World().verify({**cite(A, year=None, journal=None), "doi": "", "pmid": None, "arxiv_id": "", "year": "", "journal": "",
                              "volume": None}, cache)
    assert r["verified"] is True and "could not be read" not in messages(r) and r["input_check"]["identifier"] is None
    assert "could not be read" not in messages(await World().verify({"title": A["title"], "authors": []}, cache))


@pytest.mark.parametrize("field,value", [("doi", "https://doi.org/"), ("arxiv_id", "arXiv:")])
async def test_an_identifier_without_a_value_gives_a_warning(cache, field, value):
    r = await World().verify(cite(A, **{field: value}), cache)
    assert r["verified"] is True and "could not be read" in messages(r) and r["input_check"]["identifier"] is None


async def test_author_forms(cache):
    for authors in ("Smith, John", {"family": "Smith", "given": "John"}, [{"family": "Smith", "given": None}]):
        r = await World().verify(cite(A, authors=authors), cache, force_refresh=True)
        assert r["verified"] is True and r["warnings"] == [] and r["input_check"]["differences"] == {}
    r = await World().verify(cite(A, authors=["Smith, John", 3]), cache)
    assert r["verified"] is True and "could not be read" in messages(r)


async def test_nothing_to_search_for_is_an_error(cache):
    w = World()
    assert (await w.verify({"year": 2018}, cache))["error"] == "at_least_one_of_doi_pmid_title_required" and w.log == []


async def test_a_cached_result_keeps_its_warnings(cache):
    citation = cite(A, pmid="abc")
    first = await World().verify(citation, cache)
    second = await World().verify(citation, cache)
    assert first["warnings"] and second["warnings"] == first["warnings"] + [{"source": "cache"}]


async def test_the_short_input_warning_is_only_for_short_input(cache):
    capped = "capped_at_medium_insufficient_input_fields"
    assert capped in messages(await World().verify({"title": A["title"]}, cache))
    assert capped not in messages(await World().verify(cite(A, title=A["title"].replace("randomised trial", "study")), cache))


# --- title matching ---------------------------------------------------------------------------


def test_match_titles_keeps_the_older_guards():
    record = {"title": A["title"], "year": 2018, "authors": [{"family": "Smith", "given": "J"}]}
    m = server._match_titles({"title": A["title"], "year": 2010}, {"crossref": [record]})
    assert m.accepted == {} and m.possible == [] and len(m.rejected) == 1
    m = server._match_titles({"title": B["title"]}, {"crossref": [record]})
    assert m.accepted == {} and m.possible == [] and len(m.rejected) == 1


def test_merge_leaves_out_another_part():
    score = {"match_quality": "high", "confidence": 1.0}
    warnings = []
    r = server._merged({"crossref": (score, {"source": "crossref", "title": "Anatomy of the pelvic floor: part I"}),
                        "openalex": (score, {"source": "openalex", "title": "Anatomy of the pelvic floor: part II"})}, "crossref", warnings)
    assert r["databases_confirmed"] == ["crossref"] and len(warnings) == 1


async def test_a_plain_miss(cache):
    w = World()
    r = await w.verify({"title": "Laparoscopic telescopes and bakeries of the moon"}, cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "none", False)
    assert r["score_breakdown"]["rejected_by"] and count(w, "crossref") == 1


async def test_a_record_without_a_year_matters_only_when_a_year_was_supplied(cache):
    r = await World([dict(A, year=None)]).verify(cite(A, year=None), cache)
    assert r["verified"] is True and r["requires_review"] is False


async def test_found_without_the_year_when_the_record_has_none(cache, monkeypatch):
    original = World._near
    monkeypatch.setattr(World, "_near", lambda self, t, lo=None, hi=None: [] if lo else original(self, t))
    r = await World([dict(A, year=None)]).verify(cite(A), cache)
    assert r["verified"] is True and r["requires_review"] is True and r["input_check"]["status"] == "review"
    assert "no year" in messages(r)


async def test_the_year_message_needs_a_title_and_a_year(cache):
    down = {"semantic_scholar": "429"}
    for citation in ({"title": B["title"] + " of telescopes in the bakeries"}, {"doi": UNKNOWN, "year": 2018}):
        r = await World([A], mode=down).verify(citation, cache)
        assert r["verified"] is False and "without the year" not in messages(r)


async def test_unknown_doi_with_a_year_and_no_title(cache):
    r = await World().verify({"doi": UNKNOWN, "year": 2018}, cache)
    assert r["verified"] is False and r["input_check"]["title_search"] is None


# --- which requests are made ------------------------------------------------------------------


async def test_arxiv_is_asked_only_for_an_arxiv_id(cache):
    w = World()
    await w.verify(cite(A), cache)
    assert count(w, "arxiv") == 0
    r = await World([dict(A, arxiv=None)]).verify(cite(A, arxiv_id=A["arxiv"]), cache, replace={"arxiv": None})
    assert r["verified"] is True and r["input_check"]["identifier"]["not_checked"] == ["arxiv_id"]


async def test_an_unknown_pmid_is_looked_up_once(cache):
    w = World()
    await w.verify({"pmid": "99999999"}, cache)
    assert count(w, "pubmed", "efetch") == 1


async def test_an_unknown_arxiv_id_beside_a_doi_costs_pubmed_nothing(cache):
    w = World([dict(A, arxiv=None)])
    r = await w.verify({"doi": A["doi"], "arxiv_id": "2101.99999"}, cache)
    assert r["input_check"]["identifier"]["not_found"] == ["arxiv_id"] and count(w, "pubmed") == 2


async def test_no_pubmed_client(cache):
    r = await World().verify(cite(A, doi=UNKNOWN, pmid=A["pmid"]), cache, replace={"pubmed": None})
    assert r["input_check"]["identifier"]["not_checked"] == ["pmid"] and r["databases_failed"] == []


async def test_no_database_that_knows_pmids(cache):
    r = await World().verify({"pmid": A["pmid"]}, cache, replace={"pubmed": None, "semantic_scholar": None})
    assert r["input_check"]["status"] == "identifier_not_checked"


async def test_the_search_after_a_conflict_uses_the_year_and_does_not_repeat_itself(cache):
    r = await World().verify(cite(A, doi=B["doi"], year=2010), cache)
    assert r["match_quality"] == "conflict" and r["input_check"]["title_search"]["record"] is None
    w = World()
    r = await w.verify(cite(A, pmid=B["pmid"]), cache)
    assert r["input_check"]["title_search"]["record"]["doi"] == A["doi"] and count(w, "crossref") == 1
    assert r["databases_queried"] == sorted(ALL_DBS)


async def test_a_failed_database_is_not_asked_again(cache):
    once, twice = World(mode={"openalex": "500"}), World(mode={"openalex": "500"})
    await once.verify({"doi": B["doi"]}, cache)
    r = await twice.verify(cite(A, doi=B["doi"]), cache)
    assert r["match_quality"] == "conflict" and count(once, "openalex") == count(twice, "openalex")


async def test_arxiv_rate_limit_is_not_checked(cache):
    r = await World([dict(A, arxiv=None)], mode={"arxiv": "429"}).verify(cite(A, doi=A["doi"], arxiv_id=A["arxiv"]), cache)
    assert r["verified"] is True and r["input_check"]["status"] == "identifier_not_checked" and r["databases_failed"] == []


async def test_no_title_search_while_an_identifier_is_unchecked(cache):
    w = World(mode={"arxiv": "500"})
    r = await w.verify(cite(A, doi=UNKNOWN, arxiv_id="2101.99999"), cache)
    assert r["verified"] is False and r["input_check"]["identifier"]["not_found"] == ["doi"]
    assert r["input_check"]["identifier"]["not_checked"] == ["arxiv_id"]
    assert [path for db, path in w.log if db == "crossref"] == ["/works/" + UNKNOWN]


async def test_a_record_that_answered_for_an_unchecked_doi_is_reported(cache):
    r = await World(mode={"semantic_scholar": "429"}, esearch_doi_pmid=A["pmid"]).verify(cite(A, doi=UNKNOWN), cache)
    assert (r["verified"], r["match_quality"]) == (False, "low")
    assert r["input_check"]["title_search"]["record"]["pmid"] == A["pmid"]


# --- second identifiers -----------------------------------------------------------------------


async def test_the_clash_with_a_record_is_the_one_reported(cache):
    r = await World().verify({"doi": A["doi"], "pmid": "99999999", "arxiv_id": B["arxiv"], "title": B["title"]}, cache)
    assert r["match_quality"] == "conflict" and r["canonical"]["title"] == B["title"]
    assert "belong to different records" in messages(r)


async def test_unknown_pmid_and_false_title(cache):
    r = await World().verify(cite(A, doi=A["doi"], pmid="99999999", title="Telescopes and bakeries of the moon"), cache)
    assert r["match_quality"] == "conflict" and r["canonical"]["doi"] == A["doi"]


async def test_a_second_identifier_that_agrees_in_part_needs_review(cache):
    near = dict(A, doi="10.1000/near", pmid="77777777", oa="W7", s2="s7", pubmed_no_doi=True,
                title="Laparoscopic versus open surgery for colon cancer: a cohort trial")
    assert input_check.best_title(near["title"], [A["title"]])[0] == "review"
    r = await World([dict(A, pmid=None), near]).verify(cite(A, doi=A["doi"], pmid="77777777"), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "review")


async def test_an_arxiv_doi_settles_the_arxiv_id_without_arxiv(cache):
    paper = dict(A, doi="10.48550/arxiv.2101.00001", arxiv=None)
    r = await World([paper], mode={"arxiv": "500"}).verify(cite(A, doi=paper["doi"], arxiv_id="2101.00001"), cache)
    assert r["verified"] is True and r["input_check"]["status"] == "agrees"


# --- bulk --------------------------------------------------------------------------------------


async def test_bulk_limits_and_counts(cache):
    assert (await World().bulk(None, cache))["error"] == (await World().bulk([], cache))["error"] == "citations_must_be_non_empty_list"
    assert "results" in await World().bulk([{}] * 200, cache)
    assert (await World().bulk([{}] * 201, cache))["error"] == "too_many_citations"
    assert (await World().bulk([cite(A), cite(B, pmid="abc")], cache))["summary"]["with_warnings"] == 1


# --- resolveIdentifier ----------------------------------------------------------------------------


async def bare(world, identifier, kind, cache, **clients):
    c = {**world.clients(), **clients}
    return await server.resolve_identifier(identifier, kind, None, cache, c.pop("crossref"), **c)


async def test_resolve_input_errors(cache):
    assert (await World().resolve(5, "doi", cache))["error"] == "identifier_required"
    c = World().clients()
    assert (await server.resolve_identifier("10.1/a", "doi", ["isbn"], cache, c.pop("crossref"), **c))["error"] == "invalid_to_type"


async def test_resolve_echo_and_forms(cache):
    assert (await World().resolve("DOI 10.1000/AAA", "doi", cache))["resolved"]["doi"] == A["doi"]
    w = World()
    r = await w.resolve("abc", "pmid", cache)
    assert r["resolved"]["pmid"] == "abc" and r["identifier_status"] == "not_checked" and w.log == []
    w = World()
    r = await w.resolve(A["pmid"], "semantic_scholar", cache)
    assert r["identifier_status"] == "not_found" and [db for db, _ in w.log] == ["semantic_scholar"]


async def test_resolve_cached_warnings_are_kept(cache):
    first = await World(s2_doi=B["doi"]).resolve(A["doi"], "doi", cache)
    second = await World().resolve(A["doi"], "doi", cache)
    assert first["warnings"] and second["warnings"] == first["warnings"] + [{"source": "cache"}]


async def test_resolve_without_a_client(cache):
    assert (await bare(World(), A["arxiv"], "arxiv", cache, arxiv=None))["identifier_status"] == "not_checked"
    assert (await bare(World(), A["s2"], "semantic_scholar", cache, semantic_scholar=None))["identifier_status"] == "not_checked"
    r = await bare(World(), A["oa"], "openalex", cache, pubmed=None, semantic_scholar=None)
    assert r["identifier_status"] == "found" and r["resolved"]["semantic_scholar"] is None and r["warnings"] == []
    r = await bare(World(), A["s2"], "semantic_scholar", cache, openalex=None)
    assert r["identifier_status"] == "found" and r["warnings"] == []


async def test_resolve_follow_up_asks_only_for_what_is_missing(cache):
    w = World()
    r = await w.resolve(A["oa"], "openalex", cache)
    assert r["resolved"]["semantic_scholar"] == A["s2"] and [db for db, _ in w.log] == ["openalex", "semantic_scholar"]
    w = World()
    r = await w.resolve(A["pmid"], "pmid", cache)
    assert r["resolved"]["openalex"] == A["oa"] and sorted(db for db, _ in w.log) == ["openalex", "pubmed", "semantic_scholar"]
    w = World(mode={"openalex": "empty"})
    w.openalex = lambda path, q: httpx.Response(404)
    w.mode = {}
    await w.resolve(A["doi"], "doi", cache)
    assert count(w, "openalex") == 1
    w = World([dict(A, pubmed_no_doi=True)])
    r = await bare(w, A["pmid"], "pmid", cache, semantic_scholar=None)
    assert r["identifier_status"] in ("found",) and count(w, "openalex") == 0


async def test_resolve_missing_pmid_is_filled_by_doi(cache):
    r = await World().resolve(A["s2"], "semantic_scholar", cache)
    assert r["resolved"]["pmid"] == A["pmid"]
    w = World()
    w.semantic_scholar = lambda path, q: httpx.Response(200, json={"paperId": "s2aaa", "title": A["title"], "externalIds": {"DOI": A["doi"]}})
    assert (await w.resolve("s2aaa", "semantic_scholar", cache, force_refresh=True))["resolved"]["pmid"] == A["pmid"]


async def test_resolve_uses_a_merged_openalex_record(cache):
    w = World()
    original = w._get
    w._get = lambda key, value: original(key, "W111" if value == "W999" else value)
    r = await w.resolve("W999", "openalex", cache)
    assert r["identifier_status"] == "found" and r["resolved"]["openalex"] == "W111"


async def test_resolve_keeps_a_doi_nobody_doubts(cache, monkeypatch):
    r = await World([dict(A, pubmed_no_doi=True)]).resolve(A["pmid"], "pmid", cache)
    assert r["resolved"]["doi"] == A["doi"]
    wrong = World([dict(A, pmid=B["pmid"])])
    w = World()
    w.openalex = wrong.openalex
    r = await w.resolve(A["pmid"], "pmid", cache, force_refresh=True)
    assert r["resolved"]["doi"] == A["doi"] and r["resolved"]["openalex"] is None and "was not used" in messages(r)
    assert "belongs to another record" not in messages(r)


async def test_resolve_keeps_a_doi_only_semantic_scholar_gives(cache):
    w = World([dict(A, pubmed_no_doi=True)])
    w.openalex = lambda path, q: httpx.Response(404)
    r = await w.resolve(A["pmid"], "pmid", cache)
    assert r["resolved"]["doi"] == A["doi"] and r["warnings"] == []


async def test_resolve_without_pubmed_leaves_the_pmid_open(cache):
    r = await bare(World([dict(A, pmid=None)]), A["s2"], "semantic_scholar", cache, pubmed=None)
    assert r["identifier_status"] == "found" and r["resolved"]["pmid"] is None and r["databases_failed"] == []


async def test_the_first_clash_with_a_record_is_kept(cache):
    r = await World().verify({"doi": A["doi"], "pmid": B["pmid"], "arxiv_id": "2101.99999"}, cache)
    assert "belong to different records" in messages(r) and len(r["input_check"]["identifier"]["other_identifiers"]) == 2


async def test_a_plain_match_reports_no_title_search(cache):
    r = await World().verify(cite(A), cache)
    assert r["input_check"]["status"] == "agrees" and r["input_check"]["title_search"] is None


async def test_found_without_the_year_but_only_one_year_off(cache, monkeypatch):
    original = World._near
    monkeypatch.setattr(World, "_near", lambda self, t, lo=None, hi=None: [] if lo else original(self, t))
    r = await World(mode={"pubmed": "empty"}).verify(cite(A, year=2019), cache)
    assert r["verified"] is True and r["input_check"]["status"] == "review" and r["input_check"]["differences"] == {}
