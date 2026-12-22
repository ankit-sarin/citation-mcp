"""v1.1.0 (f): matches without an identifier (CM-112A F1, F2, F4)."""

from __future__ import annotations

import pytest

from tests._world import A, ALL_DBS, FALSE, World, cache, cite, messages, offline  # noqa: F401

SIMILAR = "Laparoscopic versus open resection for gastric cancer: a cohort study"


@pytest.mark.parametrize("change", [{}, dict(journal=None), dict(authors=["Smith, John"], journal=None)])
async def test_f1_similar_title_by_the_same_author_is_not_verified(cache, change):
    r = await World().verify(cite(A, title=SIMILAR, **change), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"], r["confidence"]) == (False, "low", True, 0.0)
    assert r["canonical"]["doi"] is None and r["canonical"]["title"] == SIMILAR and r["databases_confirmed"] == []
    c = r["input_check"]
    assert c["status"] == "review" and c["title_search"]["record"]["doi"] == A["doi"]
    assert "gastric" in c["title_differences"]["only_in_supplied"]


async def test_control_similar_title_by_another_author_is_a_plain_miss(cache):
    r = await World().verify(cite(A, title=SIMILAR, authors=FALSE["authors"]), cache)
    assert r["verified"] is False and r["match_quality"] == "none"


async def test_f2_wrong_first_author_needs_review(cache):
    r = await World().verify(cite(A, authors=FALSE["authors"]), cache)
    assert r["verified"] is True and r["match_quality"] == "medium" and r["requires_review"] is True
    assert "the first author differs" in messages(r) and r["input_check"]["status"] == "review"


async def test_f4_record_without_a_year_needs_review(cache):
    r = await World(papers=[dict(A, year=None)]).verify(cite(A, year=1990), cache)
    assert r["verified"] is True and r["requires_review"] is True and "the record has no year" in messages(r)


async def test_short_title_alone_needs_review(cache):
    w = World(papers=[dict(A, title="Robotic colorectal surgery")])
    r = await w.verify({"title": "Robotic colorectal surgery"}, cache)
    assert r["verified"] is True and r["requires_review"] is True and "the title is short" in messages(r)


async def test_control_short_title_with_another_field_and_four_words_alone(cache):
    r = await World(papers=[dict(A, title="Robotic colorectal surgery")]).verify(
        {"title": "Robotic colorectal surgery", "authors": ["Smith, John"]}, cache)
    assert r["verified"] is True and r["requires_review"] is False
    r = await World(papers=[dict(A, title="Robotic colorectal surgery outcomes")]).verify(
        {"title": "Robotic colorectal surgery outcomes"}, cache)
    assert r["verified"] is True and r["requires_review"] is False


@pytest.mark.parametrize("change,quality,confidence", [
    ({}, "high", 1.0), (dict(year=2019), "high", 0.94), (dict(year=None), "high", 1.0),
    (dict(authors=["Smith, John"]), "high", 1.0), (dict(authors=None, year=None, journal=None), "medium", 1.0),
])
async def test_control_ordinary_match_is_unchanged(cache, change, quality, confidence):
    r = await World().verify(cite(A, **change), cache)
    assert (r["verified"], r["match_quality"], r["confidence"], r["requires_review"]) == (True, quality, confidence, False)
    assert r["databases_confirmed"] == sorted(ALL_DBS) and r["canonical"]["doi"] == A["doi"]
