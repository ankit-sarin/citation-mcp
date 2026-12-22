"""v1.1.0 (CM-112C Part 1): rulings R1 to R4. Tests named control pass before the change too."""

from __future__ import annotations

import pytest

from citation_mcp.cache import make_cache_key
from citation_mcp.title_rule import title_verdict
from tests import _world
from tests._world import A, ALL_DBS, B, World, cache, cite, messages, offline  # noqa: F401

X = "Rational reformulation of long-acting lanreotide preparations"


def both_ways(a, b, expected):
    assert title_verdict(a, b) == expected and title_verdict(b, a) == expected


# --- R1: containment and numbers --------------------------------------------------------------


@pytest.mark.parametrize("short,long,expected", [
    ("Colorectal cancer surgery outcomes",
     "Outcomes of emergency surgery after stenting for obstructing colorectal cancer in elderly patients", "review"),
    ("Surgery for cancer", "Breast cancer screening before surgery for benign disease", "review"),
    ("Cancer in elderly patients", "Outcomes of surgery for obstructing cancer in most elderly patients today", "review")])
def test_r1_scattered_words_do_not_agree(short, long, expected):
    both_ways(short, long, expected)


@pytest.mark.parametrize("short,long", [
    ("Emergency surgery after stenting", "Outcomes of emergency surgery after stenting for colorectal cancer"),
    ("Outcomes of emergency surgery", "Outcomes of emergency surgery after stenting for colorectal cancer"),
    ("Stenting for colorectal cancer", "Outcomes of emergency surgery after stenting for colorectal cancer")])
def test_r1_control_consecutive_words_agree(short, long):
    both_ways(short, long, "agree")


@pytest.mark.parametrize("a,b", [
    ("Colorectal cancer statistics, 2020", "Colorectal cancer statistics, 2021"),
    ("Surgical anatomy of the pelvic floor: part I", "Surgical anatomy of the pelvic floor: part II"),
    ("Outcomes two years after sleeve gastrectomy in adults", "Outcomes five years after sleeve gastrectomy in adults"),
    ("Outcomes 2 years after sleeve gastrectomy in adults", "Outcomes years after sleeve gastrectomy in adults"),
])
def test_r1_titles_that_differ_in_a_number_go_to_review(a, b):
    both_ways(a, b, "review")


@pytest.mark.parametrize("a,b", [
    ("Type 2 diabetes after surgery in adults", "Type II diabetes after surgery in adults"),
    ("Outcomes 5 years after sleeve gastrectomy", "Outcomes five years after sleeve gastrectomy"),
    ("Guideline update 2020 for care", "Guideline update 2020 for care, version of 2021 revised")])  # shortened title
def test_r1_control_the_same_number_written_differently_agrees(a, b):
    both_ways(a, b, "agree")


async def test_r1_another_edition_is_reported_not_adopted(cache):
    held = dict(A, title="Colorectal cancer statistics, 2016", year=2016)
    r = await World([held]).verify(cite(held, title="Colorectal cancer statistics, 2020", year=2020), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "low", True)
    assert r["input_check"]["title_search"]["record"]["title"] == held["title"] and r["canonical"]["doi"] is None


async def test_r1_the_doi_of_another_edition_needs_review(cache):
    held = dict(A, title="Colorectal cancer statistics, 2016", year=2016)
    r = await World([held]).verify({"doi": A["doi"], "title": "Colorectal cancer statistics, 2020"}, cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "review")


# --- R4: notation ---------------------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("TNF-alpha and IL-1beta signaling", "TNF-α and IL-1β signalling"),
    ("TNFα and TGFβ1 in repair", "TNF-alpha and TGF-beta1 in repair"),
    ("Role of NF-κB in tumour growth", "Role of NF-kappaB in tumour growth"),
    ("αβ T cells in the gut", "Alphabeta T cells in the gut"),
    ("ΔF508 and the lung", "DeltaF508 and the lung"),
    ("CO2 on H2O uptake", "CO<sub>2</sub> on H<sub>2</sub>O uptake"),
    ("CO2 on H2O uptake", "CO(2) on H(2)O uptake"),
    ("Ca2+ in the cell", "Ca<sup>2+</sup> in the cell"), ("Dose of 10<sup>6</sup> cells", "Dose of 10⁶ cells"),
    ("A &lt;i&gt;Drosophila&lt;/i&gt; model", "A Drosophila model"),
    ("A &amp;lt;b&amp;gt;bold&amp;lt;/b&amp;gt; claim", "A bold claim")])
def test_r4_notation_does_not_matter(a, b):
    both_ways(a, b, "agree")


@pytest.mark.parametrize("a,b", [
    ("Survey of 1,250 surgeons in Europe", "Survey of 1250 surgeons in Europe"),
    ("BRCA1 and TP53 mutations", "<i>BRCA1</i> and <i>TP53</i> mutations"),
    ("CO2 on H2O uptake", "CO₂ on H₂O uptake"),
    ("Dose of 10(6) cells", "Dose of 10^6 cells"),
    ("Head &amp; neck repair", "Head & neck repair"),
    ("MRI/US fusion biopsy", "<scp>MRI</scp>\n / \n<scp>US</scp>\n fusion biopsy"),
    
    ("Role of α in flow", '<mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML"><mml:mi>Role of α</mml:mi></mml:math> in flow')])
def test_r4_control_notation_that_already_agreed(a, b):
    both_ways(a, b, "agree")


@pytest.mark.parametrize("a,b", [
    ("Peginterferon-α for chronic viral hepatitis in young adults", "Peginterferon-γ for chronic viral hepatitis in young adults"),
    ("Interferon-alpha for hepatitis in young adults", "Interferon-γ for hepatitis in young adults"),
    ("PPARα agonists after bariatric surgery in adults", "PPARδ agonists after bariatric surgery in adults"),
    ("Effect of 10<sup>6</sup> cells on wound repair", "Effect of 10<sup>7</sup> cells on wound repair")])
def test_r4_a_different_letter_or_power_does_not_agree(a, b):
    assert title_verdict(a, b) != "agree" and title_verdict(b, a) != "agree"


@pytest.mark.parametrize("title", ["Survival when p <0.05 and n> 30 matters", "Χειρουργική του παγκρέατος στην Ελλάδα", "If a<b then c>d in trials"])
def test_r4_control_text_that_only_looks_like_markup(title):
    both_ways(title, title, "agree")
    assert title_verdict(title, X) == "conflict"


@pytest.mark.parametrize("supplied,held", [
    ("TNF-alpha and IL-1beta signaling", "TNF-α and IL-1β signalling"),
    ("BRCA1 and TP53 mutations", "&lt;i&gt;BRCA1&lt;/i&gt; and &lt;i&gt;TP53&lt;/i&gt; mutations")])
async def test_r4_found_without_an_identifier(cache, monkeypatch, supplied, held):
    paper = dict(A, title=held)
    monkeypatch.setattr(World, "_near", lambda self, title, lo=None, hi=None: self.papers)
    for citation in (cite(paper, title=supplied), {"title": supplied, "year": 2018}):
        r = await World([paper], mode={"pubmed": "empty"}).verify(citation, cache, force_refresh=True)
        assert r["verified"] is True and r["databases_confirmed"] == ["crossref", "openalex", "semantic_scholar"]


def test_r4_the_cache_key_sees_through_notation():
    assert make_cache_key({"title": "TNFα in repair"}) == make_cache_key({"title": "TNF-alpha in repair"})
