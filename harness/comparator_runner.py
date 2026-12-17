"""Apply the three-tier comparator across a bulkVerifyCitations response.

Pure transformation — no transport awareness. Takes the fixture rows from
regression_30.json and the parsed bulk payload from the harness's MCP
client, and returns a structured pass/fail breakdown plus snapshot-verdict
distribution.

Each row also gets one status (CM-111B), which decides whether its snapshot
diffs count as unexpected. Status never affects the hard or tolerant tiers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from tests.fixtures.comparator import (
    HardTierResult,
    SnapshotTierResult,
    TolerantTierResult,
    compare_three_tier,
    split_snapshot_diffs,
    verdict_for,
)

# Row statuses, in order of precedence.
NOT_TONIGHT = "not tonight"  # cold pass skipped it on budget; warm pass served an older cache entry
WARM_REFETCH = "warm re-fetch"  # fetched by the warm pass, not the cold result
DEGRADED = "upstream degraded"  # at least one database failed
COMPARED = "compared"  # the only status that counts towards the unexpected tally
ROW_STATUSES = (NOT_TONIGHT, WARM_REFETCH, DEGRADED, COMPARED)

# Row freshness: where the saved result came from.
TONIGHT = "tonight"
OLDER_ENTRY = "older entry"
UNKNOWN = "unknown"  # a cache hit with no cold payload to date it by


@dataclass
class RowComparisonResult:
    row_id: str
    category: str
    hard: HardTierResult
    tolerant: TolerantTierResult
    snapshot: SnapshotTierResult
    # Raw per-row response from bulkVerifyCitations. Plumbed through so the
    # report writer can persist actual values alongside the markdown report
    # — failing-row triage shouldn't require re-running the harness.
    actual: dict = field(default_factory=dict)
    status: str = COMPARED
    freshness: str = UNKNOWN
    # Snapshot fields with no usable baseline value (see split_snapshot_diffs).
    no_baseline: tuple[str, ...] = ()

    @property
    def tally_diffs(self) -> list:
        """Snapshot diffs that count (informational and no-baseline fields removed)."""
        return split_snapshot_diffs(self.snapshot.diffs, self.no_baseline)[0]

    @property
    def informational_diffs(self) -> list:
        return split_snapshot_diffs(self.snapshot.diffs, self.no_baseline)[1]

    @property
    def unexpected(self) -> bool:
        return self.status == COMPARED and bool(self.tally_diffs)

    @property
    def passed_hard(self) -> bool:
        return self.hard.passed

    @property
    def passed_tolerant(self) -> bool:
        return self.tolerant.passed

    @property
    def snapshot_verdict(self) -> str:
        """Verdict on the counted diffs. ``snapshot.verdict`` keeps the raw one."""
        return verdict_for(self.tally_diffs)


@dataclass
class BulkComparisonResult:
    rows: list[RowComparisonResult]

    @property
    def all_passed_hard(self) -> bool:
        return all(r.passed_hard for r in self.rows)

    @property
    def all_passed_tolerant(self) -> bool:
        return all(r.passed_tolerant for r in self.rows)

    @property
    def unexpected_rows(self) -> list[RowComparisonResult]:
        return [r for r in self.rows if r.unexpected]

    def rows_with_status(self, status: str) -> list[RowComparisonResult]:
        return [r for r in self.rows if r.status == status]

    @property
    def snapshot_verdict_counts(self) -> dict[str, int]:
        counts = {
            "NONE": 0,
            "AUTHOR_ONLY": 0,
            "AUTHOR_AND_SCORING": 0,
            "UNEXPECTED": 0,
        }
        for r in self.rows:
            counts[r.snapshot_verdict] = counts.get(r.snapshot_verdict, 0) + 1
        return counts


def _warned(result: dict, test) -> bool:
    return any(test(w) for w in result.get("warnings") or [] if isinstance(w, dict))


def _from_cache(result: dict) -> bool:
    return _warned(result, lambda w: w.get("source") == "cache")


def budget_skipped(result: dict) -> bool:
    """True when a database was skipped on the time budget.

    The server stores no such result, so the next cached read returns an older
    entry or misses. An ordinary database failure is stored and is not a skip.
    """
    return _warned(result, lambda w: "rate budget exhausted" in str(w.get("message", "")))


def classify_row(result: dict, cold_skipped: bool | None) -> tuple[str, str]:
    """Return (status, freshness) for one warm-pass result.

    ``cold_skipped`` says whether the cold pass skipped the row on budget; None
    means there is no cold payload. A cache hit then has unknown freshness, so
    an older entry cannot be told apart and is never guessed at.
    """
    if not _from_cache(result):
        return WARM_REFETCH, WARM_REFETCH
    if cold_skipped:
        return NOT_TONIGHT, OLDER_ENTRY
    status = DEGRADED if result.get("databases_failed") else COMPARED
    return status, UNKNOWN if cold_skipped is None else TONIGHT


def _cold_skips(
    fixture_rows: list[dict],
    cold_payload: dict | None,
    cold_skipped_rows: set[str] | None,
) -> list[bool | None]:
    if cold_skipped_rows is not None:
        unknown = set(cold_skipped_rows) - {r["row_id"] for r in fixture_rows}
        if unknown:
            raise ValueError(f"cold_skipped_rows names unknown rows: {sorted(unknown)}")
        return [r["row_id"] in cold_skipped_rows for r in fixture_rows]
    cold_results = (cold_payload or {}).get("results") or []
    if len(cold_results) != len(fixture_rows):
        # Freshness is informational, so a bad cold payload must not stop the gate.
        return [None] * len(fixture_rows)
    return [budget_skipped(r) for r in cold_results]


def run_comparison(
    fixture_rows: list[dict],
    bulk_payload: dict,
    cold_payload: dict | None = None,
    cold_skipped_rows: set[str] | None = None,
) -> BulkComparisonResult:
    """Apply three-tier comparator to each row.

    Assumes fixture_rows and bulk_payload["results"] are in the same order
    and have the same length (loader rule 2 + bulk endpoint preserves input
    order).

    ``cold_payload`` is the cold pass's response, used only to label rows. When
    it is the compared payload itself (a --cold-only run) every row is tonight's.
    ``cold_skipped_rows`` supplies the same fact from outside evidence, for
    replaying a run whose cold payload was not saved; it takes precedence.
    """
    actual_results = bulk_payload.get("results", [])
    if len(actual_results) != len(fixture_rows):
        raise ValueError(
            f"Length mismatch: {len(actual_results)} results, "
            f"{len(fixture_rows)} fixture rows"
        )

    rows: list[RowComparisonResult] = []
    skips = _cold_skips(fixture_rows, cold_payload, cold_skipped_rows)
    for fixture_row, actual, skipped in zip(fixture_rows, actual_results, skips):
        if bulk_payload is cold_payload:
            status = DEGRADED if actual.get("databases_failed") else COMPARED
            freshness = TONIGHT
        else:
            status, freshness = classify_row(actual, skipped)
        tier = compare_three_tier(actual=actual, expected=fixture_row["expected"])
        rows.append(
            RowComparisonResult(
                row_id=fixture_row["row_id"],
                category=fixture_row["category"],
                hard=tier.hard,
                tolerant=tier.tolerant,
                snapshot=tier.snapshot,
                actual=actual,
                status=status,
                freshness=freshness,
                no_baseline=tuple(fixture_row["expected"].get("no_baseline", ())),
            )
        )
    return BulkComparisonResult(rows=rows)
