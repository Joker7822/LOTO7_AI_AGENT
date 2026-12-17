from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

import research_health_monitor as health

NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
RUN = {"head_branch": "main", "event": "schedule", "id": 123,
       "created_at": "2026-12-17T11:00:00Z", "status": "completed",
       "conclusion": "success", "head_sha": "abc"}


@pytest.mark.parametrize("changes, expected", [
    ({}, "SUCCESS"),
    ({"conclusion": "failure"}, "FAILED"),
    ({"conclusion": "cancelled"}, "CANCELLED"),
    ({"conclusion": "skipped"}, "SKIPPED"),
    ({"conclusion": "timed_out"}, "TIMED_OUT"),
    ({"status": "in_progress", "conclusion": None}, "RUNNING"),
    ({"status": "queued", "conclusion": None}, "PENDING"),
    ({"created_at": "2026-12-16T11:00:00Z"}, "SUCCESS_BUT_OVERDUE"),
    ({"created_at": "2026-12-16T11:00:00Z", "status": "in_progress"}, "RUN_OVERDUE"),
    ({"event": "pull_request"}, "UNCONFIRMED"),
    ({"head_branch": "feature"}, "UNCONFIRMED"),
    ({"created_at": "2026-12-18T11:00:00Z"}, "UNCONFIRMED"),
])
def test_operational_states(changes, expected):
    assert health.operational({**RUN, **changes}, NOW, 4)["status"] == expected


@pytest.mark.parametrize("record,trusted,held,expected", [
    ({"sha": "a", "round": 707}, True, False, "CURRENT"),
    ({"sha": "a", "round": 706}, True, False, "STALE_OR_MISMATCHED"),
    ({"sha": "b", "round": 707}, True, False, "STALE_OR_MISMATCHED"),
    ({"sha": "b", "round": 701}, True, True, "STALE_SAFETY_HELD"),
    ({"sha": "a", "round": 707}, False, False, "SOURCE_UNVERIFIED"),
    (None, True, False, "MISSING_OR_INVALID"),
])
def test_freshness_independent_of_operation(record, trusted, held, expected):
    assert health.artifact(record, "a", 707, trusted, sha_key="sha",
                           round_key="round", held=held)["status"] == expected


def test_success_does_not_override_blocked_safety_or_science():
    output = health.row(RUN, NOW, "advanced_lab",
        "BLOCKED_MISSING_PREFROZEN_701", {"status": "STALE_SAFETY_HELD"},
        {"status": "ORIGINAL_PROTOCOL_BLOCKED", "promotion_authorized": False})
    assert output["operation"]["status"] == "SUCCESS"
    assert output["safety"] == "BLOCKED_MISSING_PREFROZEN_701"
    assert output["artifact"]["status"] == "STALE_SAFETY_HELD"
    assert output["science"]["promotion_authorized"] is False


def test_unknown_is_not_success():
    assert health.operational(None, NOW, 4)["status"] == "UNCONFIRMED"


def test_fetch_only_own_main_runs(monkeypatch):
    def response(*args, **kwargs):
        return json.dumps({"workflow_runs": [
            {**RUN, "id": 1, "head_repository": {"full_name": "owner/repo"}},
            {**RUN, "id": 2, "created_at": "2026-12-17T11:30:00Z",
             "head_repository": {"full_name": "fork/repo"}},
            {**RUN, "id": 3, "event": "pull_request",
             "head_repository": {"full_name": "owner/repo"}},
        ]})
    monkeypatch.setattr(health.subprocess, "check_output", response)
    assert all(r["id"] == 1 for r in health.fetch_runs("owner/repo").values())


def test_actual_checkout_monitor_is_read_only_and_does_not_grant_authority():
    root = Path(__file__).resolve().parents[1]
    import hashlib
    tracked = [root / "loto7.csv", *(root / "loto7_agent_output").glob("*.json")]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked}
    report = health.collect(root, {}, NOW)
    assert set(report["workers"]) == set(health.WORKERS)
    assert report["forecast_skill_established"] is False
    assert report["production_change_authorized"] is False
    assert report["new_trials_authorized"] is False
    for worker in report["workers"].values():
        assert set(worker) == {"operation", "safety", "artifact", "science"}
        assert worker["operation"]["status"] == "UNCONFIRMED"
        assert worker["science"]["promotion_authorized"] is False
    assert hashlib.sha256((root / "loto7.csv").read_bytes()).hexdigest() == before[root / "loto7.csv"]
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked} == before
    assert "Workflow success is not proof" in health.markdown(report)
