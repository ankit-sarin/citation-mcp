"""v1.1.0 (CM-112C): changes to the finished code that no earlier test caught. Names with "control"
pin behaviour; the numbers belong to the mutation run made at 5298f89."""

from __future__ import annotations

import pytest

from citation_mcp import input_check, scoring
from citation_mcp.cache import make_cache_key
from citation_mcp.title_rule import title_verdict
from citation_mcp.title_text import notice_beside
from tests import _world
from tests._world import A, B, World, cache, cite, messages, offline  # noqa: F401
from tests.test_v110_o_uncaught import PerDatabase

T = A["title"]


@pytest.mark.parametrize("a,b,verdict", [
    ("Chains α and β and α of the receptor complex in human heart muscle", "Chains χ and β and α of the receptor complex in human heart muscle", "review"),
    ("Activated factor Xa inhibitors for venous thrombosis in adults", "Activated factor 10a inhibitors for venous thrombosis in adults", "agree"),
    ("Dose of 0,5 mg dexamethasone in cushing syndrome screening", "Dose of 0.5 mg dexamethasone in cushing syndrome screening", "agree"),
    ("αβ T cells in the gut", "αβ T cells in the β gut", "agree"),
    ("α5β1 integrin in bone metastasis of breast cancer", "alpha5beta1 integrin in bone metastasis of breast cancer", "agree"),
    ("Interleukin-1β in sepsis of adults", "Interleukin-1β β sepsis of adults", "agree")])
def test_control_title_verdicts(a, b, verdict):
    assert title_verdict(a, b) == title_verdict(b, a) == verdict


@pytest.mark.parametrize("title,numbers", [
    ("Second opinions in surgery", ["2"]), ("First and second trimester screening", ["1", "2"]), ("The twenty-second meeting", ["22"]),
    ("A dose of 0.5 hundred units", [".5", "100"]), ("Stage III v IV disease", ["3"]), ("Thoughts via email", [])])
def test_control_numbers_read(title, numbers):
    assert scoring.title_numbers(title) == numbers


@pytest.mark.parametrize("a,b,differ", [
    ("Matrix 1 x", "Matrix x", False), ("Region x iv", "Region x", True), ("Rate of 4.5 second", "Rate of second", False),
    ("Part α second α", "Part χ second α", True)])
def test_control_numbers_that_differ(a, b, differ):
    assert scoring.title_numbers_differ(a, b) is differ


def test_control_a_greek_letter_at_the_end_of_a_title():
    assert scoring.one_more_number("Protein kinase C η", "Protein kinase C") is True


def test_control_a_title_without_letters_or_digits_is_no_notation():
    assert scoring.same_but_for_notation("!!", "??") is False


@pytest.mark.parametrize("word,title,known", [
    ("10", "Ten years of surgery", True), ("ten", "10 years of surgery", True), ("ten", "Years of surgery", False), ("her2", "HER2 in 2 trials", False),
    ("iv", "Intravenous iron", True), ("iv", "Oral iron", False), ("iv", "Stage 4 cancer", True), ("3", "Intravenous iron", False), ("oral", "Oral iron", False)])
def test_control_a_number_both_titles_have(word, title, known):
    assert scoring.is_known_number(word, title) is known


@pytest.mark.parametrize("a,b,different", [
    ("Stem cell", "Stem cells: a review", False), ("HIV in rats", "HBV in rats", True), ("Surgery in rural areas", "Surgery for rural areas", False),
    ("αIIbβ3 integrin", "alphaIIbbeta3 integrin", False), ("Healthcare reform", "Health care reform: a plan", False), ("Iron in men", "Copper in men", True)])
def test_control_words_that_differ(a, b, different):
    assert input_check._different_words(a, b) is input_check._different_words(b, a) is different


def test_control_titles_that_agree_are_not_clearly_two_works():
    assert input_check.clearly_two_works({"title": "Prenatal screening"}, [{"title": "Perinatal screening"}]) is False


def test_control_one_kind_of_notice():
    assert notice_beside(f"Retraction: {T}", f"Withdrawal: {T}") is None
    assert notice_beside(f'Peer review of "{T}"', f'Decision letter for "{T}"') is None
    typed = {"title": f"Correction to: {T}", "notice": "correction"}
    assert input_check.only_one_is_a_notice(typed, {"title": f"Addendum to: {T}"}) is False
    assert input_check.is_notice_for(typed["title"], [typed]) is None
    assert input_check.is_notice_for(f"Comment on: {T}", [{"title": f"Editorial: {T}"}]) == "editorial"
    assert input_check.is_notice_for(T, [{"title": None}]) is None


def test_control_either_record_may_be_the_notice():
    a, b = {"title": T}, {"title": f"Reply to: {T}"}
    assert input_check.only_one_is_a_notice(a, b) is input_check.only_one_is_a_notice(b, a) is True


def test_control_no_authors_have_one_cache_key():
    assert make_cache_key({"title": T, "authors": None}) == make_cache_key({"title": T})


async def test_control_blank_authors_give_no_warning(cache):
    r = await World().verify(cite(A, authors=[None, " "]), cache)
    assert r["verified"] is True and "authors" not in messages(r)


async def test_control_a_notice_with_another_title_stays_a_conflict(cache):
    """server.py#115."""
    r = await World([dict(A, title=f"Reply to: {T}")]).verify(cite(B, doi=A["doi"]), cache)
    assert (r["verified"], r["match_quality"]) == (False, "conflict")


async def test_a_typed_notice_is_not_merged_with_its_original(cache, monkeypatch):
    """server.py#123. OpenAlex types the record as an erratum; Semantic Scholar answers with the original."""
    item = _world.openalex_item
    monkeypatch.setattr(_world, "openalex_item", lambda p: {**item(p), "type": "erratum"})
    held = {"openalex": [A], "semantic_scholar": [dict(A, pmid=None, arxiv="2107.00007")]}
    r = await PerDatabase(held, s2_doi="10.1000/original").verify(cite(A, doi=A["doi"]), cache)
    assert (r["databases_confirmed"], r["canonical"]["arxiv_id"], r["requires_review"]) == (["openalex"], None, True)


OTHER = "Pembrolizumab for oesophageal cancer in older adults"


@pytest.mark.parametrize("kind,mode,openalex_pmid", [
    ("arxiv_id", {"arxiv": "500"}, None),  # server.py#223, 227, 228: another database settles an arXiv ID
    ("pmid", {"pubmed": "500"}, "33333333"),  # server.py#244: the record holds another PMID
    ("pmid", {}, None)])  # server.py#243, 245: PubMed answered and does not hold it
async def test_control_a_second_identifier_that_semantic_scholar_gives_to_another_work(cache, kind, mode, openalex_pmid):
    two = dict(B, doi=A["doi"], title=OTHER)  # answered for the DOI of A, under its own DOI
    held = {"crossref": [A], "openalex": [dict(A, pmid=openalex_pmid)], "semantic_scholar": [two]}
    w = PerDatabase(held, s2_doi=B["doi"], mode=mode)
    r = await w.verify(cite(A, doi=A["doi"], **{kind: B["pmid" if kind == "pmid" else "arxiv"]}), cache)
    assert (r["verified"], r["match_quality"]) == (False, "conflict")


async def test_control_a_pmid_only_semantic_scholar_knows_is_not_checked_without_pubmed(cache):
    held = {"crossref": [A], "openalex": [dict(A, pmid=None)], "semantic_scholar": [dict(B, doi=A["doi"], title=OTHER)]}
    r = await PerDatabase(held, s2_doi=B["doi"], mode={"pubmed": "500"}).verify(cite(A, doi=A["doi"], pmid=B["pmid"]), cache)
    assert (r["input_check"]["status"], r["requires_review"]) == ("identifier_not_checked", True)


def test_control_small_print_of_notation():
    assert scoring.normalize_title("αβγδ T cells") == scoring.normalize_title("alpha beta gamma delta T cells")
    assert scoring.one_more_number("η levels in pkc", "Levels in pkceta") is True
    assert input_check.is_notice_for(f"Correction to: {T}", [{"title": f"Reply to: {T}", "notice": "correction"}]) is None


S = "Iron therapy in older adults"


@pytest.mark.parametrize("first,second,title,typed", [
    (f"{S}: a randomised trial", f"{S}: a survey", S, None),  # server.py#133: agrees with both
    ("Surgery for rectal cancer", "Surgery for gastric cancer", "Surgery for colon cancer", None),  # server.py#134: agrees with neither
    ("Surgery for rectal cancer", "Surgery for colon cancer", "Surgery for colon cancer", "correction")])  # server.py#135: a notice
async def test_control_a_title_that_does_not_single_out_the_second_record(cache, monkeypatch, first, second, title, typed):
    if typed:
        item = _world.pubmed_item
        monkeypatch.setattr(_world, "pubmed_item", lambda p: item(p).replace(
            "</Article>", "<PublicationTypeList><PublicationType>Published Erratum</PublicationType></PublicationTypeList></Article>"))
    held = {"crossref": [dict(A, title=first, pmid=None)], "pubmed": [dict(A, title=second, pubmed_no_doi=True)]}
    r = await PerDatabase(held).verify(cite(A, title=title, doi=A["doi"], pmid=A["pmid"]), cache)
    assert (r["verified"], r["requires_review"], r["databases_confirmed"]) == (True, True, ["crossref"])


async def test_control_the_pmid_of_a_reply_does_not_enter_the_record_of_the_original(cache):
    """server.py#137. Semantic Scholar knows the DOI under another one and gives it the PMID of the reply."""
    held = {"crossref": [A], "pubmed": [dict(A, title=f"Reply to: {T}", pubmed_no_doi=True)], "semantic_scholar": [A]}
    r = await PerDatabase(held, s2_doi="10.1000/alias").verify(cite(A, doi=A["doi"], pmid=A["pmid"]), cache)
    assert (r["databases_confirmed"], r["canonical"]["pmid"], r["requires_review"]) == (["crossref"], None, True)
