from datetime import datetime, timezone
from pathlib import Path
import json

import dashboard_research_health as h
from dashboard_snapshot_freshness import equivalent_recent

NOW = datetime(2026, 12, 18, 1, tzinfo=timezone.utc)
ART = {"status": "STALE_SAFETY_HELD", "data_sha256": "private"}
OP = {"status": "SUCCESS", "run_id": 123, "created_at": "2026-12-18T00:00:00Z", "head_sha": "private"}
SCI = {"status": "ORIGINAL_PROTOCOL_BLOCKED", "promotion_authorized": False}
SAFE = "BLOCKED_MISSING_PREFROZEN_701"


def report():
    rows = {k: {"operation": dict(OP), "artifact": dict(ART), "science": dict(SCI), "safety": SAFE}
            for k in h.WORKERS}
    rows["always_on"]["artifact"] = {k: dict(ART) for k in ("heartbeat", "readiness", "priority_queue")}
    rows["accuracy_extension"]["safety"] = {"legacy": SAFE, "independent": "WAITING_FOR_RESULT"}
    rows["accuracy_extension"]["science"].update(status="PROSPECTIVE_MONITORING", verified_draws=4,
                                                   current_e_value=0.45, threshold=20)
    return {"workers": rows, "latest_source_round": 707, "source_trusted": True,
            **dict.fromkeys(h.AUTHORITY, False)}


def test_independent_axes_and_minimal_public_projection(monkeypatch):
    monkeypatch.setattr(h, "collect", lambda *a: report())
    p = h.project(Path("."), {}, NOW, 707)
    assert p["status"] == "available"
    assert p["checked_at"] == NOW.isoformat(timespec="seconds")
    lab = p["workers"]["advanced_lab"]
    assert lab["operation"]["status"] == "SUCCESS"
    assert lab["safety"]["main"] == SAFE
    assert lab["artifact"]["main"]["status"] == "STALE_SAFETY_HELD"
    assert lab["science"]["status"] == SCI["status"]
    assert "private" not in json.dumps(p)
    assert all(p[k] is False for k in h.AUTHORITY)
    assert p["workers"]["accuracy_extension"]["science"]["verified_draws"] == 4


def test_mismatch_unsafe_and_absent_evidence_fail_closed(monkeypatch):
    data = report()
    monkeypatch.setattr(h, "collect", lambda *a: data)
    assert h.project(Path("."), {}, NOW, 708)["status"] == "unavailable"
    data["new_trials_authorized"] = True
    assert h.project(Path("."), {}, NOW, 707)["status"] == "unavailable"
    data["new_trials_authorized"] = False
    data["workers"]["advanced_lab"]["science"]["promotion_authorized"] = True
    assert h.project(Path("."), {}, NOW, 707)["status"] == "unavailable"
    monkeypatch.setattr(h, "collect", lambda *a: {})
    assert h.project(Path("."), {}, NOW, 707)["status"] == "unavailable"


def test_dedup_ignores_only_bound_timestamp(tmp_path):
    stamp = NOW.isoformat()
    p = {"version": "loto7-ops-snapshot-v1", "generated_at_jst": stamp, "source_commit": "a",
         "operations_plan": {"source_commit": "a", "snapshot_generated_at_jst": stamp, "computed_at_jst": stamp},
         "research_health": {"checked_at": stamp, "status": "available"},
         **dict.fromkeys(("state_hashes_sha256", "workflows", "sources", "r25_oos", "latest_prediction"), {})}
    left, right = tmp_path/"old", tmp_path/"new"
    left.write_text(json.dumps(p))
    right.write_text(json.dumps(p))
    assert equivalent_recent(left, right, NOW)
    p["research_health"]["status"] = "unavailable"
    right.write_text(json.dumps(p))
    assert not equivalent_recent(left, right, NOW)
    p["research_health"]["status"] = "available"
    p["research_health"]["checked_at"] = "2020-01-01T00:00:00+00:00"
    right.write_text(json.dumps(p))
    assert not equivalent_recent(left, right, NOW)
