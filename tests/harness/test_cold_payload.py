"""Cold payload sidecar and replay (CM-111B). Offline: no server, no tokens."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from harness import replay as replay_mod
from harness import validate as validate_mod
from harness.comparator_runner import run_comparison
from harness.report import write_report
from tests.harness.test_row_status import _inputs, _mixed


@pytest.fixture
def small_fixture(monkeypatch):
    fixture, warm, cold = _mixed()
    monkeypatch.setattr(replay_mod, "load_regression_30", lambda: {"rows": fixture})
    return fixture, warm, cold


def test_cold_payload_saved_and_replayed(tmp_path, small_fixture):
    fixture, warm, cold = small_fixture
    live = run_comparison(fixture, warm, cold)
    md = write_report(_inputs(live, cold_payload=cold), tmp_path)
    raw = tmp_path / f"{md.stem}.raw.json"
    saved = json.loads((tmp_path / f"{md.stem}.cold.json").read_text())
    assert [r["actual"] for r in saved["rows"]] == cold["results"]
    # The cold file must not be picked up by the report_*.raw.json glob.
    assert list(tmp_path.glob("report_*.raw.json")) == [raw]
    rows = json.loads(raw.read_text())["rows"]
    assert [(r["status"], r["freshness"]) for r in rows] == [(r.status, r.freshness) for r in live.rows]
    ok, replayed = replay_mod.replay(raw)
    assert ok is True
    assert [(r.status, r.freshness) for r in replayed.rows] == [(r.status, r.freshness) for r in live.rows]


def test_replay_without_cold_payload(tmp_path, small_fixture):
    fixture, warm, _ = small_fixture
    md = write_report(_inputs(run_comparison(fixture, warm)), tmp_path)
    assert not (tmp_path / f"{md.stem}.cold.json").exists()
    ok, cmp = replay_mod.replay(tmp_path / f"{md.stem}.raw.json")
    assert ok is True
    assert {r.row_id: r.freshness for r in cmp.rows}["row_003"] == "unknown"


def test_replay_accepts_outside_evidence_of_skipped_rows(tmp_path, small_fixture):
    fixture, warm, _ = small_fixture
    md = write_report(_inputs(run_comparison(fixture, warm)), tmp_path)
    raw = tmp_path / f"{md.stem}.raw.json"
    _, cmp = replay_mod.replay(raw, cold_skipped_rows={"row_003", "row_004"})
    assert {r.row_id: r.status for r in cmp.rows} == {
        "row_001": "compared", "row_002": "upstream degraded", "row_003": "not tonight",
        "row_004": "warm re-fetch", "row_005": "compared"}
    with pytest.raises(ValueError, match="unknown row"):
        replay_mod.replay(raw, cold_skipped_rows={"row_999"})


def test_replay_rejects_a_cold_payload_from_another_run(tmp_path, small_fixture):
    fixture, warm, cold = small_fixture
    md = write_report(_inputs(run_comparison(fixture, warm, cold), cold_payload=cold), tmp_path)
    path = tmp_path / f"{md.stem}.cold.json"
    data = json.loads(path.read_text())
    data["timestamp_utc_iso"] = "2020-01-01T00:00:00+00:00"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="timestamp"):
        replay_mod.replay(tmp_path / f"{md.stem}.raw.json")


def test_replay_refuses_a_cold_file_as_the_sidecar(tmp_path, small_fixture):
    fixture, warm, cold = small_fixture
    md = write_report(_inputs(run_comparison(fixture, warm, cold), cold_payload=cold), tmp_path)
    with pytest.raises(ValueError, match="cold payload"):
        replay_mod.replay(tmp_path / f"{md.stem}.cold.json")


@pytest.mark.parametrize("mode, cold_file", [({}, True), ({"cold_only": True}, False), ({"warm_only": True}, False)])
def test_validate_passes_the_cold_payload_through(tmp_path, monkeypatch, mode, cold_file):
    fixture, warm, cold = _mixed()

    class FakeOAuth:
        def __init__(self, config_dir=None):
            pass

        def get_access_token(self):
            return "t"

        def status(self):
            return {"client_id_suffix": "ABCD"}

    async def fake_call(oauth, url, citations, force_refresh):
        return SimpleNamespace(payload=cold if force_refresh else warm,
                               wall_clock_seconds=1.0, refreshed_token=False)

    monkeypatch.setattr(validate_mod, "HarnessOAuthClient", FakeOAuth)
    monkeypatch.setattr(validate_mod, "call_bulk_with_refresh_retry", fake_call)
    monkeypatch.setattr(validate_mod, "load_regression_30",
                        lambda: {"fixture_version": "1.0", "rows": fixture})
    md, gate = asyncio.run(validate_mod.run_validation(output_dir=tmp_path, **mode))
    assert gate is (mode == {})
    assert (tmp_path / f"{md.stem}.cold.json").exists() is cold_file
    rows = json.loads((tmp_path / f"{md.stem}.raw.json").read_text())["rows"]
    status = {r["row_id"]: (r["status"], r["freshness"]) for r in rows}
    if mode == {}:
        assert status["row_003"] == ("not tonight", "older entry")
    if mode == {"cold_only": True}:
        assert status["row_001"] == ("compared", "tonight")
