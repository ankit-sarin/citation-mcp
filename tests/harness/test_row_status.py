"""Row status, unexpected tally and snapshot line (CM-111B).

Hand-built rows only, so a failure points at the harness logic and not at
fixture drift.
"""

from __future__ import annotations

import copy

import pytest

from harness.comparator_runner import run_comparison
from harness.report import ValidationRunInputs, build_report, snapshot_line
from tests.fixtures.loader import FixtureValidationError, _validate, load_regression_30

CACHE = {"source": "cache"}
SKIP = {
    "source": "semantic_scholar",
    "level": "warning",
    "message": "semantic_scholar skipped: rate budget exhausted",
}
DOWN = {
    "source": "semantic_scholar",
    "level": "error",
    "message": "semantic_scholar request failed: HTTPStatusError: 429",
}


def _res(failed=(), warnings=(CACHE,), canonical=None, **top) -> dict:
    out = {
        "verified": True,
        "confidence": 1.0,
        "match_quality": "high",
        "databases_confirmed": ["crossref"],
        "databases_queried": ["crossref", "semantic_scholar"],
        "databases_failed": list(failed),
        "canonical": {
            "doi": "10.0/a",
            "paper_id": "p1",
            "year": 2020,
            "pages": "1-9",
            "citation_count": {"openalex": 5},
            "sources": ["crossref"],
            **(canonical or {}),
        },
        "discrepancies": [],
        "requires_review": False,
        "warnings": list(warnings),
        "score_breakdown": {"layer": "identifier"},
    }
    out.update(top)
    return out


def _fx(row_id="row_001", snapshot=None, no_baseline=None) -> dict:
    expected = {"hard": {}, "tolerant": {}, "snapshot": snapshot or _res(warnings=())}
    if no_baseline is not None:
        expected["no_baseline"] = no_baseline
    return {"row_id": row_id, "category": "x", "input": {}, "expected": expected}


def _one(warm, cold=None, **fx):
    cold_payload = None if cold is None else {"results": [cold]}
    return run_comparison([_fx(**fx)], {"results": [warm]}, cold_payload=cold_payload).rows[0]


# --- item 1: status and precedence -----------------------------------------


@pytest.mark.parametrize(
    "warm, cold, status, freshness",
    [
        # Cold pass skipped the row, warm pass served an older entry. Wins over degraded.
        (_res(), _res(failed=["semantic_scholar"], warnings=[SKIP]), "not tonight", "older entry"),
        (_res(failed=["semantic_scholar"], warnings=[DOWN, CACHE]),
         _res(failed=["semantic_scholar"], warnings=[SKIP]), "not tonight", "older entry"),
        # Cold pass skipped it, warm pass fetched it. Wins over degraded.
        (_res(warnings=()), _res(failed=["semantic_scholar"], warnings=[SKIP]),
         "warm re-fetch", "warm re-fetch"),
        (_res(failed=["semantic_scholar"], warnings=[DOWN]),
         _res(failed=["semantic_scholar"], warnings=[SKIP]), "warm re-fetch", "warm re-fetch"),
        # An ordinary failure is not a budget skip: the cold result was stored.
        (_res(failed=["semantic_scholar"], warnings=[DOWN, CACHE]),
         _res(failed=["semantic_scholar"], warnings=[DOWN]), "upstream degraded", "tonight"),
        (_res(), _res(warnings=()), "compared", "tonight"),
        # No cold payload: a cache hit cannot be dated, a cache miss can.
        (_res(), None, "compared", "unknown"),
        (_res(failed=["crossref"]), None, "upstream degraded", "unknown"),
        (_res(warnings=()), None, "warm re-fetch", "warm re-fetch"),
    ],
)
def test_row_status_and_freshness(warm, cold, status, freshness):
    row = _one(warm, cold)
    assert (row.status, row.freshness) == (status, freshness)


def test_cold_only_run_is_not_labelled_a_refetch():
    """In --cold-only mode the compared payload IS the cold payload."""
    payload = {"results": [_res(warnings=())]}
    row = run_comparison([_fx()], payload, cold_payload=payload).rows[0]
    assert (row.status, row.freshness) == ("compared", "tonight")


def test_only_compared_rows_count_as_unexpected():
    changed = {"canonical": {"year": 2021}}
    skipped = _res(failed=["semantic_scholar"], warnings=[SKIP])
    assert _one(_res(**changed), _res(warnings=())).unexpected is True
    assert _one(_res(**changed), skipped).unexpected is False  # not tonight
    refetch = _one(_res(warnings=(), **changed), skipped)
    assert refetch.unexpected is False
    assert [p for p, _, _ in refetch.tally_diffs] == ["canonical.year"]  # still compared
    assert _one(_res(failed=["semantic_scholar"], **changed), _res()).unexpected is False


def test_mismatched_cold_payload_leaves_freshness_unknown_and_gate_intact():
    cmp = run_comparison([_fx()], {"results": [_res()]}, cold_payload={"results": []})
    assert cmp.rows[0].freshness == "unknown"
    assert cmp.all_passed_hard and cmp.all_passed_tolerant


# --- item 2: tally exclusions ----------------------------------------------


def test_counts_and_discrepancies_are_informational_only():
    row = _one(
        _res(canonical={"citation_count": {"openalex": 9, "semantic_scholar": 2}},
             discrepancies=[{"rule": "r", "field": "type", "resolved_to": 1}]),
        _res(warnings=()),
    )
    assert row.unexpected is False
    assert row.tally_diffs == []
    assert {p.split(".")[1] if "." in p else p for p, _, _ in row.informational_diffs} == {
        "citation_count", "discrepancies"}


def test_no_baseline_fields_are_not_compared_but_the_rest_of_the_row_is():
    snap = _res(failed=["semantic_scholar"], warnings=(), canonical={"paper_id": None})
    marks = ["canonical.paper_id", "databases_failed"]
    assert _one(_res(), _res(warnings=()), snapshot=snap).unexpected is True
    assert _one(_res(), _res(warnings=()), snapshot=snap, no_baseline=marks).unexpected is False
    row = _one(_res(canonical={"pages": "2"}), _res(warnings=()), snapshot=snap, no_baseline=marks)
    assert [p for p, _, _ in row.tally_diffs] == ["canonical.pages"]


def test_no_baseline_matches_whole_fields_only():
    """'canonical.paper_id' must not silence 'canonical.paper_id_other'."""
    row = _one(_res(canonical={"paper_id_other": 1}), _res(warnings=()),
               no_baseline=["canonical.paper_id"])
    assert row.unexpected is True


def test_loader_rejects_no_baseline_on_a_row_with_no_failed_database():
    """The marker must not become a way to mute a field on a clean baseline row."""
    fixture = copy.deepcopy(load_regression_30())
    row = fixture["rows"][0]
    row["expected"]["snapshot"]["databases_failed"] = []
    row["expected"]["no_baseline"] = ["canonical.year"]
    with pytest.raises(FixtureValidationError, match=r"Rule 15"):
        _validate(fixture)


# --- item 3: the one line ---------------------------------------------------


def _inputs(cmp, **extra) -> ValidationRunInputs:
    return ValidationRunInputs(
        fixture_version="1.0", server_url="https://test.example/mcp", client_id_suffix="ABCD",
        timestamp_utc_iso="2026-05-28T00:00:00+00:00",
        cold_wall_clock_seconds=1, cold_server_elapsed_seconds=1, cold_cache_hits=0,
        cold_refreshed_token=False, warm_wall_clock_seconds=1, warm_server_elapsed_seconds=1,
        warm_cache_hits=len(cmp.rows), warm_refreshed_token=False, comparison=cmp,
        n_citations=len(cmp.rows), **extra)


def _mixed():
    skipped = _res(failed=["semantic_scholar"], warnings=[SKIP])
    fixture = [_fx(f"row_00{i}") for i in range(1, 6)]
    warm = {"results": [
        _res(canonical={"year": 2021, "pages": "2"}, confidence=0.9),
        _res(canonical={"year": 1999}, failed=["crossref"]),
        _res(canonical={"year": 1998}),
        _res(canonical={"year": 1997}, warnings=()),
        _res(canonical={"citation_count": {"openalex": 6}}),
    ]}
    cold = {"results": [_res(warnings=()), _res(failed=["crossref"], warnings=[DOWN]),
                        skipped, skipped, _res(warnings=())]}
    return fixture, warm, cold


def test_snapshot_line_names_changed_rows_and_counts_statuses():
    line = snapshot_line(run_comparison(*_mixed()))
    assert "\n" not in line
    assert "row_001 (confidence, pages, year)" in line
    assert "row_004 (year; re-fetched)" in line
    assert "row_002" not in line and "row_003" not in line and "row_005" not in line
    assert "unexpected 1" in line
    for part in ("compared 2", "upstream degraded 1", "warm re-fetch 1", "not tonight 1"):
        assert part in line


def test_snapshot_line_stays_short_when_many_rows_change():
    fixture = [_fx(f"row_{i:03d}") for i in range(1, 31)]
    warm = {"results": [_res(canonical={"year": 1990}) for _ in fixture]}
    line = snapshot_line(run_comparison(fixture, warm, {"results": [_res(warnings=())] * 30}))
    assert "unexpected 30" in line and "more" in line
    assert len(line) < 400


def test_report_lists_every_status_with_row_ids():
    text = build_report(_inputs(run_comparison(*_mixed())))
    assert text.count("**Snapshot:** ") == 1
    section = text.split("## Row status", 1)[1].split("\n## ", 1)[0]
    for status, rid in (("compared", "row_001, row_005"), ("upstream degraded", "row_002"),
                        ("not tonight", "row_003"), ("warm re-fetch", "row_004")):
        assert f"| {status} |" in section
        assert rid in section
