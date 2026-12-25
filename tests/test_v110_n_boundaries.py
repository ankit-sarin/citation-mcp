"""v1.1.0 (CM-112C): cases found by changing the title and same-work code one point at a time.
Controls pin behaviour that this brief did not change."""

from __future__ import annotations

import pytest

from citeidentity import input_check
from citeidentity.scoring import _title_similarity
from citeidentity.title_rule import title_verdict
from citeidentity.title_text import notice_from_types
from tests._world import A, World, cache, cite, offline  # noqa: F401

T = A["title"]


def rec(**changes):
    return {"doi": None, "pmid": None, "title": T, "source": "pubmed", **changes}


def test_control_containment_starts_at_three_words():
    long = "Outcomes of emergency surgery after stenting for obstructing colorectal cancer"
    assert title_verdict("surgery after stenting", long) == "agree"
    assert title_verdict("after stenting", long) == "review"


def test_the_type_decides_when_a_notice_is_titled_like_a_marked_work():
    assert notice_from_types(["Journal Article", "Retraction Notice"], "Retracted: " + T) == "retraction"
    assert notice_from_types(["retraction"], "RETRACTED: " + T) is None
    assert notice_from_types(["retraction"], None) == "retraction"


@pytest.mark.parametrize("a,b", [("...", "!!"), ("...", T), (T, "...")])
def test_control_titles_without_words_are_not_similar(a, b):
    assert _title_similarity(a, b) == 0.0


async def test_control_a_notice_cited_as_such_agrees(cache):
    held = dict(A, title="Correction to: " + T)
    r = await World([held]).verify(cite(held, doi=A["doi"]), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, False, "agrees")


@pytest.mark.parametrize("change", [{"notice": "correction"}, {"title": T + " part 2"}])
def test_control_one_identifier_links_records_whatever_their_titles_say(change):
    old = rec(doi="10.1/x", title=T + " part 1")
    assert input_check.contradicts(rec(doi="10.1/x", **change), [old]) is False
    assert input_check.contradicts(rec(pmid="1", **change), [dict(old, doi=None, pmid="1")]) is False
    assert input_check.contradicts(rec(doi="10.1/x", pmid="1", **change), [dict(old, pmid=None)]) is False


def test_without_an_identifier_in_common_a_notice_stays_apart():
    assert input_check.contradicts(rec(notice="correction"), [rec(doi="10.1/x")]) is True
    assert input_check.contradicts(rec(notice="correction"), [rec(notice="correction")]) is False
    assert input_check.contradicts(rec(), []) is False


@pytest.mark.parametrize("held,other,expected", [
    (rec(doi="10.1/x"), rec(pmid="1"), "agree"),
    (rec(doi="10.1/x"), rec(pmid="1", notice="correction"), "review"),
    (rec(doi="10.1/x"), rec(pmid="1", title="Gum chewing before thyroidectomy", notice="correction"), "conflict"),
    (rec(doi="10.1/x"), rec(doi="10.1/x", pmid="1", title="Gum chewing before thyroidectomy"), "agree"),
    (rec(doi="10.1/x"), rec(doi="10.1/y", pmid="1"), "conflict"),
    (rec(doi="10.1/x", pmid="2", source="openalex"), rec(pmid="1"), "review"),
    (rec(doi="10.1/x", pmid="2", source="openalex"), rec(pmid="1", source="semantic_scholar"), "conflict"),
    (rec(doi="10.1/x", pmid="2"), rec(pmid="1"), "conflict"),
])
def test_control_same_work(held, other, expected):
    assert input_check.same_work([held], other, "pmid") == expected


def test_same_work_when_both_secondary_databases_hold_another_pmid():
    held = [rec(doi="10.1/x", pmid="2", source=s) for s in ("openalex", "semantic_scholar")]
    assert input_check.same_work(held, rec(pmid="1"), "pmid") == "review"
    assert input_check.same_work(held + [rec(doi="10.1/x", pmid="2")], rec(pmid="1"), "pmid") == "conflict"
