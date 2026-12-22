"""v1.1.0 (CM-112C): the findings of the second independent check. Controls also pass on
the tree before this brief: they guard against faults its first commits had."""

from __future__ import annotations

import time

import pytest

from citation_mcp import input_check
from citation_mcp.scoring import title_numbers
from citation_mcp.title_rule import title_verdict
from citation_mcp.title_text import clean_title_text, split_mark, split_notice
from tests._world import A, World, cache, cite, messages, offline  # noqa: F401
from tests.test_v110_o_uncaught import PerDatabase

T = A["title"]
TWIN = dict(A, doi="10.1000/zzz", pmid="33333333", oa="W333", s2="s2zzz", arxiv=None)
NO_DOI = dict(A, pubmed_no_doi=True)


def both_ways(a, b, expected):
    assert title_verdict(a, b) == expected and title_verdict(b, a) == expected, (a, b)


# --- 1: numbers ----------------------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("Factor XI deficiency in patients undergoing major surgery", "Factor XII deficiency in patients undergoing major surgery"),
    ("Survival in stage IIIA lung cancer after surgery", "Survival in stage IIA lung cancer after surgery"),
    ("Twenty years of hernia repair in a single unit", "Thirty years of hernia repair in a single unit"),
    ("Second-line chemotherapy for advanced gastric cancer", "Third-line chemotherapy for advanced gastric cancer"),
    ("Aneurysms larger than 4.5 cm at first diagnosis", "Aneurysms larger than 5.4 cm at first diagnosis"),
    ("Radiotherapy in 5 versus 10 fractions for bone metastases", "Radiotherapy in 10 versus 5 fractions for bone metastases"),
    ("The sixth report of the national bowel audit", "The seventh report of the national bowel audit"),
    ("Collagen type V in the healing colon", "Collagen type X in the healing colon")])
def test_1_different_numbers_do_not_agree(a, b):
    both_ways(a, b, "review")


@pytest.mark.parametrize("title,numbers", [
    ("Part IV of XXXIX", ["4", "39"]), ("Twenty-five or 25", ["25", "25"]), ("Two hundred and 200", ["200", "200"]),
    ("One thousand cases", ["1000"]), ("A hundred cases", ["100"]), ("4·5 or 4.5", ["4.5", "4.5"]), ("0.05 and 007", [".05", "7"]),
    ("IV iron v oral iron via x ray", []), ("Grade V and factor X", ["5", "10"]), ("Fourteenth, 14th", ["14", "14"]),
    ("Twenty and forty", ["20", "40"]), ("A 2x2 trial, 2 × 2", ["2", "2", "2", "2"]), ("1 000 or 1,000", ["1000", "1000"]), ("0 or zero", ["0", "0"])])
def test_1_numbers_read(title, numbers):
    assert title_numbers(title) == numbers


# --- 2 to 4: one work per result, and whose identifier it is ----------------------------------------


async def test_2_an_identifiers_title_matches_must_agree_with_each_other(cache):
    held = {"pubmed": [NO_DOI], "crossref": [A], "openalex": [dict(TWIN, pmid=None)]}
    r = await PerDatabase(held).verify(cite(A, pmid=A["pmid"]), cache)
    assert r["verified"] is True and r["databases_confirmed"] == ["crossref", "pubmed"]
    assert "excluded_openalex" in messages(r) and not [d for d in r["discrepancies"] if d["field"] == "doi"]


async def test_2_a_title_match_must_agree_with_every_record_kept(cache, monkeypatch):
    from tests import _world
    item = _world.s2_item
    monkeypatch.setattr(_world, "s2_item", lambda p: {**item(p), "externalIds": {"PubMed": p["pmid"]}})
    r = await PerDatabase({"crossref": [A], "openalex": [A], "semantic_scholar": [TWIN]}).verify(cite(A), cache)
    assert r["databases_confirmed"] == ["crossref", "openalex"] and r["canonical"]["pmid"] == A["pmid"]


@pytest.mark.parametrize("supplied,other", [("original", "correction"), ("correction", "original")])
async def test_2_a_correction_is_not_merged_with_its_original(cache, supplied, other):
    works = {"original": A, "correction": dict(TWIN, title="Correction to: " + T, arxiv="2109.00009")}
    first, second = works[supplied], works[other]
    held = {db: [dict(first, arxiv=None)] for db in ("crossref", "pubmed", "openalex", "semantic_scholar")}
    r = await PerDatabase({**held, "arxiv": [second]}).verify(cite(A, doi=first["doi"], arxiv_id=second["arxiv"]), cache)
    assert r["requires_review"] is True
    assert (r["canonical"]["doi"], r["canonical"]["arxiv_id"]) in ((first["doi"], None), (None, second["arxiv"]))
    assert r["verified"] is (supplied == "original")


@pytest.mark.parametrize("kind", ["pmid", "arxiv"])
async def test_3_title_and_second_identifier_outweigh_the_doi_of_a_similar_title(cache, kind):
    later = dict(TWIN, title="Laparoscopic versus open resection for rectal cancer: five-year survival of the trial cohort", pmid=None)
    held = {"crossref": [later], "openalex": [later], "pubmed": [NO_DOI] if kind == "pmid" else [], "arxiv": [A]}
    second = {"pmid": A["pmid"]} if kind == "pmid" else {"arxiv_id": A["arxiv"]}
    r = await PerDatabase(held).verify(cite(A, doi=later["doi"], **second), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "conflict", True)
    assert r["canonical"]["title"] == T


@pytest.mark.parametrize("openalex_pmid,review", [(None, False), ("77777777", True)])
async def test_4_a_merged_semantic_scholar_record_does_not_decide_the_pmid(cache, openalex_pmid, review):
    held = {"crossref": [A], "openalex": [dict(A, pmid=openalex_pmid)], "pubmed": [NO_DOI], "semantic_scholar": [A]}
    r = await PerDatabase(held, s2_doi="10.48550/arxiv.2101.00001").verify(cite(A, doi=A["doi"], pmid=A["pmid"]), cache)
    assert (r["verified"], r["requires_review"]) == (True, review) and r["canonical"]["pmid"] == A["pmid"]


async def test_4_with_pubmed_down_the_pmid_was_not_checked(cache):
    held = {"crossref": [A], "openalex": [dict(A, pmid=None)], "semantic_scholar": [A]}
    r = await PerDatabase(held, mode={"pubmed": "500"}, s2_doi="10.48550/arxiv.2101.00001").verify(
        cite(A, doi=A["doi"], pmid=A["pmid"]), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "identifier_not_checked")


# --- 5 and 7: notices -------------------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("Laparoscopic v open resection for rectal cancer", "Laparoscopic versus open resection for rectal cancer"),
    ("A 2x2 factorial trial of aspirin and statins", "A 2 × 2 factorial trial of aspirin and statins"),
    ("Radiation and thyroid cancer: a linear dose response", "Radiation and thyroid cancer: a linear dose-response"),
    ("Radiation and thyroid cancer: a linear dose response", "Radiation and thyroid cancer: a linear dose–response"),
    ("Cone-beam imaging with scatter correction", "Cone-beam imaging with scatter-correction"),
    ("The response to neoadjuvant therapy in rectal cancer", "Response to neoadjuvant therapy in rectal cancer"),
    ("Survival of 1 000 patients after gastrectomy", "Survival of 1000 patients after gastrectomy")])
async def test_5_control_ordinary_titles_are_accepted(cache, a, b):
    both_ways(a, b, "agree")
    r = await World([dict(A, title=b)], mode={"pubmed": "empty"}).verify(cite(A, title=a), cache)
    assert (r["verified"], r["requires_review"]) == (True, False)


FORMS = ['Response by Smith et al to Letter Regarding Article, "{}"', 'Letter by Smith Regarding Article, "{}"', "Discussion of {}", "Discussion on: {}",
         "Correspondence on '{}'", "Invited discussion on: {}", "A response to {}", "Rebuttal to: {}", "Notice of correction: {}", "Erratum in: {}",
         "Withdrawal notice to: {}", "{}: reply from the authors", "{}: a reply", "{} Reply", "{}: a commentary", "{} [Letter]", "{}: Retraction",
         "{} [Retraction]", "{}: Retraction notice", "RETRACTED: Correction to: {}", "RETRACTED: Comment on {}", "Notice of Retraction and Replacement. {}",
         'Decision letter for "{}"', 'Peer review of "{}"', "Faculty Opinions recommendation of {}.", "Supplementary material for {}", "Data from: {}"]


@pytest.mark.parametrize("form", FORMS)
def test_7_more_notices(form):
    both_ways(T, form.format(T), "review")
    both_ways(form.format(T), form.format(T).rstrip(".") + ".", "agree")


@pytest.mark.parametrize("a,b", [("Response to: response to induction therapy in adults", "Response to induction therapy in adults"),
                                 ("Correction to: Reply to: " + T, "Correction to: " + T)])
def test_7_a_notice_about_a_title_that_uses_the_same_words(a, b):
    both_ways(a, b, "review")


async def test_7_the_doi_of_a_reply_to_a_letter(cache):
    held = dict(A, title=f'Response by Smith et al to Letter Regarding Article, "{T}"')
    r = await World([held]).verify(cite(A, doi=A["doi"]), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "review")
    assert (await World([held]).verify(cite(A), cache))["verified"] is False


# --- 6, 8, 9, 10 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("first,second", [("Colon healing: a slow response", "Colon healing a slow response"), ("Dose: response in adults", "Dose response in adults"),
                                          ("Aneurysms of 4.5 cm in adults", "Aneurysms of 4 5 cm in adults"), ("RETRACTED: " + T, "Retracted " + T)])
async def test_6_control_titles_read_differently_do_not_share_a_cached_result(cache, first, second):
    w = World([dict(A, title=second)])
    await w.verify(cite(A, title=first, doi=A["doi"]), cache)
    assert "cache" not in messages(await w.verify(cite(A, title=second, doi=A["doi"]), cache))


@pytest.mark.parametrize("a,b", [("αβδ subunits of the sodium channel in rats", "αβγ subunits of the sodium channel in rats"),
                                 ("PKC-θ signalling in cardiac myocytes of the rat", "PKCeta signalling in cardiac myocytes of the rat"),
                                 ("Role of interferon-α in chronic hepatitis treatment", "Role of interferon in chronic hepatitis treatment"),
                                 ("Binding of αα dimers in the rat colon", "Binding of αβ dimers in the rat colon")])
def test_8_greek_letters_in_runs_and_short_names(a, b):
    both_ways(a, b, "review")


@pytest.mark.parametrize("a,b", [("PKCη signalling in the rat heart", "PKCeta signalling in the rat heart"),
                                 ("αβγ subunits of the channel", "alpha beta gamma subunits of the channel"),
                                 ("Particles of 5 μm in the lung of adult rats", "Particles of 5 um in the lung of adult rats"),
                                 ("DeltaF508 and the lung", "ΔF508 and the lung")])
def test_8_control_the_same_letters_agree(a, b):
    both_ways(a, b, "agree")


@pytest.mark.parametrize("title", ["Trial of <" + " " * 20000 + "5 mm mesh", "Response by " + "a " * 10000, "(" * 20000 + "reply", "Letter by " + "x to " * 5000,
                                   "a:" * 10000 + "reply", "1 000 " * 4000, "<a b='" * 4000])
def test_9_no_title_takes_long(title):
    start = time.process_time()
    for f in (clean_title_text, split_mark, split_notice, title_numbers):
        f(title)
    assert time.process_time() - start < 1.0


@pytest.mark.parametrize("form,mark", [("RETRACTED ARTICLE {}", "RETRACTED ARTICLE"), ("{} - RETRACTED", "RETRACTED"), ("{}. RETRACTED ARTICLE", "RETRACTED ARTICLE")])
async def test_10a_a_bare_mark_in_capitals_is_named(cache, form, mark):
    r = await World([dict(A, title=form.format(T))]).verify(cite(A, doi=A["doi"]), cache)
    assert r["input_check"]["status"] == "agrees" and f'carries the mark "{mark}"' in messages(r)


@pytest.mark.parametrize("doi", ["10.1101/gr.123456.107", "10.1101/gad.1.2.3"])
def test_10d_cold_spring_harbor_journals_are_not_preprints(doi):
    assert input_check.is_preprint_doi(doi) is False


@pytest.mark.parametrize("doi", ["10.1101/2020.01.31.929042", "10.1101/123456", "10.1101/2020.01.31.929042v2", "10.48550/arxiv.2101.00001", "10.2139/ssrn.1"])
def test_10d_control_preprints(doi):
    assert input_check.is_preprint_doi(doi) is True


async def test_10f_a_pmid_is_not_called_unknown_when_a_lookup_failed(cache):
    r = await World([dict(A, pmid=None)], mode={"semantic_scholar": "500"}).verify(cite(A, doi=A["doi"], pmid="99999999"), cache)
    assert (r["input_check"]["status"], r["requires_review"]) == ("identifier_not_checked", True)
