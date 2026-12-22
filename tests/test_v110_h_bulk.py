"""v1.1.0 (h): the bulk summary counts conflicts, and the counts add up."""

from __future__ import annotations

from tests._world import A, B, FALSE, World, cache, cite, offline  # noqa: F401


async def test_counts_add_up_with_every_kind_of_result(cache):
    citations = [
        cite(A, doi=A["doi"]), cite(B, doi=A["doi"]), cite(A, doi="10.1000/zzz"), FALSE, {"journal": "x"},
        cite(A, title="Laparoscopic versus open resection for gastric cancer: a cohort study"),
        cite(B, doi=B["doi"], pmid=A["pmid"]),
    ]
    out = await World().bulk(citations, cache)
    assert out["summary"]["by_match_quality"] == {"high": 1, "medium": 1, "low": 1, "none": 2, "conflict": 2}
    assert sum(out["summary"]["by_match_quality"].values()) == out["summary"]["total"] == len(citations)
    assert out["summary"]["verified"] == 2
