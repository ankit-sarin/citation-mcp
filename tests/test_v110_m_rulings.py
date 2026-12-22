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
