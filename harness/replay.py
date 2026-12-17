"""Offline replay of a saved harness sidecar through the reduced gate.

Feeds a persisted ``report_*.raw.json`` sidecar (the per-row ``actual``
responses captured on a real nightly run) back through the *current*
three-tier comparator and prints the gate verdict. This is the deterministic,
network-free acceptance mechanism for the Phase GATE-OPT1 gate reduction:

    python -m harness.replay harness/reports/report_20260612T093002Z.raw.json

It reuses the exact production gate path (``run_comparison`` + the same
``all_passed_hard`` / ``all_passed_tolerant`` predicates as
``harness/validate.py``), so a PASS here means the live nightly gate would have
passed on that day's upstream conditions.

The cold payload (``report_*.cold.json``, saved since CM-111B) is read when it
sits next to the sidecar, and gives each row its freshness. Older sidecars have
none, so their cache hits show as freshness "unknown". ``--cold-skipped`` names
the rows the cold pass skipped when that is known from other evidence.

Exit code 0 on gate PASS, 1 on gate FAIL, 2 on a usage/IO error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tests.fixtures.loader import load_regression_30

from .comparator_runner import ROW_STATUSES, UNKNOWN, run_comparison
from .report import cold_sidecar_path, snapshot_line


def _payload(sidecar: dict, fixture_rows: list[dict], label: str) -> dict:
    by_id = {row["row_id"]: row.get("actual", {}) for row in sidecar.get("rows", [])}
    missing = [fr["row_id"] for fr in fixture_rows if fr["row_id"] not in by_id]
    if missing:
        raise ValueError(f"{label} missing actual responses for rows: {missing}")
    return {"results": [by_id[fr["row_id"]] for fr in fixture_rows]}


def replay(
    sidecar_path: Path, cold_skipped_rows: set[str] | None = None
) -> tuple[bool, "object"]:
    """Replay a sidecar through the comparator. Returns (gate_passed, comparison)."""
    if Path(sidecar_path).name.endswith(".cold.json"):
        raise ValueError("that is a cold payload; pass the matching .raw.json sidecar")
    sidecar = json.loads(Path(sidecar_path).read_text(encoding="utf-8"))
    fixture = load_regression_30()
    fixture_rows = fixture["rows"]

    payload = _payload(sidecar, fixture_rows, "sidecar")
    cold_payload = None
    cold_path = cold_sidecar_path(Path(sidecar_path))
    if cold_path != Path(sidecar_path) and cold_path.exists():
        cold = json.loads(cold_path.read_text(encoding="utf-8"))
        if cold.get("timestamp_utc_iso") != sidecar.get("timestamp_utc_iso"):
            raise ValueError(f"{cold_path.name}: timestamp differs from the sidecar's")
        cold_payload = _payload(cold, fixture_rows, "cold sidecar")
    comparison = run_comparison(
        fixture_rows, payload, cold_payload=cold_payload, cold_skipped_rows=cold_skipped_rows
    )
    gate_passed = comparison.all_passed_hard and comparison.all_passed_tolerant
    return gate_passed, comparison


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m harness.replay")
    parser.add_argument("sidecar", help="Path to a report_*.raw.json sidecar")
    parser.add_argument(
        "--cold-skipped",
        metavar="ROW,ROW",
        help="Rows the cold pass skipped on budget, from evidence outside the sidecar",
    )
    args = parser.parse_args(argv)
    skipped = None
    if args.cold_skipped is not None:
        skipped = {r.strip() for r in args.cold_skipped.split(",") if r.strip()}

    try:
        gate_passed, comparison = replay(Path(args.sidecar), cold_skipped_rows=skipped)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"replay failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    hard_fail = [r for r in comparison.rows if not r.passed_hard]
    tol_fail = [r for r in comparison.rows if not r.passed_tolerant]

    print(f"Replay of {args.sidecar}")
    print(f"  gate: {'PASS' if gate_passed else 'FAIL'}")
    print(f"  hard failures:     {[r.row_id for r in hard_fail] or 'none'}")
    print(f"  tolerant failures: {[r.row_id for r in tol_fail] or 'none'}")
    print(f"  snapshot (non-gating): {snapshot_line(comparison)}")
    for status in reversed(ROW_STATUSES):
        ids = [r.row_id for r in comparison.rows_with_status(status)]
        print(f"    {status}: {ids or 'none'}")
    undated = sum(1 for r in comparison.rows if r.freshness == UNKNOWN)
    if undated:
        print(f"    freshness unknown (no cold payload): {undated} rows")
    return 0 if gate_passed else 1


if __name__ == "__main__":
    sys.exit(main())
